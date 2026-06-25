"""Path Analysis Window.

Cockpit UI 테마에 맞춘 Draw Path 분석 결과 창.

역할:
- Draw Path 분석 결과 표시
- Raw Points / Simplified Points / Waypoint Count 표시
- 총 거리 표시
- Bounds 표시
- Geo Points 미리보기
- Editing Mission 생성 상태 확인
- Mission 관련 창으로 연결

main_window.py에서 사용하는 메서드:
- show()
- hide()
- toggle()
- update_analysis(analysis)
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from ui import cockpit_theme as theme


class PathAnalysisWindow(tk.Toplevel):
    """Draw Path 분석 결과 표시 창."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent
        self.analysis = None

        self.title("Path Analysis")
        self.geometry("760x720")
        self.minsize(680, 600)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        # ------------------------------------------------------------
        # Vars
        # ------------------------------------------------------------
        self.header_badge_var = tk.StringVar(value="PATH: NONE")

        self.raw_count_var = tk.StringVar(value="-")
        self.simplified_count_var = tk.StringVar(value="-")
        self.waypoint_count_var = tk.StringVar(value="-")
        self.distance_var = tk.StringVar(value="-")

        self.bounds_var = tk.StringVar(value="-")
        self.start_var = tk.StringVar(value="-")
        self.end_var = tk.StringVar(value="-")

        self.status_var = tk.StringVar(value="Draw Path 분석 결과가 없습니다.")
        self.mission_status_var = tk.StringVar(value="MISSION: NOT GENERATED")

        self._build_ui()
        self.withdraw()

    # ============================================================
    # Window Control
    # ============================================================
    def show(self) -> None:
        self.deiconify()
        self.lift()

    def hide(self) -> None:
        self.withdraw()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    # ============================================================
    # UI Build
    # ============================================================
    def _build_ui(self) -> None:
        self._build_header()
        self._build_body()
        self._build_bottom_bar()

    def _build_header(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=66,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        title_box = tk.Frame(header, bg=theme.BG_DARK)
        title_box.pack(side="left", fill="y", padx=14)

        tk.Label(
            title_box,
            text="PATH ANALYSIS",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 20, "bold"),
            anchor="w",
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(
            title_box,
            text="Draw Path → Simplified Path → Waypoint Mission",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(anchor="w")

        tk.Label(
            header,
            textvariable=self.header_badge_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=4,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        ).pack(side="right", padx=12)

    def _build_body(self) -> None:
        body = tk.Frame(self, bg=theme.BG_MAIN)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = tk.Frame(
            body,
            bg=theme.BG_PANEL,
            width=310,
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

        self._build_summary_panel(left)
        self._build_points_panel(right)

    def _build_summary_panel(self, parent) -> None:
        self._section_title(parent, "PATH SUMMARY")

        summary_card = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        summary_card.pack(fill="x", padx=10, pady=(0, 10))

        self._kv(summary_card, "RAW POINTS", self.raw_count_var)
        self._kv(summary_card, "SIM POINTS", self.simplified_count_var)
        self._kv(summary_card, "WAYPOINTS", self.waypoint_count_var)
        self._kv(summary_card, "DISTANCE", self.distance_var)

        self._divider(parent)

        self._section_title(parent, "GEO INFO")

        geo_card = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        geo_card.pack(fill="x", padx=10, pady=(0, 10))

        self._multi_label(geo_card, "START", self.start_var)
        self._multi_label(geo_card, "END", self.end_var)
        self._multi_label(geo_card, "BOUNDS", self.bounds_var)

        self._divider(parent)

        self._section_title(parent, "MISSION STATE")

        mission_card = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        mission_card.pack(fill="x", padx=10, pady=(0, 10))

        self.mission_badge = tk.Label(
            mission_card,
            textvariable=self.mission_status_var,
            bg=theme.BG_DARK,
            fg=theme.WARNING,
            font=("Consolas", 11, "bold"),
            padx=8,
            pady=5,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.mission_badge.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(
            mission_card,
            textvariable=self.status_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            anchor="w",
            justify="left",
            wraplength=260,
        ).pack(fill="x", padx=10, pady=(0, 10))

        self._divider(parent)

        self._section_title(parent, "ACTIONS")

        self._button(
            parent,
            "GENERATE MISSION AGAIN",
            self.generate_mission_again,
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
        ).pack(fill="x", padx=10, pady=4)

        self._button(
            parent,
            "SHOW EDITING MISSION",
            self.show_editing_mission,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(fill="x", padx=10, pady=4)

        self._button(
            parent,
            "EDIT WAYPOINTS",
            self.open_waypoint_editor,
            bg=theme.INFO,
            fg="white",
        ).pack(fill="x", padx=10, pady=4)

        self._button(
            parent,
            "MISSION CONTROL",
            self.open_mission_control,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(fill="x", padx=10, pady=4)

    def _build_points_panel(self, parent) -> None:
        top = tk.Frame(parent, bg=theme.BG_PANEL)
        top.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(
            top,
            text="GEO POINT PREVIEW",
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 13, "bold"),
            anchor="w",
        ).pack(side="left")

        self._button(
            top,
            "REFRESH",
            self.refresh_display,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            width=10,
        ).pack(side="right")

        list_frame = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        list_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.points_text = tk.Text(
            list_frame,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            font=("Consolas", 10),
            relief="flat",
            bd=0,
            wrap="none",
        )
        self.points_text.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=8)

        yscroll = tk.Scrollbar(
            list_frame,
            orient="vertical",
            command=self.points_text.yview,
            bg=theme.BG_DARK,
            troughcolor=theme.BG_MAIN,
            activebackground=theme.ACCENT,
        )
        yscroll.pack(side="right", fill="y", pady=8, padx=(0, 8))

        self.points_text.configure(yscrollcommand=yscroll.set)

        xscroll = tk.Scrollbar(
            parent,
            orient="horizontal",
            command=self.points_text.xview,
            bg=theme.BG_DARK,
            troughcolor=theme.BG_MAIN,
            activebackground=theme.ACCENT,
        )
        xscroll.pack(fill="x", padx=10, pady=(0, 10))

        self.points_text.configure(xscrollcommand=xscroll.set)

        self._set_points_text("No path analysis data.\n")

    def _build_bottom_bar(self) -> None:
        bottom = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=48,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        bottom.pack(side="bottom", fill="x")
        bottom.pack_propagate(False)

        self._button(
            bottom,
            "REFRESH",
            self.refresh_display,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            width=12,
        ).pack(side="left", padx=12, pady=8)

        self._button(
            bottom,
            "SHOW ON MAP",
            self.show_editing_mission,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
            width=14,
        ).pack(side="left", padx=4, pady=8)

        self._button(
            bottom,
            "CLOSE",
            self.hide,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            width=12,
        ).pack(side="right", padx=12, pady=8)

    # ============================================================
    # Widget Helpers
    # ============================================================
    def _section_title(self, parent, title: str) -> None:
        tk.Label(
            parent,
            text=title,
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 12, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(10, 4))

    def _divider(self, parent) -> None:
        tk.Frame(
            parent,
            bg=theme.BORDER_DIM,
            height=1,
        ).pack(fill="x", padx=10, pady=8)

    def _kv(self, parent, key: str, var: tk.StringVar) -> None:
        row = tk.Frame(parent, bg=theme.BG_CARD)
        row.pack(fill="x", padx=10, pady=4)

        tk.Label(
            row,
            text=key,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            width=12,
            anchor="w",
        ).pack(side="left")

        tk.Label(
            row,
            textvariable=var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 9),
            anchor="e",
        ).pack(side="right", fill="x", expand=True)

    def _multi_label(self, parent, title: str, var: tk.StringVar) -> None:
        tk.Label(
            parent,
            text=title,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(6, 1))

        tk.Label(
            parent,
            textvariable=var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 9),
            anchor="w",
            justify="left",
            wraplength=260,
        ).pack(fill="x", padx=10, pady=(0, 4))

    def _button(
        self,
        parent,
        text: str,
        command,
        bg: str,
        fg: str,
        width: int | None = None,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            width=width,
            bg=bg,
            fg=fg,
            activebackground=theme.ACCENT,
            activeforeground=theme.BG_MAIN,
            disabledforeground=theme.TEXT_DIM,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
            padx=4,
            pady=5,
        )

    def _set_points_text(self, text: str) -> None:
        self.points_text.configure(state="normal")
        self.points_text.delete("1.0", "end")
        self.points_text.insert("1.0", text)
        self.points_text.configure(state="disabled")

    # ============================================================
    # Data Update
    # ============================================================
    def update_analysis(self, analysis: dict) -> None:
        """main_window.preview_draw_path()에서 호출되는 분석 결과 갱신 메서드."""
        self.analysis = analysis or {}

        raw_count = self.analysis.get("raw_count", "-")
        simplified_count = self.analysis.get("simplified_count", "-")
        waypoint_count = self.analysis.get("waypoint_count", simplified_count)
        distance_m = self.analysis.get("distance_m", None)
        bounds = self.analysis.get("bounds", None)
        geo_points = self.analysis.get("geo_points", []) or []

        self.raw_count_var.set(str(raw_count))
        self.simplified_count_var.set(str(simplified_count))
        self.waypoint_count_var.set(str(waypoint_count))

        if distance_m is None:
            self.distance_var.set("-")
        else:
            try:
                self.distance_var.set(f"{float(distance_m):.1f} m")
            except Exception:
                self.distance_var.set(str(distance_m))

        if bounds:
            self.bounds_var.set(self._format_bounds(bounds))
        else:
            self.bounds_var.set("-")

        if geo_points:
            self.start_var.set(self._format_point(geo_points[0]))
            self.end_var.set(self._format_point(geo_points[-1]))
        else:
            self.start_var.set("-")
            self.end_var.set("-")

        self._update_points_text(geo_points)

        if geo_points:
            self.header_badge_var.set("PATH: READY")
            self.mission_status_var.set("MISSION: GENERATED")
            self.mission_badge.config(bg=theme.SUCCESS, fg="white")
            self.status_var.set("Draw Path 분석이 완료되었고 Editing Mission 생성 준비가 완료되었습니다.")
        else:
            self.header_badge_var.set("PATH: EMPTY")
            self.mission_status_var.set("MISSION: NOT GENERATED")
            self.mission_badge.config(bg=theme.BG_DARK, fg=theme.WARNING)
            self.status_var.set("geo_points가 없습니다.")

        self.show()

    def refresh_display(self) -> None:
        if self.analysis:
            self.update_analysis(self.analysis)
        else:
            self.status_var.set("분석 데이터가 없습니다.")
            self.header_badge_var.set("PATH: NONE")
            self._set_points_text("No path analysis data.\n")

    def _update_points_text(self, geo_points) -> None:
        if not geo_points:
            self._set_points_text("No geo points.\n")
            return

        lines = []
        lines.append("INDEX      LATITUDE            LONGITUDE")
        lines.append("-" * 52)

        max_preview = 300

        for idx, point in enumerate(geo_points[:max_preview], start=1):
            try:
                lat = float(point[0])
                lon = float(point[1])
                lines.append(f"{idx:>5}      {lat:>14.7f}      {lon:>14.7f}")
            except Exception:
                lines.append(f"{idx:>5}      {point}")

        if len(geo_points) > max_preview:
            lines.append("")
            lines.append(f"... {len(geo_points) - max_preview} more points omitted")

        self._set_points_text("\n".join(lines))

    def _format_point(self, point) -> str:
        try:
            lat = float(point[0])
            lon = float(point[1])
            return f"LAT {lat:.7f}\nLON {lon:.7f}"
        except Exception:
            return str(point)

    def _format_bounds(self, bounds) -> str:
        if isinstance(bounds, dict):
            lines = []

            for key, value in bounds.items():
                lines.append(f"{key}: {value}")

            return "\n".join(lines)

        if isinstance(bounds, (list, tuple)):
            return "\n".join(str(item) for item in bounds)

        return str(bounds)

    # ============================================================
    # Actions
    # ============================================================
    def generate_mission_again(self) -> None:
        if not hasattr(self.parent, "preview_draw_path"):
            messagebox.showwarning("Path Analysis", "parent.preview_draw_path 메서드가 없습니다.")
            return

        self.parent.preview_draw_path()

    def show_editing_mission(self) -> None:
        if not hasattr(self.parent, "show_editing_mission"):
            messagebox.showwarning("Path Analysis", "parent.show_editing_mission 메서드가 없습니다.")
            return

        try:
            self.parent.show_editing_mission()
            self.status_var.set("Editing Mission을 지도에 다시 표시했습니다.")
        except Exception as exc:
            messagebox.showerror("Show Mission Error", str(exc))

    def open_waypoint_editor(self) -> None:
        if hasattr(self.parent, "open_waypoint_list_window"):
            self.parent.open_waypoint_list_window()

    def open_mission_control(self) -> None:
        if hasattr(self.parent, "open_mission_manager_window"):
            self.parent.open_mission_manager_window()