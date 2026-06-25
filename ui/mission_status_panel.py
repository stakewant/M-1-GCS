"""Mission Status Panel.

오른쪽 패널에 표시되는 Mission 상태 카드 UI.

역할:
- Mission State 표시
- Editing / Queued / Active Mission 요약
- Validation 상태 표시
- Upload / Dry Run 상태 표시
- Guided Target 상태 표시
- 다음 행동 안내
- Mission 관련 빠른 버튼 제공

Cockpit Theme:
- 검은색 기반
- 네온 녹색 테두리
- 상태별 색상 강조
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from ui import cockpit_theme as theme


class MissionStatusPanel(tk.Frame):
    """Mission 상태 요약 패널."""

    def __init__(self, parent):
        super().__init__(
            parent,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            bd=0,
        )

        self.parent = parent

        # ------------------------------------------------------------
        # StringVars
        # ------------------------------------------------------------
        self.state_var = tk.StringVar(value="IDLE")
        self.state_color = theme.TEXT_MUTED

        self.source_var = tk.StringVar(value="-")
        self.name_var = tk.StringVar(value="-")
        self.wp_count_var = tk.StringVar(value="0")
        self.distance_var = tk.StringVar(value="-")
        self.altitude_var = tk.StringVar(value="-")
        self.return_var = tk.StringVar(value="-")

        self.validation_status_var = tk.StringVar(value="NOT CHECKED")
        self.validation_detail_var = tk.StringVar(value="Mission validation has not been executed.")

        self.upload_status_var = tk.StringVar(value="NOT UPLOADED")
        self.upload_detail_var = tk.StringVar(value="No MAVLink upload or dry run result.")

        self.guided_status_var = tk.StringVar(value="TARGET: NONE")
        self.next_action_var = tk.StringVar(value="Draw or load mission.")

        self.saved_path_var = tk.StringVar(value="SAVE: -")

        # ------------------------------------------------------------
        # UI Build
        # ------------------------------------------------------------
        self._build_ui()
        self.refresh()

    # ============================================================
    # App Resolver
    # ============================================================
    def _get_app(self):
        """MissionController를 가진 상위 Tk 객체를 찾는다.

        MissionStatusPanel은 right_panel_container 안에 들어가기 때문에
        self.parent가 바로 GCSMap이 아닐 수 있다.
        """
        widget = self

        while widget is not None:
            if hasattr(widget, "mission_controller"):
                return widget

            widget = getattr(widget, "master", None)

        return None

    # ============================================================
    # UI Build
    # ============================================================
    def _build_ui(self) -> None:
        self.configure(bg=theme.BG_PANEL)

        self._build_state_header()
        self._build_mission_card()
        self._build_validation_card()
        self._build_upload_card()
        self._build_guided_card()
        self._build_next_action_card()
        self._build_action_buttons()

    def _build_state_header(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(fill="x", padx=8, pady=(8, 6))

        tk.Label(
            header,
            text="STATE",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 10, "bold"),
            width=8,
            anchor="w",
        ).pack(side="left", padx=(8, 4), pady=8)

        self.state_badge = tk.Label(
            header,
            textvariable=self.state_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 13, "bold"),
            anchor="center",
            padx=10,
            pady=4,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.state_badge.pack(side="left", fill="x", expand=True, padx=(0, 8), pady=6)

    def _build_mission_card(self) -> None:
        card = self._card("MISSION SUMMARY")

        self._kv(card, "NAME", self.name_var)
        self._kv(card, "SOURCE", self.source_var)
        self._kv(card, "WAYPOINTS", self.wp_count_var)
        self._kv(card, "DISTANCE", self.distance_var)
        self._kv(card, "ALTITUDE", self.altitude_var)
        self._kv(card, "RETURN", self.return_var)
        self._kv(card, "SAVED", self.saved_path_var)

    def _build_validation_card(self) -> None:
        card = self._card("VALIDATION")

        self.validation_badge = tk.Label(
            card,
            textvariable=self.validation_status_var,
            bg=theme.BG_DARK,
            fg=theme.WARNING,
            font=("Consolas", 11, "bold"),
            anchor="center",
            padx=8,
            pady=4,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        self.validation_badge.pack(fill="x", padx=10, pady=(2, 6))

        tk.Label(
            card,
            textvariable=self.validation_detail_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            anchor="w",
            justify="left",
            wraplength=260,
        ).pack(fill="x", padx=10, pady=(0, 8))

    def _build_upload_card(self) -> None:
        card = self._card("UPLOAD")

        self.upload_badge = tk.Label(
            card,
            textvariable=self.upload_status_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 11, "bold"),
            anchor="center",
            padx=8,
            pady=4,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        self.upload_badge.pack(fill="x", padx=10, pady=(2, 6))

        tk.Label(
            card,
            textvariable=self.upload_detail_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            anchor="w",
            justify="left",
            wraplength=260,
        ).pack(fill="x", padx=10, pady=(0, 8))

    def _build_guided_card(self) -> None:
        card = self._card("GUIDED TARGET")

        tk.Label(
            card,
            textvariable=self.guided_status_var,
            bg=theme.BG_CARD,
            fg=theme.PURPLE,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
            justify="left",
            wraplength=260,
        ).pack(fill="x", padx=10, pady=(2, 8))

    def _build_next_action_card(self) -> None:
        card = self._card("NEXT ACTION")

        tk.Label(
            card,
            textvariable=self.next_action_var,
            bg=theme.BG_CARD,
            fg=theme.WARNING,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
            justify="left",
            wraplength=260,
        ).pack(fill="x", padx=10, pady=(2, 10))

    def _build_action_buttons(self) -> None:
        wrapper = tk.Frame(self, bg=theme.BG_PANEL)
        wrapper.pack(fill="x", padx=8, pady=(0, 8))

        row1 = tk.Frame(wrapper, bg=theme.BG_PANEL)
        row1.pack(fill="x", pady=3)

        self._small_button(
            row1,
            "VALIDATE",
            self._validate_mission,
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
        ).pack(side="left", fill="x", expand=True, padx=(0, 3))

        self._small_button(
            row1,
            "QUEUE",
            self._queue_mission,
            bg=theme.INFO,
            fg="white",
        ).pack(side="left", fill="x", expand=True, padx=(3, 0))

        row2 = tk.Frame(wrapper, bg=theme.BG_PANEL)
        row2.pack(fill="x", pady=3)

        self._small_button(
            row2,
            "EDIT WP",
            self._open_waypoints,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(side="left", fill="x", expand=True, padx=(0, 3))

        self._small_button(
            row2,
            "CONTROL",
            self._open_mission_control,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(side="left", fill="x", expand=True, padx=(3, 0))

    # ============================================================
    # Widget Helpers
    # ============================================================
    def _card(self, title: str) -> tk.Frame:
        card = tk.Frame(
            self,
            bg=theme.BG_CARD,
            highlightbackground=theme.BORDER_DIM,
            highlightcolor=theme.BORDER_DIM,
            highlightthickness=1,
            bd=0,
        )
        card.pack(fill="x", padx=8, pady=6)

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
            width=10,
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

    def _small_button(self, parent, text: str, command, bg: str, fg: str) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=theme.ACCENT,
            activeforeground=theme.BG_MAIN,
            disabledforeground=theme.TEXT_DIM,
            font=("맑은 고딕", 8, "bold"),
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
            padx=4,
            pady=4,
        )

    # ============================================================
    # Refresh
    # ============================================================
    def refresh(self) -> None:
        app = self._get_app()

        if app is None:
            self._set_no_app_state()
            return

        mc = getattr(app, "mission_controller", None)

        if mc is None:
            self._set_no_app_state()
            return

        state = getattr(mc, "mission_state", "IDLE")
        editing = getattr(mc, "editing_mission", None)
        queued = getattr(mc, "queued_mission", None)
        active = getattr(mc, "active_mission", None)
        guided_target = getattr(mc, "guided_target", None)
        validation = getattr(mc, "last_validation_result", None)
        upload = getattr(mc, "last_upload_result", None)
        saved_path = getattr(mc, "last_saved_mission_path", None)

        current_mission = active or queued or editing

        self._update_state(state)
        self._update_mission_summary(current_mission, saved_path)
        self._update_validation(validation)
        self._update_upload(upload)
        self._update_guided(guided_target)
        self._update_next_action(
            state=state,
            editing=editing,
            queued=queued,
            active=active,
            validation=validation,
            upload=upload,
            app=app,
        )

    def _set_no_app_state(self) -> None:
        self.state_var.set("NO APP")
        self.state_badge.config(bg=theme.ERROR, fg="white")

        self.name_var.set("-")
        self.source_var.set("-")
        self.wp_count_var.set("0")
        self.distance_var.set("-")
        self.altitude_var.set("-")
        self.return_var.set("-")

        self.validation_status_var.set("ERROR")
        self.validation_detail_var.set("MissionController를 찾을 수 없습니다.")

        self.upload_status_var.set("ERROR")
        self.upload_detail_var.set("Application context error.")

        self.guided_status_var.set("TARGET: -")
        self.next_action_var.set("Check panel parent connection.")

    def _update_state(self, state: str) -> None:
        state = str(state or "IDLE").upper()
        color = theme.get_state_color(state)

        self.state_var.set(state)
        self.state_badge.config(bg=color, fg="white" if state != "EDITING" else theme.BG_MAIN)

    def _update_mission_summary(self, mission, saved_path) -> None:
        if not mission:
            self.name_var.set("-")
            self.source_var.set("-")
            self.wp_count_var.set("0")
            self.distance_var.set("-")
            self.altitude_var.set("-")
            self.return_var.set("-")
            self.saved_path_var.set("-")
            return

        name = mission.get("name", "-")
        source = mission.get("source", "-")
        waypoints = mission.get("waypoints", [])
        altitude = mission.get("altitude_m", "-")
        return_mode = mission.get("return_mode", "-")
        meta = mission.get("meta", {}) or {}

        distance = meta.get("distance_m", None)

        self.name_var.set(str(name))
        self.source_var.set(str(source))
        self.wp_count_var.set(str(len(waypoints)))

        if distance is None:
            self.distance_var.set("-")
        else:
            try:
                self.distance_var.set(f"{float(distance):.1f} m")
            except Exception:
                self.distance_var.set(str(distance))

        self.altitude_var.set(f"{altitude} m" if altitude != "-" else "-")
        self.return_var.set(str(return_mode))

        if saved_path:
            self.saved_path_var.set("YES")
        else:
            self.saved_path_var.set("NO")

    def _update_validation(self, validation) -> None:
        if not validation:
            self.validation_status_var.set("NOT CHECKED")
            self.validation_detail_var.set("Run validation before queue or upload.")
            self.validation_badge.config(bg=theme.BG_DARK, fg=theme.WARNING)
            return

        is_valid = bool(validation.get("is_valid"))
        errors = validation.get("errors", []) or []
        warnings = validation.get("warnings", []) or []

        if is_valid:
            if warnings:
                self.validation_status_var.set("OK / WARN")
                detail = f"{len(warnings)} warning(s): {warnings[0]}"
                self.validation_badge.config(bg=theme.WARNING, fg=theme.BG_MAIN)
            else:
                self.validation_status_var.set("VALID")
                detail = "Mission validation passed."
                self.validation_badge.config(bg=theme.SUCCESS, fg="white")
        else:
            self.validation_status_var.set("INVALID")
            detail = errors[0] if errors else "Mission validation failed."
            self.validation_badge.config(bg=theme.ERROR, fg="white")

        self.validation_detail_var.set(detail)

    def _update_upload(self, upload) -> None:
        if not upload:
            self.upload_status_var.set("NOT UPLOADED")
            self.upload_detail_var.set("No dry run or upload result.")
            self.upload_badge.config(bg=theme.BG_DARK, fg=theme.TEXT_MUTED)
            return

        success = bool(getattr(upload, "success", False))
        dry_run = bool(getattr(upload, "dry_run", False))
        message = getattr(upload, "message", "")
        count = getattr(upload, "requested_count", 0)

        if success and dry_run:
            self.upload_status_var.set("DRY RUN OK")
            self.upload_detail_var.set(f"{message} / items: {count}")
            self.upload_badge.config(bg=theme.INFO, fg="white")
        elif success:
            self.upload_status_var.set("UPLOADED")
            self.upload_detail_var.set(message or "Mission uploaded.")
            self.upload_badge.config(bg=theme.SUCCESS, fg="white")
        else:
            self.upload_status_var.set("UPLOAD ERROR")
            self.upload_detail_var.set(message or "Upload failed.")
            self.upload_badge.config(bg=theme.ERROR, fg="white")

    def _update_guided(self, guided_target) -> None:
        if not guided_target:
            self.guided_status_var.set("TARGET: NONE")
            return

        lat = guided_target.get("lat", "-")
        lon = guided_target.get("lon", "-")
        alt = guided_target.get("alt", "-")

        try:
            self.guided_status_var.set(
                f"TARGET SET\nLAT {float(lat):.6f}\nLON {float(lon):.6f}\nALT {alt}"
            )
        except Exception:
            self.guided_status_var.set(f"TARGET SET\nLAT {lat}\nLON {lon}\nALT {alt}")

    def _update_next_action(
        self,
        state,
        editing,
        queued,
        active,
        validation,
        upload,
        app,
    ) -> None:
        drone_connected = getattr(app, "drone", None) is not None

        if active:
            self.next_action_var.set("Monitor active mission or stop mission.")
            return

        if queued:
            if not drone_connected:
                self.next_action_var.set("Start Link before uploading to SITL.")
                return

            if not upload or not getattr(upload, "success", False):
                self.next_action_var.set("Preview upload or upload queued mission.")
                return

            self.next_action_var.set("Run uploaded mission or monitor status.")
            return

        if editing:
            if not validation:
                self.next_action_var.set("Validate mission before queue.")
                return

            if not validation.get("is_valid"):
                self.next_action_var.set("Fix validation errors in waypoints.")
                return

            self.next_action_var.set("Queue mission plan.")
            return

        if str(state).upper() == "DRAWING":
            self.next_action_var.set("Draw path and generate mission.")
            return

        self.next_action_var.set("Draw Mission Path or load saved mission.")

    # ============================================================
    # Button Actions
    # ============================================================
    def _safe_call(self, method_name: str, *args, **kwargs):
        app = self._get_app()

        if app is None:
            messagebox.showwarning("Mission Status", "Application context를 찾을 수 없습니다.")
            return None

        method = getattr(app, method_name, None)

        if not method:
            messagebox.showwarning("Mission Status", f"{method_name} 메서드가 없습니다.")
            return None

        return method(*args, **kwargs)

    def _validate_mission(self) -> None:
        app = self._get_app()

        if app is None or not hasattr(app, "mission_controller"):
            messagebox.showwarning("Validation", "MissionController를 찾을 수 없습니다.")
            return

        try:
            result = app.mission_controller.validate_editing()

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

    def _queue_mission(self) -> None:
        self._safe_call("queue_mission")
        self.refresh()

    def _open_waypoints(self) -> None:
        self._safe_call("open_waypoint_list_window")

    def _open_mission_control(self) -> None:
        self._safe_call("open_mission_manager_window")