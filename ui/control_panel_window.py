"""Manual Control Panel.

Cockpit UI 테마에 맞춘 수동 제어 패널.

역할:
- Flight Mode 변경
- ARM / DISARM / TAKEOFF / LAND / RTL
- Mission 보조 도구
- 3축 3D Path Designer 실행
- 3D Model Outline Extractor 실행
- 지도 다운로드 창 실행
- System 보조 도구
- Map Display 설정
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from ui import cockpit_theme as theme


class ControlPanelWindow(tk.Toplevel):
    """Manual Control / 보조 제어 패널 팝업."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("Manual Control")
        self.geometry("390x820")
        self.minsize(370, 680)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.canvas = None
        self.scroll_frame = None
        self.scroll_window = None

        self._build_panel()
        self.withdraw()

    # ============================================================
    # Window Control
    # ============================================================
    def hide(self) -> None:
        self.withdraw()

    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.refresh()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    # ============================================================
    # UI Build
    # ============================================================
    def _build_panel(self) -> None:
        self._build_header()
        self._build_scroll_area()

        self._build_link_status_section()
        self._build_flight_mode_section()
        self._build_manual_command_section()
        self._build_mission_tools_section()
        self._build_system_tools_section()
        self._build_map_display_section()

        self._build_bottom_buttons()

    def _build_header(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=58,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="MANUAL CONTROL",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 18, "bold"),
            anchor="w",
        ).pack(side="left", padx=12)

        self.header_badge_var = tk.StringVar(value="LINK: OFF")

        tk.Label(
            header,
            textvariable=self.header_badge_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            padx=8,
            pady=4,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        ).pack(side="right", padx=10)

    def _build_scroll_area(self) -> None:
        outer = tk.Frame(self, bg=theme.BG_MAIN)
        outer.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(
            outer,
            bg=theme.BG_MAIN,
            bd=0,
            highlightthickness=0,
        )
        self.canvas.pack(side="left", fill="both", expand=True)

        scrollbar = tk.Scrollbar(
            outer,
            orient="vertical",
            command=self.canvas.yview,
            bg=theme.BG_DARK,
            troughcolor=theme.BG_MAIN,
            activebackground=theme.ACCENT,
        )
        scrollbar.pack(side="right", fill="y")

        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.scroll_frame = tk.Frame(self.canvas, bg=theme.BG_MAIN)
        self.scroll_window = self.canvas.create_window(
            (0, 0),
            window=self.scroll_frame,
            anchor="nw",
        )

        self.scroll_frame.bind("<Configure>", self._on_scroll_frame_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _on_scroll_frame_configure(self, _event=None) -> None:
        if self.canvas:
            self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event) -> None:
        if self.canvas and self.scroll_window:
            self.canvas.itemconfig(self.scroll_window, width=event.width)

    def _on_mousewheel(self, event) -> None:
        if self.winfo_viewable() and self.canvas:
            self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    # ============================================================
    # Common Widgets
    # ============================================================
    def _section(self, title: str) -> tk.Frame:
        section = tk.Frame(
            self.scroll_frame,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            bd=0,
        )
        section.pack(fill="x", padx=10, pady=8)

        tk.Label(
            section,
            text=title,
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 12, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 4))

        tk.Frame(
            section,
            bg=theme.BORDER_DIM,
            height=1,
        ).pack(fill="x", padx=10, pady=(0, 8))

        return section

    def _button(
        self,
        parent,
        text: str,
        command,
        bg: str = None,
        fg: str = None,
    ) -> tk.Button:
        if bg is None:
            bg = theme.BG_DARK

        if fg is None:
            fg = theme.ACCENT

        btn = tk.Button(
            parent,
            text=text,
            command=command,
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
        btn.pack(fill="x", padx=10, pady=4)
        return btn

    def _dual_button_row(
        self,
        parent,
        left_text: str,
        left_command,
        right_text: str,
        right_command,
        left_bg: str = None,
        right_bg: str = None,
        left_fg: str = None,
        right_fg: str = None,
    ) -> None:
        if left_bg is None:
            left_bg = theme.BG_DARK

        if right_bg is None:
            right_bg = theme.BG_DARK

        if left_fg is None:
            left_fg = theme.ACCENT

        if right_fg is None:
            right_fg = theme.ACCENT

        row = tk.Frame(parent, bg=theme.BG_PANEL)
        row.pack(fill="x", padx=10, pady=4)

        tk.Button(
            row,
            text=left_text,
            command=left_command,
            bg=left_bg,
            fg=left_fg,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))

        tk.Button(
            row,
            text=right_text,
            command=right_command,
            bg=right_bg,
            fg=right_fg,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

    def _safe_call(self, method_name: str, *args, **kwargs):
        method = getattr(self.parent, method_name, None)

        if not method:
            messagebox.showwarning(
                "Missing Function",
                f"parent에 {method_name} 메서드가 없습니다.",
            )
            return None

        return method(*args, **kwargs)

    # ============================================================
    # Sections
    # ============================================================
    def _build_link_status_section(self) -> None:
        section = self._section("LINK / AIRCRAFT STATUS")

        self.link_status_var = tk.StringVar(value="LINK       : DISCONNECTED")
        self.mode_status_var = tk.StringVar(value="MODE       : DISCONN")
        self.arm_status_var = tk.StringVar(value="ARM STATUS : WAITING")
        self.gps_status_var = tk.StringVar(value="GPS        : 0 sats")
        self.battery_status_var = tk.StringVar(value="BATTERY    : 0%")

        for var in [
            self.link_status_var,
            self.mode_status_var,
            self.arm_status_var,
            self.gps_status_var,
            self.battery_status_var,
        ]:
            tk.Label(
                section,
                textvariable=var,
                bg=theme.BG_PANEL,
                fg=theme.TEXT_MAIN,
                font=theme.FONT_LABEL,
                anchor="w",
            ).pack(fill="x", padx=10, pady=2)

        self.arm_status_label = tk.Label(
            section,
            text="상태: 연결 대기중",
            bg=theme.ACCENT_DARK,
            fg=theme.TEXT_MAIN,
            font=("맑은 고딕", 10, "bold"),
            padx=8,
            pady=5,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.arm_status_label.pack(fill="x", padx=10, pady=(8, 10))

        # main_window 기존 접근 유지
        self.parent.arm_status_label = self.arm_status_label

    def _build_flight_mode_section(self) -> None:
        section = self._section("FLIGHT MODE")

        mode_grid = tk.Frame(section, bg=theme.BG_PANEL)
        mode_grid.pack(fill="x", padx=10, pady=(0, 8))

        modes = [
            ("STABILIZE", theme.BG_DARK, theme.ACCENT),
            ("ALT_HOLD", theme.BG_DARK, theme.ACCENT),
            ("LOITER", theme.BG_DARK, theme.ACCENT),
            ("GUIDED", theme.PURPLE, "white"),
            ("AUTO", theme.ACCENT_DIM, theme.TEXT_MAIN),
            ("RTL", theme.WARNING, theme.BG_MAIN),
            ("LAND", theme.ERROR, "white"),
        ]

        for i, (mode, bg, fg) in enumerate(modes):
            row = i // 2
            col = i % 2

            btn = tk.Button(
                mode_grid,
                text=mode,
                command=lambda m=mode: self._safe_call("set_drone_mode", m),
                bg=bg,
                fg=fg,
                activebackground=theme.ACCENT,
                activeforeground=theme.BG_MAIN,
                font=theme.FONT_BUTTON_SMALL,
                relief="solid",
                bd=1,
                highlightbackground=theme.BORDER_NEON,
                highlightthickness=1,
                cursor="hand2",
            )
            btn.grid(row=row, column=col, sticky="ew", padx=3, pady=3)

        mode_grid.columnconfigure(0, weight=1)
        mode_grid.columnconfigure(1, weight=1)

    def _build_manual_command_section(self) -> None:
        section = self._section("MANUAL COMMAND")

        self._dual_button_row(
            section,
            "ARM",
            lambda: self._safe_call("cmd_arm"),
            "DISARM",
            lambda: self._safe_call("cmd_disarm"),
            left_bg=theme.ORANGE,
            right_bg=theme.BG_DARK,
            left_fg="white",
            right_fg=theme.ACCENT,
        )

        self._dual_button_row(
            section,
            "TAKEOFF",
            lambda: self._safe_call("cmd_takeoff_popup"),
            "LAND",
            lambda: self._safe_call("set_drone_mode", "LAND"),
            left_bg=theme.INFO,
            right_bg=theme.ERROR,
            left_fg="white",
            right_fg="white",
        )

        self._dual_button_row(
            section,
            "GUIDED",
            lambda: self._safe_call("set_drone_mode", "GUIDED"),
            "RTL",
            lambda: self._safe_call("set_drone_mode", "RTL"),
            left_bg=theme.PURPLE,
            right_bg=theme.WARNING,
            left_fg="white",
            right_fg=theme.BG_MAIN,
        )

    def _build_mission_tools_section(self) -> None:
        section = self._section("MISSION QUICK TOOLS")

        self.draw_btn = self._button(
            section,
            text="Draw Mission Path",
            bg=theme.PURPLE,
            fg="white",
            command=lambda: self._safe_call("toggle_draw_mode"),
        )
        self.parent.draw_btn = self.draw_btn

        self._button(
            section,
            text="Generate Mission",
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
            command=lambda: self._safe_call("preview_draw_path"),
        )

        self._dual_button_row(
            section,
            "Undo Path",
            lambda: self._safe_call("undo_draw_path"),
            "Clear Path",
            lambda: self._safe_call("clear_draw_path"),
            left_bg=theme.BG_DARK,
            right_bg=theme.ERROR,
            left_fg=theme.ACCENT,
            right_fg="white",
        )

        self._dual_button_row(
            section,
            "Path Analysis",
            lambda: self._safe_call("open_path_analysis_window"),
            "Edit Waypoints",
            lambda: self._safe_call("open_waypoint_list_window"),
            left_bg=theme.ACCENT_DIM,
            right_bg=theme.INFO,
            left_fg=theme.TEXT_MAIN,
            right_fg="white",
        )

        self._button(
            section,
            text="Mission Control",
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
            command=lambda: self._safe_call("open_mission_manager_window"),
        )

    def _build_system_tools_section(self) -> None:
        section = self._section("SYSTEM TOOLS")

        self._button(
            section,
            text="Battery Reset",
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
            command=lambda: self._safe_call("cmd_battery_reset"),
        )

        self._button(
            section,
            text="Controller Setup",
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
            command=lambda: self._safe_call("open_controller_settings"),
        )

        self._button(
            section,
            text="Image Mission Generator",
            bg=theme.PURPLE,
            fg="white",
            command=lambda: self._safe_call("open_image_to_path_window"),
        )

        self._button(
            section,
            text="3D Path Designer",
            bg=theme.INFO,
            fg="white",
            command=lambda: self._safe_call("open_three_axis_path_window"),
        )

        self._button(
            section,
            text="3D Model Outline",
            bg=theme.ORANGE,
            fg="white",
            command=lambda: self._safe_call("open_model3d_outline_window"),
        )

        self._button(
            section,
            text="Map Download",
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
            command=lambda: self._safe_call("open_map_download_window"),
        )

        self._button(
            section,
            text="Aircraft Skin",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            command=lambda: self._safe_call("toggle_drone_icon_mode"),
        )

    def _build_map_display_section(self) -> None:
        section = self._section("MAP DISPLAY")

        radio_frame = tk.Frame(section, bg=theme.BG_PANEL)
        radio_frame.pack(fill="x", padx=10, pady=(0, 10))

        self._radio(radio_frame, "지도 이동 없음", 0)
        self._radio(radio_frame, "홈 마커 중앙", 1)
        self._radio(radio_frame, "드론 중앙 추적", 2)

    def _radio(self, parent, text: str, value: int) -> None:
        tk.Radiobutton(
            parent,
            text=text,
            variable=self.parent.map_center_mode,
            value=value,
            command=self.parent.on_center_mode_change,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            selectcolor=theme.BG_DARK,
            activebackground=theme.BG_PANEL,
            activeforeground=theme.ACCENT,
            font=theme.FONT_SMALL,
        ).pack(anchor="w", padx=4, pady=2)

    def _build_bottom_buttons(self) -> None:
        bottom = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=44,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        bottom.pack(side="bottom", fill="x")
        bottom.pack_propagate(False)

        tk.Button(
            bottom,
            text="REFRESH",
            command=self.refresh,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
        ).pack(side="left", padx=10, pady=8)

        tk.Button(
            bottom,
            text="CLOSE",
            command=self.hide,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
        ).pack(side="right", padx=10, pady=8)

    # ============================================================
    # Refresh
    # ============================================================
    def refresh(self) -> None:
        drone_connected = getattr(self.parent, "drone", None) is not None

        mode = getattr(self.parent, "d_mode", "DISCONN")
        armed = getattr(self.parent, "d_is_armed", False)
        sats = getattr(self.parent, "d_sats", 0)
        bat_p = getattr(self.parent, "d_bat_p", 0)
        bat_v = getattr(self.parent, "d_bat_v", 0.0)

        if drone_connected:
            self.header_badge_var.set("LINK: ON")
            self.link_status_var.set("LINK       : CONNECTED")
        else:
            self.header_badge_var.set("LINK: OFF")
            self.link_status_var.set("LINK       : DISCONNECTED")

        self.mode_status_var.set(f"MODE       : {mode}")
        self.gps_status_var.set(f"GPS        : {sats} sats")
        self.battery_status_var.set(f"BATTERY    : {bat_p}% / {bat_v:.1f}V")

        if not drone_connected:
            self.arm_status_var.set("ARM STATUS : WAITING")
            self.arm_status_label.config(
                text="상태: 연결 대기중",
                fg=theme.TEXT_MAIN,
                bg=theme.ACCENT_DARK,
            )
        elif armed:
            self.arm_status_var.set("ARM STATUS : ARMED")
            self.arm_status_label.config(
                text="상태: ARMED",
                fg="white",
                bg=theme.SUCCESS,
            )
        else:
            self.arm_status_var.set("ARM STATUS : DISARMED")
            self.arm_status_label.config(
                text="상태: DISARMED",
                fg=theme.ACCENT,
                bg=theme.BG_DARK,
            )