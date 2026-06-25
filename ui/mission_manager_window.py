"""Mission Manager Window.

Cockpit UI 테마에 맞춘 Mission Control 팝업.

역할:
- Editing Mission 관리
- Mission Validation
- Save / Load
- Queue Mission
- Dry Run Upload
- Upload to SITL / Flight Controller
- Uploaded Mission Start
- Active Mission Start / Stop
- Guided Target 상태 확인

주의:
- 실제 Mission 데이터 처리는 services/mission_controller.py가 담당한다.
- 이 창은 Mission Control UI 역할만 수행한다.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox

from ui import cockpit_theme as theme


class MissionManagerWindow(tk.Toplevel):
    """Mission Control 팝업 창."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("Mission Control")
        self.geometry("760x820")
        self.minsize(720, 680)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.canvas = None
        self.scroll_frame = None
        self.scroll_window = None

        # ------------------------------------------------------------
        # State Vars
        # ------------------------------------------------------------
        self.header_state_var = tk.StringVar(value="STATE: IDLE")
        self.header_link_var = tk.StringVar(value="LINK: OFF")

        self.editing_name_var = tk.StringVar(value="-")
        self.editing_source_var = tk.StringVar(value="-")
        self.editing_wp_var = tk.StringVar(value="0")
        self.editing_distance_var = tk.StringVar(value="-")
        self.editing_alt_var = tk.StringVar(value="-")
        self.editing_return_var = tk.StringVar(value="-")

        self.queued_name_var = tk.StringVar(value="-")
        self.queued_wp_var = tk.StringVar(value="0")
        self.queued_status_var = tk.StringVar(value="EMPTY")

        self.active_name_var = tk.StringVar(value="-")
        self.active_status_var = tk.StringVar(value="INACTIVE")
        self.active_wp_var = tk.StringVar(value="0")

        self.validation_var = tk.StringVar(value="NOT CHECKED")
        self.validation_detail_var = tk.StringVar(value="-")

        self.upload_var = tk.StringVar(value="NOT UPLOADED")
        self.upload_detail_var = tk.StringVar(value="-")

        self.guided_var = tk.StringVar(value="TARGET: NONE")

        self.altitude_var = tk.StringVar(value="20")
        self.return_mode_var = tk.StringVar(value="NONE")

        self._build_ui()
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
    def _build_ui(self) -> None:
        self._build_header()
        self._build_scroll_area()

        self._build_overview_section()
        self._build_editing_section()
        self._build_mission_options_section()
        self._build_validation_section()
        self._build_queue_section()
        self._build_upload_section()
        self._build_active_section()
        self._build_guided_section()
        self._build_danger_section()

        self._build_bottom_bar()

    def _build_header(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=62,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        title_box = tk.Frame(header, bg=theme.BG_DARK)
        title_box.pack(side="left", fill="y", padx=14)

        tk.Label(
            title_box,
            text="MISSION CONTROL",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 20, "bold"),
            anchor="w",
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(
            title_box,
            text="Waypoint Mission / Validation / Upload Console",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(anchor="w")

        badge_box = tk.Frame(header, bg=theme.BG_DARK)
        badge_box.pack(side="right", padx=12)

        self.state_badge = tk.Label(
            badge_box,
            textvariable=self.header_state_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=4,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.state_badge.pack(side="top", fill="x", pady=(8, 3))

        self.link_badge = tk.Label(
            badge_box,
            textvariable=self.header_link_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=4,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        self.link_badge.pack(side="top", fill="x", pady=(0, 8))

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
    # Common UI
    # ============================================================
    def _section(self, title: str, subtitle: str | None = None) -> tk.Frame:
        section = tk.Frame(
            self.scroll_frame,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            bd=0,
        )
        section.pack(fill="x", padx=12, pady=8)

        tk.Label(
            section,
            text=title,
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 13, "bold"),
            anchor="w",
        ).pack(fill="x", padx=12, pady=(10, 2))

        if subtitle:
            tk.Label(
                section,
                text=subtitle,
                bg=theme.BG_PANEL,
                fg=theme.TEXT_MUTED,
                font=("Consolas", 9),
                anchor="w",
            ).pack(fill="x", padx=12, pady=(0, 6))

        tk.Frame(
            section,
            bg=theme.BORDER_DIM,
            height=1,
        ).pack(fill="x", padx=12, pady=(0, 8))

        return section

    def _card(self, parent, title: str) -> tk.Frame:
        card = tk.Frame(
            parent,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
            bd=0,
        )
        card.pack(side="left", fill="both", expand=True, padx=5, pady=6)

        tk.Label(
            card,
            text=title,
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=("Consolas", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 4))

        tk.Frame(
            card,
            bg=theme.BORDER_DIM,
            height=1,
        ).pack(fill="x", padx=10, pady=(0, 6))

        return card

    def _kv(self, parent, key: str, var: tk.StringVar) -> None:
        row = tk.Frame(parent, bg=theme.BG_CARD)
        row.pack(fill="x", padx=10, pady=2)

        tk.Label(
            row,
            text=key,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9, "bold"),
            width=11,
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

    def _button(
        self,
        parent,
        text: str,
        command,
        bg: str = None,
        fg: str = None,
        width: int | None = None,
    ) -> tk.Button:
        if bg is None:
            bg = theme.BG_DARK

        if fg is None:
            fg = theme.ACCENT

        btn = tk.Button(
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
            padx=6,
            pady=5,
        )
        return btn

    def _button_row(self, parent, buttons: list[tuple[str, object, str, str]]) -> None:
        row = tk.Frame(parent, bg=theme.BG_PANEL)
        row.pack(fill="x", padx=10, pady=4)

        for idx, (text, command, bg, fg) in enumerate(buttons):
            self._button(
                row,
                text=text,
                command=command,
                bg=bg,
                fg=fg,
            ).pack(
                side="left",
                fill="x",
                expand=True,
                padx=(0 if idx == 0 else 4, 0 if idx == len(buttons) - 1 else 4),
            )

    def _safe_call(self, method_name: str, *args, **kwargs):
        method = getattr(self.parent, method_name, None)

        if not method:
            messagebox.showwarning(
                "Mission Control",
                f"parent에 {method_name} 메서드가 없습니다.",
            )
            return None

        return method(*args, **kwargs)

    # ============================================================
    # Sections
    # ============================================================
    def _build_overview_section(self) -> None:
        section = self._section(
            "MISSION OVERVIEW",
            "현재 Mission 상태를 Editing / Queued / Active 기준으로 확인합니다.",
        )

        row = tk.Frame(section, bg=theme.BG_PANEL)
        row.pack(fill="x", padx=8, pady=(0, 10))

        editing_card = self._card(row, "EDITING")
        self._kv(editing_card, "NAME", self.editing_name_var)
        self._kv(editing_card, "SOURCE", self.editing_source_var)
        self._kv(editing_card, "WP", self.editing_wp_var)

        queued_card = self._card(row, "QUEUED")
        self._kv(queued_card, "STATUS", self.queued_status_var)
        self._kv(queued_card, "NAME", self.queued_name_var)
        self._kv(queued_card, "WP", self.queued_wp_var)

        active_card = self._card(row, "ACTIVE")
        self._kv(active_card, "STATUS", self.active_status_var)
        self._kv(active_card, "NAME", self.active_name_var)
        self._kv(active_card, "WP", self.active_wp_var)

    def _build_editing_section(self) -> None:
        section = self._section(
            "EDITING MISSION",
            "현재 편집 중인 Mission을 저장, 불러오기, waypoint 편집합니다.",
        )

        info_card = tk.Frame(
            section,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        info_card.pack(fill="x", padx=10, pady=(0, 8))

        self._kv(info_card, "DISTANCE", self.editing_distance_var)
        self._kv(info_card, "ALTITUDE", self.editing_alt_var)
        self._kv(info_card, "RETURN", self.editing_return_var)

        self._button_row(
            section,
            [
                ("EDIT WAYPOINTS", self._open_waypoints, theme.INFO, "white"),
                ("SAVE", self._save_editing, theme.ACCENT_DIM, theme.TEXT_MAIN),
                ("LOAD", self._load_editing, theme.BG_DARK, theme.ACCENT),
            ],
        )

    def _build_mission_options_section(self) -> None:
        section = self._section(
            "MISSION OPTIONS",
            "기본 고도와 복귀 방식을 수정합니다.",
        )

        option_frame = tk.Frame(section, bg=theme.BG_PANEL)
        option_frame.pack(fill="x", padx=10, pady=(0, 8))

        tk.Label(
            option_frame,
            text="Default Altitude (m)",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=4, pady=4)

        self.altitude_entry = tk.Entry(
            option_frame,
            textvariable=self.altitude_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            justify="center",
        )
        self.altitude_entry.grid(row=0, column=1, sticky="ew", padx=4, pady=4)

        tk.Label(
            option_frame,
            text="Return Mode",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=4, pady=4)

        return_menu = tk.OptionMenu(
            option_frame,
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
        return_menu.grid(row=1, column=1, sticky="ew", padx=4, pady=4)

        option_frame.columnconfigure(1, weight=1)

        self._button_row(
            section,
            [
                ("APPLY OPTIONS", self._apply_options, theme.ACCENT_DIM, theme.TEXT_MAIN),
                ("SHOW EDITING", self._show_editing, theme.BG_DARK, theme.ACCENT),
            ],
        )

    def _build_validation_section(self) -> None:
        section = self._section(
            "VALIDATION",
            "Mission Upload 전에 waypoint와 옵션을 검증합니다.",
        )

        self.validation_badge = tk.Label(
            section,
            textvariable=self.validation_var,
            bg=theme.BG_DARK,
            fg=theme.WARNING,
            font=("Consolas", 12, "bold"),
            padx=8,
            pady=5,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.validation_badge.pack(fill="x", padx=10, pady=(0, 6))

        tk.Label(
            section,
            textvariable=self.validation_detail_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            wraplength=700,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 8))

        self._button_row(
            section,
            [
                ("VALIDATE EDITING", self._validate_editing, theme.WARNING, theme.BG_MAIN),
                ("QUEUE MISSION", self._queue_mission, theme.INFO, "white"),
            ],
        )

    def _build_queue_section(self) -> None:
        section = self._section(
            "INTERNAL QUEUE",
            "검증된 Mission을 내부 실행 대기 상태로 관리합니다.",
        )

        self._button_row(
            section,
            [
                ("QUEUE FROM EDITING", self._queue_mission, theme.INFO, "white"),
                ("START SIMULATION", self._start_simulation, theme.SUCCESS, "white"),
                ("CLEAR QUEUE", self._clear_queue, theme.ERROR, "white"),
            ],
        )

    def _build_upload_section(self) -> None:
        section = self._section(
            "MAVLINK UPLOAD",
            "Dry Run으로 Mission Item을 확인한 뒤 SITL/FC에 업로드합니다.",
        )

        self.upload_badge = tk.Label(
            section,
            textvariable=self.upload_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 12, "bold"),
            padx=8,
            pady=5,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.upload_badge.pack(fill="x", padx=10, pady=(0, 6))

        tk.Label(
            section,
            textvariable=self.upload_detail_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            wraplength=700,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 8))

        self._button_row(
            section,
            [
                ("PREVIEW EDITING", self._dry_run_editing, theme.BG_DARK, theme.ACCENT),
                ("PREVIEW QUEUED", self._dry_run_queued, theme.INFO, "white"),
            ],
        )

        self._button_row(
            section,
            [
                ("UPLOAD TO SITL", self._upload_queued_to_fc, theme.ACCENT_DIM, theme.TEXT_MAIN),
                ("RUN UPLOADED", self._start_uploaded_on_fc, theme.SUCCESS, "white"),
            ],
        )

    def _build_active_section(self) -> None:
        section = self._section(
            "ACTIVE MISSION",
            "현재 실행 중인 Mission 상태를 관리합니다.",
        )

        self._button_row(
            section,
            [
                ("START ACTIVE", self._start_simulation, theme.SUCCESS, "white"),
                ("STOP ACTIVE", self._stop_mission, theme.ERROR, "white"),
                ("SHOW ACTIVE", self._show_active, theme.BG_DARK, theme.ACCENT),
            ],
        )

    def _build_guided_section(self) -> None:
        section = self._section(
            "GUIDED TARGET",
            "Mission과 별개로 지도 클릭 이동 목표를 확인합니다.",
        )

        tk.Label(
            section,
            textvariable=self.guided_var,
            bg=theme.BG_PANEL,
            fg=theme.PURPLE,
            font=theme.FONT_LABEL_BOLD,
            wraplength=700,
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 8))

        self._button_row(
            section,
            [
                ("CLEAR GUIDED TARGET", self._clear_guided_target, theme.PURPLE, "white"),
                ("SET GUIDED MODE", lambda: self._safe_call("set_drone_mode", "GUIDED"), theme.BG_DARK, theme.ACCENT),
            ],
        )

    def _build_danger_section(self) -> None:
        section = self._section(
            "DANGER ZONE",
            "Mission 상태를 초기화합니다. 저장되지 않은 Editing Mission은 사라질 수 있습니다.",
        )

        self._button_row(
            section,
            [
                ("CLEAR ALL MISSIONS", self._clear_all_missions, theme.ERROR, "white"),
            ],
        )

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
            self.refresh,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            width=14,
        ).pack(side="left", padx=12, pady=8)

        self._button(
            bottom,
            "CLOSE",
            self.hide,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            width=14,
        ).pack(side="right", padx=12, pady=8)

    # ============================================================
    # Refresh
    # ============================================================
    def refresh(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            self.header_state_var.set("STATE: NO CONTROLLER")
            self.header_link_var.set("LINK: -")
            return

        state = str(getattr(mc, "mission_state", "IDLE")).upper()
        link_on = getattr(self.parent, "drone", None) is not None

        self.header_state_var.set(f"STATE: {state}")
        self.header_link_var.set("LINK: ON" if link_on else "LINK: OFF")

        color = theme.get_state_color(state)
        self.state_badge.config(bg=color, fg="white" if state != "EDITING" else theme.BG_MAIN)

        if link_on:
            self.link_badge.config(bg=theme.ACCENT_DARK, fg=theme.ACCENT)
        else:
            self.link_badge.config(bg=theme.BG_PANEL, fg=theme.TEXT_MUTED)

        editing = getattr(mc, "editing_mission", None)
        queued = getattr(mc, "queued_mission", None)
        active = getattr(mc, "active_mission", None)
        guided = getattr(mc, "guided_target", None)
        validation = getattr(mc, "last_validation_result", None)
        upload = getattr(mc, "last_upload_result", None)

        self._refresh_editing(editing)
        self._refresh_queued(queued)
        self._refresh_active(active)
        self._refresh_guided(guided)
        self._refresh_validation(validation)
        self._refresh_upload(upload)

    def _refresh_editing(self, mission) -> None:
        if not mission:
            self.editing_name_var.set("-")
            self.editing_source_var.set("-")
            self.editing_wp_var.set("0")
            self.editing_distance_var.set("-")
            self.editing_alt_var.set("-")
            self.editing_return_var.set("-")
            return

        name = mission.get("name", "-")
        source = mission.get("source", "-")
        waypoints = mission.get("waypoints", [])
        altitude = mission.get("altitude_m", "-")
        return_mode = mission.get("return_mode", "NONE")
        meta = mission.get("meta", {}) or {}
        distance = meta.get("distance_m")

        self.editing_name_var.set(str(name))
        self.editing_source_var.set(str(source))
        self.editing_wp_var.set(str(len(waypoints)))

        if distance is None:
            self.editing_distance_var.set("-")
        else:
            try:
                self.editing_distance_var.set(f"{float(distance):.1f} m")
            except Exception:
                self.editing_distance_var.set(str(distance))

        self.editing_alt_var.set(f"{altitude} m")
        self.editing_return_var.set(str(return_mode))

        self.altitude_var.set(str(altitude))
        self.return_mode_var.set(str(return_mode))

    def _refresh_queued(self, mission) -> None:
        if not mission:
            self.queued_status_var.set("EMPTY")
            self.queued_name_var.set("-")
            self.queued_wp_var.set("0")
            return

        self.queued_status_var.set("READY")
        self.queued_name_var.set(str(mission.get("name", "-")))
        self.queued_wp_var.set(str(len(mission.get("waypoints", []))))

    def _refresh_active(self, mission) -> None:
        if not mission:
            self.active_status_var.set("INACTIVE")
            self.active_name_var.set("-")
            self.active_wp_var.set("0")
            return

        self.active_status_var.set("ACTIVE")
        self.active_name_var.set(str(mission.get("name", "-")))
        self.active_wp_var.set(str(len(mission.get("waypoints", []))))

    def _refresh_guided(self, guided) -> None:
        if not guided:
            self.guided_var.set("TARGET: NONE")
            return

        lat = guided.get("lat", "-")
        lon = guided.get("lon", "-")
        alt = guided.get("alt", "-")

        try:
            self.guided_var.set(
                f"TARGET SET\nLAT {float(lat):.6f}\nLON {float(lon):.6f}\nALT {alt}"
            )
        except Exception:
            self.guided_var.set(f"TARGET SET\nLAT {lat}\nLON {lon}\nALT {alt}")

    def _refresh_validation(self, validation) -> None:
        if not validation:
            self.validation_var.set("NOT CHECKED")
            self.validation_detail_var.set("Run validation before queue or upload.")
            self.validation_badge.config(bg=theme.BG_DARK, fg=theme.WARNING)
            return

        is_valid = bool(validation.get("is_valid"))
        errors = validation.get("errors", []) or []
        warnings = validation.get("warnings", []) or []

        if is_valid:
            if warnings:
                self.validation_var.set("OK / WARN")
                self.validation_detail_var.set(f"{len(warnings)} warning(s): {warnings[0]}")
                self.validation_badge.config(bg=theme.WARNING, fg=theme.BG_MAIN)
            else:
                self.validation_var.set("VALID")
                self.validation_detail_var.set("Mission validation passed.")
                self.validation_badge.config(bg=theme.SUCCESS, fg="white")
        else:
            self.validation_var.set("INVALID")
            self.validation_detail_var.set(errors[0] if errors else "Mission validation failed.")
            self.validation_badge.config(bg=theme.ERROR, fg="white")

    def _refresh_upload(self, upload) -> None:
        if not upload:
            self.upload_var.set("NOT UPLOADED")
            self.upload_detail_var.set("No dry run or upload result.")
            self.upload_badge.config(bg=theme.BG_DARK, fg=theme.TEXT_MUTED)
            return

        success = bool(getattr(upload, "success", False))
        dry_run = bool(getattr(upload, "dry_run", False))
        message = getattr(upload, "message", "")
        count = getattr(upload, "requested_count", 0)

        if success and dry_run:
            self.upload_var.set("DRY RUN OK")
            self.upload_detail_var.set(f"{message} / items: {count}")
            self.upload_badge.config(bg=theme.INFO, fg="white")
        elif success:
            self.upload_var.set("UPLOADED")
            self.upload_detail_var.set(message or "Mission uploaded.")
            self.upload_badge.config(bg=theme.SUCCESS, fg="white")
        else:
            self.upload_var.set("UPLOAD ERROR")
            self.upload_detail_var.set(message or "Upload failed.")
            self.upload_badge.config(bg=theme.ERROR, fg="white")

    # ============================================================
    # Actions
    # ============================================================
    def _open_waypoints(self) -> None:
        self._safe_call("open_waypoint_list_window")

    def _show_editing(self) -> None:
        self._safe_call("show_editing_mission")

    def _show_active(self) -> None:
        self._safe_call("show_active_mission")

    def _save_editing(self) -> None:
        self._safe_call("save_editing_mission")
        self.refresh()

    def _load_editing(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Load Mission JSON",
            filetypes=[
                ("Mission JSON", "*.json"),
                ("All Files", "*.*"),
            ],
        )

        if not file_path:
            return

        self._safe_call("load_editing_mission", file_path)
        self.refresh()

    def _apply_options(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            messagebox.showwarning("Mission Options", "MissionController를 찾을 수 없습니다.")
            return

        try:
            altitude = float(self.altitude_var.get())
            return_mode = self.return_mode_var.get()

            if altitude <= 0:
                raise ValueError("Altitude must be positive.")

            if hasattr(mc, "update_mission_options"):
                mc.update_mission_options(
                    altitude=altitude,
                    return_mode=return_mode,
                )
            else:
                mission = getattr(mc, "editing_mission", None)

                if not mission:
                    messagebox.showinfo("Mission Options", "Editing Mission이 없습니다.")
                    return

                mission["altitude_m"] = altitude
                mission["return_mode"] = return_mode

                for wp in mission.get("waypoints", []):
                    wp["alt"] = altitude

            self._safe_call("show_editing_mission")
            self._safe_call("refresh_mission_status_panel")

            messagebox.showinfo(
                "Mission Options",
                f"Mission options applied.\nAltitude: {altitude}m\nReturn: {return_mode}",
            )

        except Exception as exc:
            messagebox.showerror("Mission Options Error", str(exc))

        self.refresh()

    def _validate_editing(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        try:
            result = mc.validate_editing()

            if result.get("is_valid"):
                warnings = result.get("warnings", [])

                if warnings:
                    messagebox.showwarning(
                        "Mission Validation",
                        "Mission 검증은 통과했지만 경고가 있습니다.\n\n"
                        + "\n".join(f"- {warning}" for warning in warnings[:8]),
                    )
                else:
                    messagebox.showinfo("Mission Validation", "Mission 검증 통과.")
            else:
                errors = result.get("errors", [])
                messagebox.showerror(
                    "Mission Validation Failed",
                    "\n".join(f"- {error}" for error in errors[:10]),
                )

        except Exception as exc:
            messagebox.showerror("Mission Validation Error", str(exc))

        self.refresh()
        self._safe_call("refresh_mission_status_panel")

    def _queue_mission(self) -> None:
        self._safe_call("queue_mission")
        self.refresh()

    def _clear_queue(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        try:
            if hasattr(mc, "clear_queued_mission"):
                mc.clear_queued_mission()
            else:
                mc.queued_mission = None

            if hasattr(self.parent, "clear_queued_mission_display"):
                self.parent.clear_queued_mission_display()

            self._safe_call("refresh_mission_status_panel")
            self.refresh()

        except Exception as exc:
            messagebox.showerror("Clear Queue Error", str(exc))

    def _start_simulation(self) -> None:
        self._safe_call("start_mission")
        self.refresh()

    def _stop_mission(self) -> None:
        self._safe_call("stop_mission")
        self.refresh()

    def _dry_run_editing(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        try:
            result = mc.dry_run_upload_editing()

            if result.success:
                messagebox.showinfo(
                    "Preview Editing",
                    f"{result.message}\n\nItem Count: {result.requested_count}",
                )
            else:
                messagebox.showerror("Preview Editing Failed", result.message)

        except Exception as exc:
            messagebox.showerror("Preview Editing Error", str(exc))

        self.refresh()
        self._safe_call("refresh_mission_status_panel")

    def _dry_run_queued(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        try:
            result = mc.dry_run_upload_queued()

            if result.success:
                messagebox.showinfo(
                    "Preview Queued",
                    f"{result.message}\n\nItem Count: {result.requested_count}",
                )
            else:
                messagebox.showerror("Preview Queued Failed", result.message)

        except Exception as exc:
            messagebox.showerror("Preview Queued Error", str(exc))

        self.refresh()
        self._safe_call("refresh_mission_status_panel")

    def _upload_queued_to_fc(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        if getattr(self.parent, "drone", None) is None:
            messagebox.showinfo("Upload to SITL", "먼저 START LINK로 SITL/MAVLink를 연결하세요.")
            return

        if not getattr(mc, "queued_mission", None):
            messagebox.showinfo("Upload to SITL", "먼저 Mission을 Queue 상태로 등록하세요.")
            return

        confirm = messagebox.askyesno(
            "Upload to SITL",
            "Queued Mission을 SITL/Flight Controller에 업로드하시겠습니까?",
        )

        if not confirm:
            return

        try:
            result = mc.upload_queued_to_fc()

            if result.success:
                messagebox.showinfo("Upload to SITL", result.message)
            else:
                messagebox.showerror("Upload to SITL Failed", result.message)

        except Exception as exc:
            messagebox.showerror("Upload to SITL Error", str(exc))

        self.refresh()
        self._safe_call("refresh_mission_status_panel")

    def _start_uploaded_on_fc(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        if getattr(self.parent, "drone", None) is None:
            messagebox.showinfo("Run Uploaded", "먼저 START LINK로 SITL/MAVLink를 연결하세요.")
            return

        try:
            result = mc.start_uploaded_mission_on_fc()

            if result.success:
                messagebox.showinfo("Run Uploaded", result.message)
            else:
                messagebox.showerror("Run Uploaded Failed", result.message)

        except Exception as exc:
            messagebox.showerror("Run Uploaded Error", str(exc))

        self.refresh()
        self._safe_call("refresh_mission_status_panel")

    def _clear_guided_target(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        try:
            if hasattr(mc, "clear_guided_target"):
                mc.clear_guided_target()

            if getattr(self.parent, "target_marker", None):
                try:
                    self.parent.target_marker.delete()
                except Exception:
                    pass
                self.parent.target_marker = None

            if getattr(self.parent, "path_line", None):
                try:
                    self.parent.path_line.delete()
                except Exception:
                    pass
                self.parent.path_line = None

            self._safe_call("refresh_mission_status_panel")

        except Exception as exc:
            messagebox.showerror("Clear Guided Target Error", str(exc))

        self.refresh()

    def _clear_all_missions(self) -> None:
        confirm = messagebox.askyesno(
            "Clear All Missions",
            "Editing / Queued / Active Mission을 모두 초기화하시겠습니까?",
        )

        if not confirm:
            return

        self._safe_call("clear_all_missions")
        self.refresh()