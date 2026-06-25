"""Image Mission Generator Window.

Cockpit UI 테마에 맞춘 Image-to-Path 팝업 창.

역할:
- 이미지 파일 선택
- 전체 이미지 외곽선 추출
- 얼굴 중심 외곽선 추출
- 원본 / Edge / Path Preview 표시
- RAW POINTS / SIM POINTS 표시
- 추후 Image Path를 Mission으로 변환하기 위한 입력 UI 제공

현재 단계:
- 이미지 → 외곽선 → simplified image points
- Mission 연결은 optional 버튼으로 제공
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox

import cv2
from PIL import Image, ImageTk

from ui import cockpit_theme as theme
from path.image_to_path import analyze_image_to_path


class ImageToPathWindow(tk.Toplevel):
    """Image Mission Generator 팝업."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("Image Mission Generator")
        self.geometry("1120x760")
        self.minsize(980, 680)
        self.resizable(True, True)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.file_path = None
        self.result = None

        self.extract_mode = tk.StringVar(value="FULL")
        self.width_m_var = tk.StringVar(value="100")
        self.altitude_var = tk.StringVar(value="20")
        self.return_mode_var = tk.StringVar(value="NONE")

        self.original_photo = None
        self.edge_photo = None
        self.preview_photo = None

        self.file_var = tk.StringVar(value="FILE       : -")
        self.size_var = tk.StringVar(value="SIZE       : -")
        self.mode_var = tk.StringVar(value="MODE       : FULL")
        self.contour_var = tk.StringVar(value="CONTOURS   : -")
        self.raw_var = tk.StringVar(value="RAW POINTS : -")
        self.sim_var = tk.StringVar(value="SIM POINTS : -")
        self.roi_var = tk.StringVar(value="ROI        : -")
        self.status_var = tk.StringVar(value="STATUS     : 이미지 선택 대기")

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
            text="IMAGE MISSION GENERATOR",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 20, "bold"),
            anchor="w",
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(
            title_box,
            text="Image → Edge → Path Points → Mission Source",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(anchor="w")

        self.header_badge_var = tk.StringVar(value="INPUT: NONE")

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
            width=300,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        left.pack(side="left", fill="y", padx=(0, 8))
        left.pack_propagate(False)

        center = tk.Frame(
            body,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        center.pack(side="left", fill="both", expand=True)

        self._build_control_panel(left)
        self._build_image_area(center)

    def _build_control_panel(self, parent) -> None:
        self._section_title(parent, "INPUT")

        self._button(
            parent,
            "SELECT IMAGE",
            self.select_image,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(fill="x", padx=10, pady=4)

        self._button(
            parent,
            "RUN EDGE ANALYSIS",
            self.run_analysis,
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
        ).pack(fill="x", padx=10, pady=4)

        self._button(
            parent,
            "CLEAR RESULT",
            self.clear_result,
            bg=theme.ERROR,
            fg="white",
        ).pack(fill="x", padx=10, pady=4)

        self._divider(parent)

        self._section_title(parent, "EXTRACT MODE")

        radio_box = tk.Frame(parent, bg=theme.BG_PANEL)
        radio_box.pack(fill="x", padx=10, pady=(0, 8))

        self._radio(radio_box, "FULL OUTLINE", "FULL")
        self._radio(radio_box, "FACE CENTER", "FACE")

        self._divider(parent)

        self._section_title(parent, "MISSION CONVERSION")

        form = tk.Frame(parent, bg=theme.BG_PANEL)
        form.pack(fill="x", padx=10, pady=(0, 8))

        self._entry_row(form, "WIDTH(m)", self.width_m_var)
        self._entry_row(form, "ALT(m)", self.altitude_var)

        tk.Label(
            form,
            text="RETURN",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(6, 2))

        return_menu = tk.OptionMenu(
            form,
            self.return_mode_var,
            "NONE",
            "HOME",
            "START",
            "LAND_END",
        )
        return_menu.config(
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            relief="solid",
            bd=1,
            font=theme.FONT_BUTTON_SMALL,
        )
        return_menu["menu"].config(
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
        )
        return_menu.pack(fill="x", pady=(0, 8))

        self._button(
            parent,
            "CREATE IMAGE MISSION",
            self.create_image_mission,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(fill="x", padx=10, pady=4)

        self._button(
            parent,
            "OPEN MISSION CONTROL",
            self.open_mission_control,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(fill="x", padx=10, pady=4)

        self._divider(parent)

        self._section_title(parent, "PATH INFO")

        info_box = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        info_box.pack(fill="x", padx=10, pady=(0, 8))

        for var in [
            self.file_var,
            self.size_var,
            self.mode_var,
            self.contour_var,
            self.raw_var,
            self.sim_var,
            self.roi_var,
            self.status_var,
        ]:
            tk.Label(
                info_box,
                textvariable=var,
                bg=theme.BG_CARD,
                fg=theme.TEXT_MAIN if var is not self.status_var else theme.WARNING,
                font=("Consolas", 9, "bold"),
                anchor="w",
                justify="left",
                wraplength=250,
            ).pack(fill="x", padx=8, pady=2)

    def _build_image_area(self, parent) -> None:
        top = tk.Frame(parent, bg=theme.BG_PANEL)
        top.pack(fill="x", padx=10, pady=(10, 6))

        tk.Label(
            top,
            text="IMAGE PROCESSING VIEW",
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

        image_area = tk.Frame(parent, bg=theme.BG_PANEL)
        image_area.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        self.original_panel = self._build_image_panel(image_area, "ORIGINAL")
        self.edge_panel = self._build_image_panel(image_area, "EDGE")
        self.preview_panel = self._build_image_panel(image_area, "PATH PREVIEW")

        self.original_panel.pack(side="left", fill="both", expand=True, padx=(0, 4))
        self.edge_panel.pack(side="left", fill="both", expand=True, padx=4)
        self.preview_panel.pack(side="left", fill="both", expand=True, padx=(4, 0))

        notice = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        notice.pack(fill="x", padx=10, pady=(0, 10))

        tk.Label(
            notice,
            text=(
                "FULL 모드는 로고/도형/아이콘 외곽선 추출에 적합합니다. "
                "FACE CENTER 모드는 얼굴 영역을 우선 탐색한 뒤 ROI에서 외곽선을 추출합니다. "
                "CREATE IMAGE MISSION은 현재 지도 중심을 기준으로 이미지 점을 Mission 후보 경로로 변환합니다."
            ),
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            wraplength=760,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=10, pady=8)

    def _build_image_panel(self, parent, title: str) -> tk.Frame:
        frame = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )

        tk.Label(
            frame,
            text=title,
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=("Consolas", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=8, pady=(8, 4))

        label = tk.Label(
            frame,
            bg=theme.BG_DARK,
            fg=theme.TEXT_DIM,
            text="NO IMAGE",
            font=("Consolas", 12, "bold"),
            relief="flat",
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        label.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        if title == "ORIGINAL":
            self.original_label = label
        elif title == "EDGE":
            self.edge_label = label
        else:
            self.preview_label = label

        return frame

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
            "SELECT IMAGE",
            self.select_image,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            width=14,
        ).pack(side="left", padx=12, pady=8)

        self._button(
            bottom,
            "RUN ANALYSIS",
            self.run_analysis,
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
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

    def _radio(self, parent, text: str, value: str) -> None:
        tk.Radiobutton(
            parent,
            text=text,
            value=value,
            variable=self.extract_mode,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            selectcolor=theme.BG_DARK,
            activebackground=theme.BG_PANEL,
            activeforeground=theme.ACCENT,
            font=theme.FONT_SMALL,
        ).pack(anchor="w", pady=2)

    def _entry_row(self, parent, key: str, var: tk.StringVar) -> None:
        tk.Label(
            parent,
            text=key,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            anchor="w",
        ).pack(fill="x", pady=(6, 2))

        tk.Entry(
            parent,
            textvariable=var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            font=("Consolas", 9),
            justify="center",
        ).pack(fill="x", pady=(0, 2))

    # ============================================================
    # Core Functions
    # ============================================================
    def select_image(self) -> None:
        file_path = filedialog.askopenfilename(
            title="이미지 선택",
            filetypes=[
                ("Image Files", "*.png *.jpg *.jpeg *.bmp *.webp"),
                ("PNG", "*.png"),
                ("JPEG", "*.jpg *.jpeg"),
                ("All Files", "*.*"),
            ],
        )

        if not file_path:
            return

        self.file_path = file_path
        self.result = None

        filename = file_path.split("/")[-1]

        self.header_badge_var.set("INPUT: IMAGE")
        self.file_var.set(f"FILE       : {filename}")
        self.size_var.set("SIZE       : -")
        self.mode_var.set(f"MODE       : {self.extract_mode.get()}")
        self.contour_var.set("CONTOURS   : -")
        self.raw_var.set("RAW POINTS : -")
        self.sim_var.set("SIM POINTS : -")
        self.roi_var.set("ROI        : -")
        self.status_var.set("STATUS     : 이미지 선택 완료")

        try:
            image = Image.open(file_path).convert("RGB")
            self.original_photo = self._pil_to_photo(image)
            self.original_label.config(image=self.original_photo, text="")

            self.edge_label.config(image="", text="NO IMAGE")
            self.preview_label.config(image="", text="NO IMAGE")

        except Exception as exc:
            messagebox.showerror("Image Load Error", str(exc))

    def run_analysis(self) -> None:
        if not self.file_path:
            messagebox.showinfo("Image Mission Generator", "먼저 이미지를 선택하세요.")
            return

        try:
            selected_mode = self.extract_mode.get()

            self.status_var.set(f"STATUS     : {selected_mode} 모드 외곽선 추출 중...")
            self.mode_var.set(f"MODE       : {selected_mode}")
            self.update_idletasks()

            result = analyze_image_to_path(
                self.file_path,
                max_size=700,
                epsilon_ratio=0.006,
                mode=selected_mode,
            )

            self.result = result

            self.size_var.set(f"SIZE       : {result.original_size[0]} x {result.original_size[1]}")
            self.mode_var.set(f"MODE       : {result.process_mode}")
            self.contour_var.set(f"CONTOURS   : {result.contour_count}")
            self.raw_var.set(f"RAW POINTS : {len(result.raw_points)}")
            self.sim_var.set(f"SIM POINTS : {len(result.simplified_points)}")

            if result.roi_box:
                x, y, w, h = result.roi_box
                self.roi_var.set(f"ROI        : x={x}, y={y}, w={w}, h={h}")
            else:
                self.roi_var.set("ROI        : -")

            self.status_var.set("STATUS     : 외곽선 추출 완료")
            self.header_badge_var.set("INPUT: PATH READY")

            edge_rgb = cv2.cvtColor(result.edge_image, cv2.COLOR_GRAY2RGB)
            edge_pil = Image.fromarray(edge_rgb)
            self.edge_photo = self._pil_to_photo(edge_pil)
            self.edge_label.config(image=self.edge_photo, text="")

            preview_rgb = cv2.cvtColor(result.preview_image, cv2.COLOR_BGR2RGB)
            preview_pil = Image.fromarray(preview_rgb)
            self.preview_photo = self._pil_to_photo(preview_pil)
            self.preview_label.config(image=self.preview_photo, text="")

            if hasattr(self.parent, "status_var"):
                self.parent.status_var.set(
                    f"Image-to-Path 완료({result.process_mode}): "
                    f"{len(result.raw_points)}점 → {len(result.simplified_points)}점"
                )

            print("[IMAGE TO PATH]")
            print("file:", self.file_path)
            print("mode:", result.process_mode)
            print("size:", result.original_size)
            print("roi:", result.roi_box)
            print("contours:", result.contour_count)
            print("raw points:", len(result.raw_points))
            print("simplified points:", len(result.simplified_points))
            print("first points:", result.simplified_points[:10])

        except Exception as exc:
            self.status_var.set(f"STATUS     : 실패 - {exc}")
            self.header_badge_var.set("INPUT: ERROR")
            messagebox.showerror("Image-to-Path Error", str(exc))

    def clear_result(self) -> None:
        self.result = None
        self.file_path = None

        self.original_photo = None
        self.edge_photo = None
        self.preview_photo = None

        self.extract_mode.set("FULL")

        self.original_label.config(image="", text="NO IMAGE")
        self.edge_label.config(image="", text="NO IMAGE")
        self.preview_label.config(image="", text="NO IMAGE")

        self.header_badge_var.set("INPUT: NONE")
        self.file_var.set("FILE       : -")
        self.size_var.set("SIZE       : -")
        self.mode_var.set("MODE       : FULL")
        self.contour_var.set("CONTOURS   : -")
        self.raw_var.set("RAW POINTS : -")
        self.sim_var.set("SIM POINTS : -")
        self.roi_var.set("ROI        : -")
        self.status_var.set("STATUS     : 이미지 선택 대기")

    def refresh_display(self) -> None:
        if self.file_path:
            self.status_var.set("STATUS     : display refreshed")
        else:
            self.status_var.set("STATUS     : no image selected")
    def create_image_mission(self) -> None:
        """Image-to-Path 결과를 Editing Mission으로 넘긴다.

        이미지 외곽선을 지도 중심 기준 geo_points로 변환한 뒤,
        기존 Draw Path를 지우고 Image Mission을 지도에 표시한다.
        """
        if not self.result:
            messagebox.showinfo("Image Mission", "먼저 RUN EDGE ANALYSIS를 실행하세요.")
            return

        if not hasattr(self.parent, "create_editing_mission_from_geo_points"):
            messagebox.showwarning(
                "Image Mission",
                "parent.create_editing_mission_from_geo_points 메서드가 없습니다.",
            )
            return

        try:
            width_m = float(self.width_m_var.get())
            altitude = float(self.altitude_var.get())
            return_mode = self.return_mode_var.get()

            if width_m <= 0:
                raise ValueError("WIDTH(m)는 0보다 커야 합니다.")

            if altitude <= 0:
                raise ValueError("ALT(m)는 0보다 커야 합니다.")

            geo_points = self._convert_image_points_to_geo_points(width_m)

            if len(geo_points) < 2:
                raise ValueError("Mission으로 만들 수 있는 geo point가 부족합니다.")

            # 이미지 경로를 지도에 올릴 때 기존 Draw Path는 지운다.
            if hasattr(self.parent, "clear_draw_canvas_only"):
                self.parent.clear_draw_canvas_only()

            meta = {
                "source": "IMAGE",
                "image_file": self.file_path,
                "raw_count": len(self.result.raw_points),
                "simplified_count": len(self.result.simplified_points),
                "geo_count": len(geo_points),
                "process_mode": self.result.process_mode,
                "image_width_m": width_m,
            }

            self.parent.create_editing_mission_from_geo_points(
                geo_points=geo_points,
                source="IMAGE",
                altitude=altitude,
                return_mode=return_mode,
                image_points=self.result.simplified_points,
                meta=meta,
            )

            if hasattr(self.parent, "focus_map_to_geo_points"):
                self.parent.focus_map_to_geo_points(geo_points)

            self.status_var.set(
                f"STATUS     : Image Mission 생성 완료 / WP {len(geo_points)}"
            )

            messagebox.showinfo(
                "Image Mission",
                f"Image Mission 생성 완료\n"
                f"Geo Points: {len(geo_points)}\n"
                f"Altitude: {altitude}m\n"
                f"Return: {return_mode}",
            )

        except Exception as exc:
            messagebox.showerror("Create Image Mission Error", str(exc))

    def _convert_image_points_to_geo_points(self, width_m: float):
        """이미지 simplified point를 현재 지도 중심 기준 geo point로 변환한다."""
        points = list(getattr(self.result, "simplified_points", []) or [])

        if not points:
            return []

        center_lat, center_lon = self.parent.map_widget.get_position()

        from path.image_geo_converter import convert_image_points_to_geo_points

        return convert_image_points_to_geo_points(
            image_points=points,
            center_lat=center_lat,
            center_lon=center_lon,
            width_m=width_m,
            max_points=70,
            min_pixel_distance=4.0,
            close_outline=True,
        )

    def open_mission_control(self) -> None:
        if hasattr(self.parent, "open_mission_manager_window"):
            self.parent.open_mission_manager_window()

    def _pil_to_photo(self, image: Image.Image):
        max_w = 260
        max_h = 460

        image = image.copy()
        image.thumbnail((max_w, max_h))

        return ImageTk.PhotoImage(image)