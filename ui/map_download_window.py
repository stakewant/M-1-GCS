"""Map Download Window.

Cockpit UI 테마 기반 지도 타일 다운로드 설정 창.

주요 기능
---------
- 대표 지도 공급자 6종 선택
- 중심 좌표 + 가로/세로 크기 방식
- 두 모서리 좌표 방식
- 통합 좌표 입력을 위도/경도 개별 입력칸으로 자동 분할
- 현재 GCS 지도 중심 또는 현재 지도 화면 영역 자동 적용
- 다운로드 영역, 줌 범위, 예상 타일 수 계산
- 백그라운드 지도 타일 다운로드
- 다운로드 진행률, 취소, 결과 폴더 열기

필요 서비스
-----------
services/map_download_service.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional, Tuple

from services.map_download_service import (
    DEFAULT_DOWNLOAD_HEIGHT_M,
    DEFAULT_DOWNLOAD_WIDTH_M,
    DEFAULT_MAX_TILE_COUNT,
    DEFAULT_MAX_ZOOM,
    DEFAULT_MIN_ZOOM,
    DownloadPlan,
    DownloadProgress,
    DownloadResult,
    GeoBounds,
    MapDownloadError,
    TILE_PROVIDERS,
    bounds_from_center,
    bounds_from_corners,
    create_download_plan,
    download_map_package,
    format_coordinate,
    get_provider_display_map,
    get_tile_provider,
    parse_coordinate_text,
    summarize_plan,
    validate_latitude,
    validate_longitude,
)
from ui import cockpit_theme as theme

try:
    from config import DEFAULT_LAT, DEFAULT_LON, DEFAULT_ZOOM
except Exception:
    DEFAULT_LAT = 37.5665
    DEFAULT_LON = 126.9780
    DEFAULT_ZOOM = 15


class MapDownloadWindow(tk.Toplevel):
    """지도 다운로드 설정 및 실행 팝업."""

    REGION_CENTER = "CENTER"
    REGION_CORNERS = "CORNERS"

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("Map Download Manager")
        self.geometry("1220x820")
        self.minsize(1080, 720)
        self.resizable(True, True)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.current_plan: Optional[DownloadPlan] = None
        self.current_bounds: Optional[GeoBounds] = None
        self.last_result: Optional[DownloadResult] = None
        self.cancel_event: Optional[threading.Event] = None
        self.download_thread: Optional[threading.Thread] = None
        self._last_progress_stage = "IDLE"

        self.provider_display_map = get_provider_display_map()
        provider_names = list(self.provider_display_map.keys())
        default_provider_name = (
            provider_names[0]
            if provider_names
            else "OpenStreetMap Standard"
        )

        default_lat, default_lon = self._get_parent_map_center()
        default_width, default_height = self._get_parent_viewport_size_m()
        default_min_zoom, default_max_zoom = self._get_default_zoom_range()

        self.region_mode_var = tk.StringVar(value=self.REGION_CENTER)
        self.provider_name_var = tk.StringVar(value=default_provider_name)

        self.center_full_var = tk.StringVar(
            value=format_coordinate(default_lat, default_lon)
        )
        self.center_lat_var = tk.StringVar(value=f"{default_lat:.7f}")
        self.center_lon_var = tk.StringVar(value=f"{default_lon:.7f}")
        self.width_m_var = tk.StringVar(value=f"{default_width:.0f}")
        self.height_m_var = tk.StringVar(value=f"{default_height:.0f}")

        initial_bounds = bounds_from_center(
            default_lat,
            default_lon,
            default_width,
            default_height,
        )

        self.start_full_var = tk.StringVar(
            value=format_coordinate(initial_bounds.north, initial_bounds.west)
        )
        self.start_lat_var = tk.StringVar(value=f"{initial_bounds.north:.7f}")
        self.start_lon_var = tk.StringVar(value=f"{initial_bounds.west:.7f}")

        self.end_full_var = tk.StringVar(
            value=format_coordinate(initial_bounds.south, initial_bounds.east)
        )
        self.end_lat_var = tk.StringVar(value=f"{initial_bounds.south:.7f}")
        self.end_lon_var = tk.StringVar(value=f"{initial_bounds.east:.7f}")

        self.min_zoom_var = tk.IntVar(value=default_min_zoom)
        self.max_zoom_var = tk.IntVar(value=default_max_zoom)
        self.max_tile_count_var = tk.StringVar(
            value=str(DEFAULT_MAX_TILE_COUNT)
        )

        default_output_dir = Path.cwd() / "downloaded_maps"
        self.output_dir_var = tk.StringVar(value=str(default_output_dir))
        self.package_name_var = tk.StringVar(
            value=time.strftime("map_%Y%m%d_%H%M%S")
        )
        self.preview_var = tk.BooleanVar(value=True)
        self.overwrite_var = tk.BooleanVar(value=False)

        self.status_var = tk.StringVar(value="STATUS : 다운로드 설정 대기")
        self.summary_provider_var = tk.StringVar(value="MAP      : -")
        self.summary_center_var = tk.StringVar(value="CENTER   : -")
        self.summary_bounds_var = tk.StringVar(value="BOUNDS   : -")
        self.summary_size_var = tk.StringVar(value="SIZE     : -")
        self.summary_zoom_var = tk.StringVar(value="ZOOM     : -")
        self.summary_tiles_var = tk.StringVar(value="TILES    : -")
        self.summary_path_var = tk.StringVar(value="OUTPUT   : -")
        self.progress_text_var = tk.StringVar(value="0 / 0 tiles")
        self.progress_percent_var = tk.DoubleVar(value=0.0)

        self._build_ui()
        self._bind_events()
        self._switch_region_mode()
        self.after(100, self.calculate_plan)
        self.withdraw()

    # ==================================================================
    # Window control
    # ==================================================================
    def show(self) -> None:
        """창을 표시하고 현재 지도 중심값을 보정한다."""
        self.deiconify()
        self.lift()
        self.focus_force()

    def hide(self) -> None:
        """다운로드는 유지한 채 창만 숨긴다."""
        self.withdraw()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    # ==================================================================
    # Initial values from main map
    # ==================================================================
    def _get_parent_map_center(self) -> Tuple[float, float]:
        """현재 GCS 지도 중심 또는 기본 좌표를 반환한다."""
        map_widget = getattr(self.parent, "map_widget", None)

        if map_widget is not None:
            try:
                lat, lon = map_widget.get_position()
                return validate_latitude(lat), validate_longitude(lon)
            except Exception:
                pass

        try:
            lat_entry = getattr(self.parent, "lat_entry", None)
            lon_entry = getattr(self.parent, "lon_entry", None)

            if lat_entry is not None and lon_entry is not None:
                return (
                    validate_latitude(lat_entry.get()),
                    validate_longitude(lon_entry.get()),
                )
        except Exception:
            pass

        return float(DEFAULT_LAT), float(DEFAULT_LON)

    def _get_parent_viewport_bounds(self) -> Optional[GeoBounds]:
        """현재 TkinterMapView 화면 모서리를 GeoBounds로 변환한다."""
        map_widget = getattr(self.parent, "map_widget", None)

        if map_widget is None:
            return None

        converter = getattr(
            map_widget,
            "convert_canvas_coords_to_decimal_coords",
            None,
        )

        if converter is None:
            return None

        try:
            map_widget.update_idletasks()
            width = max(2, int(map_widget.winfo_width()))
            height = max(2, int(map_widget.winfo_height()))

            top_left = converter(0, 0)
            bottom_right = converter(width - 1, height - 1)

            lat1, lon1 = float(top_left[0]), float(top_left[1])
            lat2, lon2 = float(bottom_right[0]), float(bottom_right[1])

            return GeoBounds(
                north=max(lat1, lat2),
                south=min(lat1, lat2),
                east=max(lon1, lon2),
                west=min(lon1, lon2),
            ).validate()
        except Exception:
            return None

    def _get_parent_viewport_size_m(self) -> Tuple[float, float]:
        """현재 지도 화면 크기를 미터 단위로 추정한다."""
        bounds = self._get_parent_viewport_bounds()

        if bounds is None:
            return (
                float(DEFAULT_DOWNLOAD_WIDTH_M),
                float(DEFAULT_DOWNLOAD_HEIGHT_M),
            )

        width_m = max(100.0, bounds.width_m)
        height_m = max(100.0, bounds.height_m)

        return width_m, height_m

    def _get_default_zoom_range(self) -> Tuple[int, int]:
        """현재 지도 줌을 기준으로 안전한 기본 다운로드 줌 범위를 만든다."""
        zoom = int(DEFAULT_ZOOM)
        map_widget = getattr(self.parent, "map_widget", None)

        if map_widget is not None:
            try:
                zoom = int(round(float(getattr(map_widget, "zoom"))))
            except Exception:
                try:
                    zoom = int(round(float(map_widget.get_zoom())))
                except Exception:
                    pass

        zoom = max(1, min(19, zoom))
        return max(0, zoom - 1), zoom

    # ==================================================================
    # UI build
    # ==================================================================
    def _build_ui(self) -> None:
        self._configure_ttk_style()
        self._build_header()
        self._build_body()
        self._build_bottom_bar()

    def _configure_ttk_style(self) -> None:
        style = ttk.Style(self)

        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure(
            "GCS.TCombobox",
            fieldbackground=theme.BG_DARK,
            background=theme.BG_DARK,
            foreground=theme.TEXT_MAIN,
            arrowcolor=theme.ACCENT,
            bordercolor=theme.BORDER_NEON,
            lightcolor=theme.BORDER_NEON,
            darkcolor=theme.BORDER_NEON,
            padding=4,
        )

        style.map(
            "GCS.TCombobox",
            fieldbackground=[("readonly", theme.BG_DARK)],
            foreground=[("readonly", theme.TEXT_MAIN)],
            selectbackground=[("readonly", theme.ACCENT_DARK)],
            selectforeground=[("readonly", theme.TEXT_MAIN)],
        )

        style.configure(
            "GCS.Horizontal.TProgressbar",
            troughcolor=theme.BG_DARK,
            background=theme.ACCENT,
            bordercolor=theme.BORDER_DIM,
            lightcolor=theme.ACCENT,
            darkcolor=theme.ACCENT_DIM,
            thickness=18,
        )

    def _build_header(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=68,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        title_box = tk.Frame(header, bg=theme.BG_DARK)
        title_box.pack(side="left", fill="y", padx=14)

        tk.Label(
            title_box,
            text="MAP DOWNLOAD MANAGER",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 20, "bold"),
            anchor="w",
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(
            title_box,
            text="Coordinate Region → XYZ Tiles → Local Map Package",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(anchor="w")

        self.header_badge_var = tk.StringVar(value="PLAN: NOT READY")

        tk.Label(
            header,
            textvariable=self.header_badge_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            padx=12,
            pady=5,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        ).pack(side="right", padx=14)

    def _build_body(self) -> None:
        body = tk.Frame(self, bg=theme.BG_MAIN)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = tk.Frame(
            body,
            bg=theme.BG_PANEL,
            width=420,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        left.pack(side="left", fill="y", padx=(0, 8))
        left.pack_propagate(False)

        right = tk.Frame(
            body,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        right.pack(side="left", fill="both", expand=True)

        self._build_settings_panel(left)
        self._build_preview_panel(right)

    def _build_settings_panel(self, parent: tk.Frame) -> None:
        canvas = tk.Canvas(
            parent,
            bg=theme.BG_PANEL,
            highlightthickness=0,
            bd=0,
        )
        scrollbar = tk.Scrollbar(
            parent,
            orient="vertical",
            command=canvas.yview,
            bg=theme.BG_DARK,
            troughcolor=theme.BG_PANEL,
            activebackground=theme.ACCENT_DARK,
        )

        self.settings_inner = tk.Frame(canvas, bg=theme.BG_PANEL)
        self.settings_inner.bind(
            "<Configure>",
            lambda _event: canvas.configure(
                scrollregion=canvas.bbox("all")
            ),
        )

        canvas_window = canvas.create_window(
            (0, 0),
            window=self.settings_inner,
            anchor="nw",
        )

        canvas.bind(
            "<Configure>",
            lambda event: canvas.itemconfigure(
                canvas_window,
                width=event.width,
            ),
        )

        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        parent.bind(
            "<MouseWheel>",
            lambda event: canvas.yview_scroll(
                int(-1 * (event.delta / 120)),
                "units",
            ),
        )

        content = self.settings_inner

        self._section_title(content, "MAP SOURCE")

        provider_box = tk.Frame(content, bg=theme.BG_PANEL)
        provider_box.pack(fill="x", padx=12, pady=(0, 8))

        self.provider_combo = ttk.Combobox(
            provider_box,
            textvariable=self.provider_name_var,
            values=list(self.provider_display_map.keys()),
            state="readonly",
            style="GCS.TCombobox",
            font=theme.FONT_LABEL,
        )
        self.provider_combo.pack(fill="x")

        self.provider_info_var = tk.StringVar(value="")
        tk.Label(
            provider_box,
            textvariable=self.provider_info_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8),
            justify="left",
            wraplength=370,
            anchor="w",
        ).pack(fill="x", pady=(5, 0))

        self._divider(content)
        self._section_title(content, "REGION MODE")

        mode_box = tk.Frame(content, bg=theme.BG_PANEL)
        mode_box.pack(fill="x", padx=12, pady=(0, 8))

        self._radio(
            mode_box,
            text="CENTER + WIDTH / HEIGHT",
            variable=self.region_mode_var,
            value=self.REGION_CENTER,
            command=self._switch_region_mode,
        ).pack(anchor="w", pady=2)

        self._radio(
            mode_box,
            text="START / END CORNERS",
            variable=self.region_mode_var,
            value=self.REGION_CORNERS,
            command=self._switch_region_mode,
        ).pack(anchor="w", pady=2)

        self.region_stack = tk.Frame(content, bg=theme.BG_PANEL)
        self.region_stack.pack(fill="x", padx=12, pady=(2, 8))
        self.region_stack.grid_rowconfigure(0, weight=1)
        self.region_stack.grid_columnconfigure(0, weight=1)

        self.center_region_frame = self._build_center_region_frame(
            self.region_stack
        )
        self.corner_region_frame = self._build_corner_region_frame(
            self.region_stack
        )

        self.center_region_frame.grid(row=0, column=0, sticky="nsew")
        self.corner_region_frame.grid(row=0, column=0, sticky="nsew")

        self._divider(content)
        self._section_title(content, "ZOOM / LIMIT")

        zoom_box = tk.Frame(content, bg=theme.BG_PANEL)
        zoom_box.pack(fill="x", padx=12, pady=(0, 8))

        zoom_row = tk.Frame(zoom_box, bg=theme.BG_PANEL)
        zoom_row.pack(fill="x")

        self._compact_numeric_field(
            zoom_row,
            "MIN ZOOM",
            self.min_zoom_var,
            from_=0,
            to=22,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        self._compact_numeric_field(
            zoom_row,
            "MAX ZOOM",
            self.max_zoom_var,
            from_=0,
            to=22,
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        self._entry_row(
            zoom_box,
            "MAX TILE COUNT",
            self.max_tile_count_var,
        )

        self._divider(content)
        self._section_title(content, "OUTPUT")

        output_box = tk.Frame(content, bg=theme.BG_PANEL)
        output_box.pack(fill="x", padx=12, pady=(0, 8))

        self._entry_row(
            output_box,
            "PACKAGE NAME",
            self.package_name_var,
        )

        tk.Label(
            output_box,
            text="OUTPUT DIRECTORY",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(6, 2))

        dir_row = tk.Frame(output_box, bg=theme.BG_PANEL)
        dir_row.pack(fill="x")

        self.output_entry = self._entry(
            dir_row,
            self.output_dir_var,
        )
        self.output_entry.pack(side="left", fill="x", expand=True)

        self._button(
            dir_row,
            "...",
            self.select_output_directory,
            width=4,
        ).pack(side="left", padx=(5, 0))

        option_box = tk.Frame(output_box, bg=theme.BG_PANEL)
        option_box.pack(fill="x", pady=(8, 0))

        self._checkbutton(
            option_box,
            "CREATE PNG PREVIEW",
            self.preview_var,
        ).pack(anchor="w")

        self._checkbutton(
            option_box,
            "OVERWRITE EXISTING PACKAGE",
            self.overwrite_var,
        ).pack(anchor="w")

        self._divider(content)
        self._section_title(content, "PLAN ACTION")

        action_box = tk.Frame(content, bg=theme.BG_PANEL)
        action_box.pack(fill="x", padx=12, pady=(0, 14))

        self._button(
            action_box,
            "CALCULATE DOWNLOAD PLAN",
            self.calculate_plan,
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
        ).pack(fill="x", pady=3)

        self.download_button = self._button(
            action_box,
            "DOWNLOAD MAP PACKAGE",
            self.start_download,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        )
        self.download_button.pack(fill="x", pady=3)

        self.cancel_button = self._button(
            action_box,
            "CANCEL DOWNLOAD",
            self.cancel_download,
            bg=theme.ERROR,
            fg="white",
        )
        self.cancel_button.pack(fill="x", pady=3)
        self.cancel_button.configure(state="disabled")

    def _build_center_region_frame(self, parent: tk.Frame) -> tk.Frame:
        frame = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )

        tk.Label(
            frame,
            text="CENTER COORDINATE",
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 4))

        self._combined_coordinate_row(
            frame,
            "FULL COORDINATE",
            self.center_full_var,
            self.center_lat_var,
            self.center_lon_var,
        )

        split_row = tk.Frame(frame, bg=theme.BG_CARD)
        split_row.pack(fill="x", padx=10, pady=(0, 6))

        self._coordinate_pair_fields(
            split_row,
            self.center_lat_var,
            self.center_lon_var,
        )

        size_row = tk.Frame(frame, bg=theme.BG_CARD)
        size_row.pack(fill="x", padx=10, pady=(2, 6))

        self._compact_entry_field(
            size_row,
            "WIDTH (m)",
            self.width_m_var,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        self._compact_entry_field(
            size_row,
            "HEIGHT (m)",
            self.height_m_var,
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        button_row = tk.Frame(frame, bg=theme.BG_CARD)
        button_row.pack(fill="x", padx=10, pady=(2, 10))

        self._button(
            button_row,
            "USE MAP CENTER",
            self.use_current_map_center,
            width=17,
        ).pack(side="left", fill="x", expand=True, padx=(0, 3))

        self._button(
            button_row,
            "USE MAP VIEW",
            self.use_current_map_view_center,
            width=17,
        ).pack(side="left", fill="x", expand=True, padx=(3, 0))

        return frame

    def _build_corner_region_frame(self, parent: tk.Frame) -> tk.Frame:
        frame = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )

        tk.Label(
            frame,
            text="START CORNER",
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 4))

        self._combined_coordinate_row(
            frame,
            "FULL COORDINATE",
            self.start_full_var,
            self.start_lat_var,
            self.start_lon_var,
        )

        start_pair = tk.Frame(frame, bg=theme.BG_CARD)
        start_pair.pack(fill="x", padx=10, pady=(0, 8))
        self._coordinate_pair_fields(
            start_pair,
            self.start_lat_var,
            self.start_lon_var,
        )

        tk.Label(
            frame,
            text="END CORNER",
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(2, 4))

        self._combined_coordinate_row(
            frame,
            "FULL COORDINATE",
            self.end_full_var,
            self.end_lat_var,
            self.end_lon_var,
        )

        end_pair = tk.Frame(frame, bg=theme.BG_CARD)
        end_pair.pack(fill="x", padx=10, pady=(0, 8))
        self._coordinate_pair_fields(
            end_pair,
            self.end_lat_var,
            self.end_lon_var,
        )

        button_row = tk.Frame(frame, bg=theme.BG_CARD)
        button_row.pack(fill="x", padx=10, pady=(2, 10))

        self._button(
            button_row,
            "USE CURRENT MAP VIEW",
            self.use_current_map_view_corners,
        ).pack(fill="x")

        return frame

    def _build_preview_panel(self, parent: tk.Frame) -> None:
        top = tk.Frame(parent, bg=theme.BG_PANEL)
        top.pack(fill="both", expand=True, padx=10, pady=10)

        self._section_title(top, "DOWNLOAD AREA PREVIEW")

        self.preview_canvas = tk.Canvas(
            top,
            bg=theme.BG_DARK,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
            bd=0,
            height=330,
        )
        self.preview_canvas.pack(fill="both", expand=True, pady=(0, 10))
        self.preview_canvas.bind(
            "<Configure>",
            lambda _event: self._draw_bounds_preview(),
        )

        info_frame = tk.Frame(
            top,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        info_frame.pack(fill="x", pady=(0, 10))

        for variable in (
            self.summary_provider_var,
            self.summary_center_var,
            self.summary_bounds_var,
            self.summary_size_var,
            self.summary_zoom_var,
            self.summary_tiles_var,
            self.summary_path_var,
        ):
            tk.Label(
                info_frame,
                textvariable=variable,
                bg=theme.BG_CARD,
                fg=theme.TEXT_MAIN,
                font=("Consolas", 9),
                anchor="w",
                justify="left",
            ).pack(fill="x", padx=10, pady=2)

        progress_frame = tk.Frame(
            top,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        progress_frame.pack(fill="x")

        progress_header = tk.Frame(progress_frame, bg=theme.BG_CARD)
        progress_header.pack(fill="x", padx=10, pady=(8, 4))

        tk.Label(
            progress_header,
            text="DOWNLOAD PROGRESS",
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
        ).pack(side="left")

        tk.Label(
            progress_header,
            textvariable=self.progress_text_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
        ).pack(side="right")

        self.progress_bar = ttk.Progressbar(
            progress_frame,
            variable=self.progress_percent_var,
            maximum=100.0,
            style="GCS.Horizontal.TProgressbar",
        )
        self.progress_bar.pack(fill="x", padx=10, pady=(0, 8))

        tk.Label(
            progress_frame,
            textvariable=self.status_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 9),
            anchor="w",
            justify="left",
            wraplength=700,
        ).pack(fill="x", padx=10, pady=(0, 8))

        result_buttons = tk.Frame(progress_frame, bg=theme.BG_CARD)
        result_buttons.pack(fill="x", padx=10, pady=(0, 10))

        self._button(
            result_buttons,
            "OPEN OUTPUT FOLDER",
            self.open_output_folder,
            width=20,
        ).pack(side="left", padx=(0, 4))

        self._button(
            result_buttons,
            "NEW PACKAGE NAME",
            self.generate_package_name,
            width=20,
        ).pack(side="left", padx=4)

        self._button(
            result_buttons,
            "RESET DEFAULTS",
            self.reset_defaults,
            width=18,
        ).pack(side="right", padx=(4, 0))

    def _build_bottom_bar(self) -> None:
        bottom = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=42,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        bottom.pack(side="bottom", fill="x")
        bottom.pack_propagate(False)

        tk.Label(
            bottom,
            text=(
                "Public tile servers are intended for small prototype downloads. "
                "Reduce area or zoom when tile count is high."
            ),
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8),
            anchor="w",
        ).pack(side="left", padx=12)

        self._button(
            bottom,
            "CLOSE",
            self.hide,
            width=12,
        ).pack(side="right", padx=10, pady=6)

    # ==================================================================
    # UI helper widgets
    # ==================================================================
    def _section_title(self, parent: tk.Widget, text: str) -> None:
        tk.Label(
            parent,
            text=text,
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=theme.FONT_SUBTITLE,
            anchor="w",
        ).pack(fill="x", padx=12, pady=(10, 6))

    def _divider(self, parent: tk.Widget) -> None:
        tk.Frame(
            parent,
            bg=theme.BORDER_DIM,
            height=1,
        ).pack(fill="x", padx=10, pady=4)

    def _button(
        self,
        parent: tk.Widget,
        text: str,
        command,
        width: int = 18,
        bg: str = theme.BG_DARK,
        fg: str = theme.ACCENT,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            width=width,
            bg=bg,
            fg=fg,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            disabledforeground=theme.TEXT_DIM,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
        )

    def _entry(
        self,
        parent: tk.Widget,
        variable,
        justify: str = "left",
    ) -> tk.Entry:
        return tk.Entry(
            parent,
            textvariable=variable,
            justify=justify,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            selectbackground=theme.ACCENT_DARK,
            selectforeground=theme.TEXT_MAIN,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_DIM,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            font=("Consolas", 9),
        )

    def _entry_row(
        self,
        parent: tk.Widget,
        label: str,
        variable,
    ) -> tk.Entry:
        tk.Label(
            parent,
            text=label,
            bg=parent.cget("bg"),
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(6, 2))

        entry = self._entry(parent, variable)
        entry.pack(fill="x")
        return entry

    def _compact_entry_field(
        self,
        parent: tk.Widget,
        label: str,
        variable,
    ) -> tk.Frame:
        frame = tk.Frame(parent, bg=parent.cget("bg"))

        tk.Label(
            frame,
            text=label,
            bg=frame.cget("bg"),
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 2))

        self._entry(frame, variable, justify="center").pack(fill="x")
        return frame

    def _compact_numeric_field(
        self,
        parent: tk.Widget,
        label: str,
        variable,
        from_: int,
        to: int,
    ) -> tk.Frame:
        frame = tk.Frame(parent, bg=parent.cget("bg"))

        tk.Label(
            frame,
            text=label,
            bg=frame.cget("bg"),
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(0, 2))

        spinbox = tk.Spinbox(
            frame,
            from_=from_,
            to=to,
            textvariable=variable,
            justify="center",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            buttonbackground=theme.ACCENT_DARK,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_DIM,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            font=("Consolas", 9),
        )
        spinbox.pack(fill="x")
        return frame

    def _combined_coordinate_row(
        self,
        parent: tk.Widget,
        label: str,
        full_variable: tk.StringVar,
        lat_variable: tk.StringVar,
        lon_variable: tk.StringVar,
    ) -> None:
        tk.Label(
            parent,
            text=label,
            bg=parent.cget("bg"),
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(2, 2))

        row = tk.Frame(parent, bg=parent.cget("bg"))
        row.pack(fill="x", padx=10, pady=(0, 4))

        entry = self._entry(row, full_variable)
        entry.pack(side="left", fill="x", expand=True)

        entry.bind(
            "<Return>",
            lambda _event: self._split_coordinate(
                full_variable,
                lat_variable,
                lon_variable,
                show_error=True,
            ),
        )

        self._button(
            row,
            "SPLIT",
            lambda: self._split_coordinate(
                full_variable,
                lat_variable,
                lon_variable,
                show_error=True,
            ),
            width=7,
        ).pack(side="left", padx=(5, 0))

    def _coordinate_pair_fields(
        self,
        parent: tk.Widget,
        lat_variable: tk.StringVar,
        lon_variable: tk.StringVar,
    ) -> None:
        lat_box = self._compact_entry_field(
            parent,
            "LATITUDE",
            lat_variable,
        )
        lat_box.pack(side="left", fill="x", expand=True, padx=(0, 4))

        lon_box = self._compact_entry_field(
            parent,
            "LONGITUDE",
            lon_variable,
        )
        lon_box.pack(side="left", fill="x", expand=True, padx=(4, 0))

    def _radio(
        self,
        parent: tk.Widget,
        text: str,
        variable,
        value,
        command=None,
    ) -> tk.Radiobutton:
        return tk.Radiobutton(
            parent,
            text=text,
            variable=variable,
            value=value,
            command=command,
            bg=parent.cget("bg"),
            fg=theme.TEXT_MAIN,
            activebackground=parent.cget("bg"),
            activeforeground=theme.ACCENT,
            selectcolor=theme.BG_DARK,
            font=theme.FONT_SMALL,
            anchor="w",
        )

    def _checkbutton(
        self,
        parent: tk.Widget,
        text: str,
        variable,
    ) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent,
            text=text,
            variable=variable,
            bg=parent.cget("bg"),
            fg=theme.TEXT_MAIN,
            activebackground=parent.cget("bg"),
            activeforeground=theme.ACCENT,
            selectcolor=theme.BG_DARK,
            font=theme.FONT_SMALL,
            anchor="w",
        )

    # ==================================================================
    # Event binding / region switching
    # ==================================================================
    def _bind_events(self) -> None:
        self.provider_combo.bind(
            "<<ComboboxSelected>>",
            self._on_provider_changed,
        )

        for variable in (
            self.center_lat_var,
            self.center_lon_var,
            self.width_m_var,
            self.height_m_var,
            self.start_lat_var,
            self.start_lon_var,
            self.end_lat_var,
            self.end_lon_var,
            self.package_name_var,
            self.output_dir_var,
            self.max_tile_count_var,
        ):
            variable.trace_add("write", self._invalidate_plan)

        self.min_zoom_var.trace_add("write", self._invalidate_plan)
        self.max_zoom_var.trace_add("write", self._invalidate_plan)
        self.region_mode_var.trace_add("write", self._invalidate_plan)
        self.preview_var.trace_add("write", self._invalidate_plan)

        self._update_provider_info()

    def _invalidate_plan(self, *_args) -> None:
        if self._is_downloading():
            return

        self.current_plan = None
        self.header_badge_var.set("PLAN: CHANGED")

    def _switch_region_mode(self) -> None:
        mode = self.region_mode_var.get().upper()

        if mode == self.REGION_CORNERS:
            self.corner_region_frame.tkraise()
        else:
            self.center_region_frame.tkraise()

        self.current_plan = None
        self._draw_bounds_preview()

    def _on_provider_changed(self, _event=None) -> None:
        self._update_provider_info()
        self._clamp_zoom_for_provider()
        self._invalidate_plan()

    def _update_provider_info(self) -> None:
        try:
            provider = self._get_selected_provider()
            self.provider_info_var.set(
                f"ZOOM {provider.min_zoom}~{provider.max_zoom}\n"
                f"{provider.attribution}"
            )
        except Exception as exc:
            self.provider_info_var.set(str(exc))

    def _clamp_zoom_for_provider(self) -> None:
        try:
            provider = self._get_selected_provider()
            min_zoom = max(provider.min_zoom, int(self.min_zoom_var.get()))
            max_zoom = min(provider.max_zoom, int(self.max_zoom_var.get()))

            if min_zoom > max_zoom:
                min_zoom = max_zoom

            self.min_zoom_var.set(min_zoom)
            self.max_zoom_var.set(max_zoom)
        except Exception:
            pass

    # ==================================================================
    # Coordinate handling
    # ==================================================================
    def _split_coordinate(
        self,
        full_variable: tk.StringVar,
        lat_variable: tk.StringVar,
        lon_variable: tk.StringVar,
        show_error: bool = True,
    ) -> bool:
        """통합 좌표 문자열을 위도와 경도로 자동 분할한다."""
        try:
            latitude, longitude = parse_coordinate_text(
                full_variable.get()
            )

            lat_variable.set(f"{latitude:.7f}")
            lon_variable.set(f"{longitude:.7f}")
            full_variable.set(format_coordinate(latitude, longitude))

            self.status_var.set(
                f"STATUS : 좌표 분할 완료 "
                f"({latitude:.7f}, {longitude:.7f})"
            )
            return True

        except Exception as exc:
            if show_error:
                messagebox.showerror(
                    "Coordinate Parse Error",
                    str(exc),
                    parent=self,
                )
            return False

    def _sync_full_coordinate(
        self,
        full_variable: tk.StringVar,
        lat_variable: tk.StringVar,
        lon_variable: tk.StringVar,
    ) -> Tuple[float, float]:
        latitude = validate_latitude(lat_variable.get())
        longitude = validate_longitude(lon_variable.get())
        full_variable.set(format_coordinate(latitude, longitude))
        return latitude, longitude

    def _build_bounds_from_ui(self) -> GeoBounds:
        mode = self.region_mode_var.get().upper()

        if mode == self.REGION_CORNERS:
            start_lat, start_lon = self._sync_full_coordinate(
                self.start_full_var,
                self.start_lat_var,
                self.start_lon_var,
            )
            end_lat, end_lon = self._sync_full_coordinate(
                self.end_full_var,
                self.end_lat_var,
                self.end_lon_var,
            )

            return bounds_from_corners(
                start_lat,
                start_lon,
                end_lat,
                end_lon,
            )

        center_lat, center_lon = self._sync_full_coordinate(
            self.center_full_var,
            self.center_lat_var,
            self.center_lon_var,
        )

        width_m = float(self.width_m_var.get())
        height_m = float(self.height_m_var.get())

        return bounds_from_center(
            center_lat,
            center_lon,
            width_m,
            height_m,
        )

    # ==================================================================
    # Current map presets
    # ==================================================================
    def use_current_map_center(self) -> None:
        latitude, longitude = self._get_parent_map_center()
        self.center_lat_var.set(f"{latitude:.7f}")
        self.center_lon_var.set(f"{longitude:.7f}")
        self.center_full_var.set(format_coordinate(latitude, longitude))
        self.region_mode_var.set(self.REGION_CENTER)
        self._switch_region_mode()
        self.status_var.set("STATUS : 현재 지도 중심 좌표를 적용했습니다.")
        self.calculate_plan()

    def use_current_map_view_center(self) -> None:
        bounds = self._get_parent_viewport_bounds()

        if bounds is None:
            latitude, longitude = self._get_parent_map_center()
            width_m = float(DEFAULT_DOWNLOAD_WIDTH_M)
            height_m = float(DEFAULT_DOWNLOAD_HEIGHT_M)
        else:
            latitude = bounds.center_lat
            longitude = bounds.center_lon
            width_m = bounds.width_m
            height_m = bounds.height_m

        self.center_lat_var.set(f"{latitude:.7f}")
        self.center_lon_var.set(f"{longitude:.7f}")
        self.center_full_var.set(format_coordinate(latitude, longitude))
        self.width_m_var.set(f"{width_m:.1f}")
        self.height_m_var.set(f"{height_m:.1f}")
        self.region_mode_var.set(self.REGION_CENTER)
        self._switch_region_mode()
        self.status_var.set("STATUS : 현재 지도 화면 범위를 중심 방식으로 적용했습니다.")
        self.calculate_plan()

    def use_current_map_view_corners(self) -> None:
        bounds = self._get_parent_viewport_bounds()

        if bounds is None:
            latitude, longitude = self._get_parent_map_center()
            bounds = bounds_from_center(
                latitude,
                longitude,
                DEFAULT_DOWNLOAD_WIDTH_M,
                DEFAULT_DOWNLOAD_HEIGHT_M,
            )

        # 화면의 북서쪽과 남동쪽을 두 모서리로 사용한다.
        self.start_lat_var.set(f"{bounds.north:.7f}")
        self.start_lon_var.set(f"{bounds.west:.7f}")
        self.start_full_var.set(
            format_coordinate(bounds.north, bounds.west)
        )

        self.end_lat_var.set(f"{bounds.south:.7f}")
        self.end_lon_var.set(f"{bounds.east:.7f}")
        self.end_full_var.set(
            format_coordinate(bounds.south, bounds.east)
        )

        self.region_mode_var.set(self.REGION_CORNERS)
        self._switch_region_mode()
        self.status_var.set("STATUS : 현재 지도 화면의 두 모서리를 적용했습니다.")
        self.calculate_plan()

    # ==================================================================
    # Provider / plan
    # ==================================================================
    def _get_selected_provider(self):
        display_name = self.provider_name_var.get().strip()
        provider_key = self.provider_display_map.get(display_name)

        if provider_key is None:
            raise MapDownloadError(
                f"지도 종류를 찾을 수 없습니다: {display_name}"
            )

        return get_tile_provider(provider_key)

    def calculate_plan(self) -> Optional[DownloadPlan]:
        """현재 입력값으로 다운로드 계획을 생성한다."""
        if self._is_downloading():
            return self.current_plan

        try:
            bounds = self._build_bounds_from_ui()
            provider = self._get_selected_provider()
            min_zoom = int(self.min_zoom_var.get())
            max_zoom = int(self.max_zoom_var.get())
            max_tile_count = int(self.max_tile_count_var.get())

            if min_zoom > max_zoom:
                raise MapDownloadError(
                    "MIN ZOOM은 MAX ZOOM보다 클 수 없습니다."
                )

            output_directory = self.output_dir_var.get().strip()
            package_name = self.package_name_var.get().strip()

            if not output_directory:
                raise MapDownloadError("출력 폴더를 선택하세요.")

            if not package_name:
                raise MapDownloadError("패키지 이름을 입력하세요.")

            plan = create_download_plan(
                provider_key=provider.key,
                bounds=bounds,
                min_zoom=min_zoom,
                max_zoom=max_zoom,
                output_directory=output_directory,
                package_name=package_name,
                create_preview_image=self.preview_var.get(),
                max_tile_count=max_tile_count,
            )

            self.current_bounds = bounds
            self.current_plan = plan
            self._update_plan_summary(plan)
            self._draw_bounds_preview()

            self.header_badge_var.set(
                f"PLAN: {plan.total_tiles} TILES"
            )
            self.status_var.set(
                f"STATUS : 다운로드 계획 생성 완료 / "
                f"{plan.total_tiles} tiles"
            )

            return plan

        except Exception as exc:
            self.current_plan = None
            self.current_bounds = None
            self.header_badge_var.set("PLAN: ERROR")
            self.status_var.set(f"STATUS : 계획 생성 실패 / {exc}")
            self._clear_plan_summary()
            self._draw_bounds_preview(error_text=str(exc))

            messagebox.showerror(
                "Download Plan Error",
                str(exc),
                parent=self,
            )
            return None

    def _update_plan_summary(self, plan: DownloadPlan) -> None:
        summary = summarize_plan(plan)

        self.summary_provider_var.set(
            f"MAP      : {summary['provider']}"
        )
        self.summary_center_var.set(
            f"CENTER   : "
            f"{summary['center_lat']:.7f}, "
            f"{summary['center_lon']:.7f}"
        )
        self.summary_bounds_var.set(
            f"BOUNDS   : N {summary['north']:.7f} / "
            f"S {summary['south']:.7f} / "
            f"E {summary['east']:.7f} / "
            f"W {summary['west']:.7f}"
        )
        self.summary_size_var.set(
            f"SIZE     : {summary['width_m']:.1f}m × "
            f"{summary['height_m']:.1f}m"
        )
        self.summary_zoom_var.set(
            f"ZOOM     : {summary['min_zoom']} ~ "
            f"{summary['max_zoom']}"
        )
        self.summary_tiles_var.set(
            f"TILES    : {summary['total_tiles']}"
        )
        self.summary_path_var.set(
            f"OUTPUT   : {summary['package_directory']}"
        )

    def _clear_plan_summary(self) -> None:
        self.summary_provider_var.set("MAP      : -")
        self.summary_center_var.set("CENTER   : -")
        self.summary_bounds_var.set("BOUNDS   : -")
        self.summary_size_var.set("SIZE     : -")
        self.summary_zoom_var.set("ZOOM     : -")
        self.summary_tiles_var.set("TILES    : -")
        self.summary_path_var.set("OUTPUT   : -")

    # ==================================================================
    # Preview drawing
    # ==================================================================
    def _draw_bounds_preview(self, error_text: Optional[str] = None) -> None:
        canvas = getattr(self, "preview_canvas", None)

        if canvas is None:
            return

        canvas.delete("all")
        width = max(300, canvas.winfo_width())
        height = max(220, canvas.winfo_height())

        canvas.create_text(
            14,
            12,
            text="DOWNLOAD REGION",
            fill=theme.ACCENT,
            font=("Consolas", 11, "bold"),
            anchor="nw",
        )

        if error_text:
            canvas.create_text(
                width / 2,
                height / 2,
                text=f"PLAN ERROR\n{error_text}",
                fill=theme.ERROR,
                font=("Consolas", 11, "bold"),
                justify="center",
                width=width - 80,
            )
            return

        bounds = self.current_bounds

        if bounds is None:
            try:
                bounds = self._build_bounds_from_ui()
            except Exception:
                bounds = None

        if bounds is None:
            canvas.create_text(
                width / 2,
                height / 2,
                text="Calculate a download plan to preview the area.",
                fill=theme.TEXT_MUTED,
                font=("Consolas", 10),
            )
            return

        margin_x = 90
        margin_y = 55
        left = margin_x
        top = margin_y
        right = width - margin_x
        bottom = height - margin_y

        canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            outline=theme.ACCENT,
            width=3,
            fill=theme.ACCENT_DARK,
        )

        center_x = (left + right) / 2
        center_y = (top + bottom) / 2

        canvas.create_line(
            center_x,
            top,
            center_x,
            bottom,
            fill=theme.BORDER_DIM,
            dash=(5, 5),
        )
        canvas.create_line(
            left,
            center_y,
            right,
            center_y,
            fill=theme.BORDER_DIM,
            dash=(5, 5),
        )

        canvas.create_oval(
            center_x - 5,
            center_y - 5,
            center_x + 5,
            center_y + 5,
            fill=theme.WARNING,
            outline=theme.WARNING,
        )

        canvas.create_text(
            center_x,
            top - 20,
            text=f"N {bounds.north:.7f}",
            fill=theme.TEXT_MAIN,
            font=("Consolas", 9),
        )
        canvas.create_text(
            center_x,
            bottom + 20,
            text=f"S {bounds.south:.7f}",
            fill=theme.TEXT_MAIN,
            font=("Consolas", 9),
        )
        canvas.create_text(
            right + 12,
            center_y,
            text=f"E\n{bounds.east:.7f}",
            fill=theme.TEXT_MAIN,
            font=("Consolas", 9),
            anchor="w",
            justify="left",
        )
        canvas.create_text(
            left - 12,
            center_y,
            text=f"W\n{bounds.west:.7f}",
            fill=theme.TEXT_MAIN,
            font=("Consolas", 9),
            anchor="e",
            justify="right",
        )

        canvas.create_text(
            center_x,
            center_y + 18,
            text=(
                f"CENTER\n"
                f"{bounds.center_lat:.7f}, {bounds.center_lon:.7f}"
            ),
            fill=theme.WARNING,
            font=("Consolas", 9, "bold"),
            justify="center",
        )

        canvas.create_text(
            center_x,
            bottom - 24,
            text=(
                f"{bounds.width_m:.1f}m × "
                f"{bounds.height_m:.1f}m"
            ),
            fill=theme.TEXT_MAIN,
            font=("Consolas", 10, "bold"),
        )

        # 시작/종료 모서리 모드에서는 두 입력점을 별도 표시한다.
        if self.region_mode_var.get().upper() == self.REGION_CORNERS:
            canvas.create_oval(
                left - 6,
                top - 6,
                left + 6,
                top + 6,
                fill=theme.SUCCESS,
                outline=theme.SUCCESS,
            )
            canvas.create_text(
                left + 10,
                top + 10,
                text="START CORNER",
                fill=theme.SUCCESS,
                font=("Consolas", 8, "bold"),
                anchor="nw",
            )

            canvas.create_oval(
                right - 6,
                bottom - 6,
                right + 6,
                bottom + 6,
                fill=theme.ERROR,
                outline=theme.ERROR,
            )
            canvas.create_text(
                right - 10,
                bottom - 10,
                text="END CORNER",
                fill=theme.ERROR,
                font=("Consolas", 8, "bold"),
                anchor="se",
            )

    # ==================================================================
    # Download execution
    # ==================================================================
    def _is_downloading(self) -> bool:
        return bool(
            self.download_thread
            and self.download_thread.is_alive()
        )

    def start_download(self) -> None:
        if self._is_downloading():
            messagebox.showinfo(
                "Map Download",
                "이미 지도 다운로드가 진행 중입니다.",
                parent=self,
            )
            return

        plan = self.calculate_plan()

        if plan is None:
            return

        confirm = messagebox.askyesno(
            "Start Map Download",
            (
                f"Map: {get_tile_provider(plan.provider_key).display_name}\n"
                f"Zoom: {plan.min_zoom} ~ {plan.max_zoom}\n"
                f"Tiles: {plan.total_tiles}\n"
                f"Size: {plan.bounds.width_m:.1f}m × "
                f"{plan.bounds.height_m:.1f}m\n\n"
                "다운로드를 시작하시겠습니까?"
            ),
            parent=self,
        )

        if not confirm:
            return

        self.cancel_event = threading.Event()
        self.progress_percent_var.set(0.0)
        self.progress_text_var.set(f"0 / {plan.total_tiles} tiles")
        self.status_var.set("STATUS : 지도 다운로드 시작")
        self.header_badge_var.set("DOWNLOAD: RUNNING")
        self._set_download_controls(True)

        overwrite = bool(self.overwrite_var.get())

        self.download_thread = threading.Thread(
            target=self._download_worker,
            args=(plan, overwrite),
            daemon=True,
        )
        self.download_thread.start()

    def _download_worker(
        self,
        plan: DownloadPlan,
        overwrite: bool,
    ) -> None:
        try:
            result = download_map_package(
                plan=plan,
                progress_callback=self._on_download_progress_thread,
                cancel_event=self.cancel_event,
                overwrite_existing=overwrite,
            )

            self.after(0, lambda: self._finish_download(result))

        except Exception as exc:
            self.after(0, lambda: self._fail_download(exc))

    def _on_download_progress_thread(
        self,
        progress: DownloadProgress,
    ) -> None:
        try:
            self.after(
                0,
                lambda item=progress: self._apply_download_progress(item),
            )
        except Exception:
            pass

    def _apply_download_progress(
        self,
        progress: DownloadProgress,
    ) -> None:
        self._last_progress_stage = progress.stage
        self.progress_percent_var.set(progress.percent)
        self.progress_text_var.set(
            f"{progress.completed_tiles} / "
            f"{progress.total_tiles} tiles "
            f"({progress.percent:.1f}%)"
        )
        self.status_var.set(
            f"STATUS : {progress.stage} / {progress.message}"
        )

        if progress.stage == "DOWNLOADING" and progress.zoom is not None:
            self.header_badge_var.set(
                f"DOWNLOAD: Z{progress.zoom} {progress.percent:.0f}%"
            )
        elif progress.stage == "STITCHING":
            self.header_badge_var.set("DOWNLOAD: PREVIEW")
        elif progress.stage == "COMPLETE":
            self.header_badge_var.set("DOWNLOAD: COMPLETE")
        elif progress.stage == "CANCELLED":
            self.header_badge_var.set("DOWNLOAD: CANCELLED")

    def _finish_download(self, result: DownloadResult) -> None:
        self.last_result = result
        self._set_download_controls(False)

        if result.message == "지도 다운로드가 취소되었습니다.":
            self.header_badge_var.set("DOWNLOAD: CANCELLED")
            self.status_var.set("STATUS : 지도 다운로드가 취소되었습니다.")
            return

        self.progress_percent_var.set(100.0)
        self.header_badge_var.set(
            "DOWNLOAD: COMPLETE" if result.success else "DOWNLOAD: PARTIAL"
        )
        self.status_var.set(
            f"STATUS : {result.message} / "
            f"downloaded={result.downloaded_tiles}, "
            f"skipped={result.skipped_tiles}, "
            f"failed={len(result.failed_tiles)}"
        )

        details = (
            f"{result.message}\n\n"
            f"Downloaded: {result.downloaded_tiles}\n"
            f"Skipped: {result.skipped_tiles}\n"
            f"Failed: {len(result.failed_tiles)}\n"
            f"Elapsed: {result.elapsed_seconds:.1f}s\n\n"
            f"Output:\n{result.package_directory}"
        )

        if result.success:
            messagebox.showinfo(
                "Map Download Complete",
                details,
                parent=self,
            )
        else:
            messagebox.showwarning(
                "Map Download Finished",
                details,
                parent=self,
            )

    def _fail_download(self, exc: Exception) -> None:
        self._set_download_controls(False)
        self.header_badge_var.set("DOWNLOAD: ERROR")
        self.status_var.set(f"STATUS : 지도 다운로드 실패 / {exc}")

        messagebox.showerror(
            "Map Download Error",
            str(exc),
            parent=self,
        )

    def cancel_download(self) -> None:
        if not self._is_downloading():
            return

        if self.cancel_event is not None:
            self.cancel_event.set()
            self.status_var.set("STATUS : 다운로드 취소 요청 중...")
            self.header_badge_var.set("DOWNLOAD: CANCELLING")
            self.cancel_button.configure(state="disabled")

    def _set_download_controls(self, downloading: bool) -> None:
        self.download_button.configure(
            state="disabled" if downloading else "normal"
        )
        self.cancel_button.configure(
            state="normal" if downloading else "disabled"
        )
        self.provider_combo.configure(
            state="disabled" if downloading else "readonly"
        )

    # ==================================================================
    # Output / reset helpers
    # ==================================================================
    def select_output_directory(self) -> None:
        initial = self.output_dir_var.get().strip() or str(Path.cwd())
        selected = filedialog.askdirectory(
            title="Select Map Download Directory",
            initialdir=initial,
            parent=self,
        )

        if selected:
            self.output_dir_var.set(selected)

    def generate_package_name(self) -> None:
        self.package_name_var.set(
            time.strftime("map_%Y%m%d_%H%M%S")
        )

    def open_output_folder(self) -> None:
        if self.last_result and self.last_result.package_directory:
            target = Path(self.last_result.package_directory)
        elif self.current_plan:
            target = (
                Path(self.current_plan.output_directory)
                / self.current_plan.package_name
            )
        else:
            target = Path(self.output_dir_var.get().strip())

        target.mkdir(parents=True, exist_ok=True)

        try:
            if sys.platform.startswith("win"):
                os.startfile(str(target))  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(target)])
            else:
                subprocess.Popen(["xdg-open", str(target)])
        except Exception as exc:
            messagebox.showerror(
                "Open Folder Error",
                str(exc),
                parent=self,
            )

    def reset_defaults(self) -> None:
        if self._is_downloading():
            messagebox.showwarning(
                "Map Download",
                "다운로드 진행 중에는 설정을 초기화할 수 없습니다.",
                parent=self,
            )
            return

        default_lat, default_lon = self._get_parent_map_center()
        default_width, default_height = self._get_parent_viewport_size_m()
        default_min_zoom, default_max_zoom = self._get_default_zoom_range()

        self.region_mode_var.set(self.REGION_CENTER)
        self.center_lat_var.set(f"{default_lat:.7f}")
        self.center_lon_var.set(f"{default_lon:.7f}")
        self.center_full_var.set(format_coordinate(default_lat, default_lon))
        self.width_m_var.set(f"{default_width:.1f}")
        self.height_m_var.set(f"{default_height:.1f}")

        bounds = bounds_from_center(
            default_lat,
            default_lon,
            default_width,
            default_height,
        )
        self.start_lat_var.set(f"{bounds.north:.7f}")
        self.start_lon_var.set(f"{bounds.west:.7f}")
        self.start_full_var.set(format_coordinate(bounds.north, bounds.west))
        self.end_lat_var.set(f"{bounds.south:.7f}")
        self.end_lon_var.set(f"{bounds.east:.7f}")
        self.end_full_var.set(format_coordinate(bounds.south, bounds.east))

        self.min_zoom_var.set(default_min_zoom)
        self.max_zoom_var.set(default_max_zoom)
        self.max_tile_count_var.set(str(DEFAULT_MAX_TILE_COUNT))
        self.preview_var.set(True)
        self.overwrite_var.set(False)
        self.generate_package_name()
        self.progress_percent_var.set(0.0)
        self.progress_text_var.set("0 / 0 tiles")
        self.last_result = None
        self._switch_region_mode()
        self.calculate_plan()


# ======================================================================
# Standalone UI test
# ======================================================================
def _standalone_test() -> None:
    """메인 GCS 없이 창의 레이아웃과 좌표 파싱을 확인한다."""
    root = tk.Tk()
    root.withdraw()

    window = MapDownloadWindow(root)
    window.show()

    root.mainloop()


if __name__ == "__main__":
    _standalone_test()
