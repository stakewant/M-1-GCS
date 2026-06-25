"""Mission Workflow Panel.

왼쪽 고정 패널에서 Mission 생성/검증/업로드 흐름을 단계별로 보여준다.

역할:
- Draw Mission Path
- Generate Mission
- Edit Waypoints
- Validate Mission
- Queue Mission
- Preview Upload
- Upload to SITL
- Mission Control 열기

이 패널은 단순 버튼 모음이 아니라,
현재 Mission Planning 진행 상태를 보여주는 네비게이션 패널이다.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox

from ui import cockpit_theme as theme


class MissionWorkflowPanel(tk.Frame):
    """Mission Workflow 좌측 패널."""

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

        self.state_var = tk.StringVar(value="STATE: IDLE")
        self.source_var = tk.StringVar(value="SOURCE: -")
        self.progress_var = tk.StringVar(value="PROGRESS: WAITING")
        self.next_var = tk.StringVar(value="NEXT: Draw Mission Path")

        self.step_buttons = {}
        self.step_status = {}

        self._build_ui()
        self.refresh()

    # ============================================================
    # UI 구성
    # ============================================================
    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=theme.BG_PANEL)
        header.pack(fill="x", padx=10, pady=(12, 8))

        tk.Label(
            header,
            text="MISSION",
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 18, "bold"),
            anchor="w",
        ).pack(fill="x")

        tk.Label(
            header,
            text="WORKFLOW",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            font=("Consolas", 14, "bold"),
            anchor="w",
        ).pack(fill="x")

        tk.Frame(
            self,
            bg=theme.BORDER_NEON,
            height=1,
        ).pack(fill="x", padx=10, pady=(0, 10))

        self._build_state_card()
        self._build_workflow_buttons()
        self._build_quick_tools()

    def _build_state_card(self) -> None:
        card = theme.make_card(self)
        card.pack(fill="x", padx=10, pady=(0, 10))

        tk.Label(
            card,
            textvariable=self.state_var,
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).pack(fill="x", padx=8, pady=(8, 2))

        tk.Label(
            card,
            textvariable=self.source_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=theme.FONT_SMALL,
            anchor="w",
        ).pack(fill="x", padx=8, pady=2)

        tk.Label(
            card,
            textvariable=self.progress_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            anchor="w",
        ).pack(fill="x", padx=8, pady=2)

        tk.Label(
            card,
            textvariable=self.next_var,
            bg=theme.BG_CARD,
            fg=theme.WARNING,
            font=theme.FONT_SMALL,
            anchor="w",
            wraplength=190,
            justify="left",
        ).pack(fill="x", padx=8, pady=(2, 8))

    def _build_workflow_buttons(self) -> None:
        wrapper = tk.Frame(self, bg=theme.BG_PANEL)
        wrapper.pack(fill="x", padx=10, pady=(0, 10))

        steps = [
            ("draw", "01  Draw Mission Path", self._run_draw_path),
            ("generate", "02  Generate Mission", self._run_generate_mission),
            ("edit", "03  Edit Waypoints", self._run_edit_waypoints),
            ("validate", "04  Validate Mission", self._run_validate_mission),
            ("queue", "05  Queue Mission Plan", self._run_queue_mission),
            ("preview", "06  Preview Upload", self._run_preview_upload),
            ("upload", "07  Upload to SITL", self._run_upload_to_sitl),
        ]

        for step_id, label, command in steps:
            row = tk.Frame(wrapper, bg=theme.BG_PANEL)
            row.pack(fill="x", pady=3)

            status = tk.Label(
                row,
                text="WAIT",
                width=6,
                bg=theme.BG_DARK,
                fg=theme.TEXT_DIM,
                font=("Consolas", 8, "bold"),
                relief="solid",
                bd=1,
            )
            status.pack(side="left", padx=(0, 6))

            btn = theme.make_neon_button(
                row,
                text=label,
                command=command,
                width=22,
            )
            btn.pack(side="left", fill="x", expand=True)

            self.step_buttons[step_id] = btn
            self.step_status[step_id] = status

    def _build_quick_tools(self) -> None:
        tk.Frame(
            self,
            bg=theme.BORDER_DIM,
            height=1,
        ).pack(fill="x", padx=10, pady=(4, 10))

        tools = tk.Frame(self, bg=theme.BG_PANEL)
        tools.pack(fill="x", padx=10, pady=(0, 10))

        tk.Label(
            tools,
            text="TOOLS",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).pack(fill="x", pady=(0, 5))

        self.mission_control_btn = theme.make_filled_button(
            tools,
            text="Mission Control",
            command=self._open_mission_control,
            width=24,
            bg=theme.ACCENT_DIM,
        )
        self.mission_control_btn.pack(fill="x", pady=3)

        self.image_mission_btn = theme.make_neon_button(
            tools,
            text="Image Mission Generator",
            command=self._open_image_mission,
            width=24,
        )
        self.image_mission_btn.pack(fill="x", pady=3)

        self.manual_control_btn = theme.make_neon_button(
            tools,
            text="Manual Control",
            command=self._open_manual_control,
            width=24,
        )
        self.manual_control_btn.pack(fill="x", pady=3)

        self.controller_setup_btn = theme.make_neon_button(
            tools,
            text="Controller Setup",
            command=self._open_controller_setup,
            width=24,
        )
        self.controller_setup_btn.pack(fill="x", pady=3)

    # ============================================================
    # 상태 갱신
    # ============================================================
    def refresh(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            self.state_var.set("STATE: NO CONTROLLER")
            self.source_var.set("SOURCE: -")
            self.progress_var.set("PROGRESS: -")
            self.next_var.set("NEXT: -")
            self._disable_all_steps()
            return

        state = getattr(mc, "mission_state", "IDLE")
        editing = getattr(mc, "editing_mission", None)
        queued = getattr(mc, "queued_mission", None)
        active = getattr(mc, "active_mission", None)
        validation = getattr(mc, "last_validation_result", None)
        upload = getattr(mc, "last_upload_result", None)
        drone_connected = getattr(self.parent, "drone", None) is not None

        self.state_var.set(f"STATE: {state}")

        source = "-"
        waypoint_count = 0

        mission = active or queued or editing

        if mission:
            source = mission.get("source", "-")
            waypoint_count = len(mission.get("waypoints", []))

        self.source_var.set(f"SOURCE: {source} / WP: {waypoint_count}")
        self.progress_var.set(self._make_progress_text(editing, queued, active, validation, upload))
        self.next_var.set(f"NEXT: {self._get_next_action(state, editing, queued, active, validation, upload)}")

        self._update_step_visuals(
            state=state,
            editing=editing,
            queued=queued,
            active=active,
            validation=validation,
            upload=upload,
            drone_connected=drone_connected,
        )

    def _make_progress_text(self, editing, queued, active, validation, upload) -> str:
        if active:
            return "PROGRESS: ACTIVE MISSION"
        if queued:
            return "PROGRESS: QUEUED"
        if editing:
            if validation and validation.get("is_valid"):
                return "PROGRESS: VALIDATED"
            return "PROGRESS: EDITING"
        if upload and upload.success:
            return "PROGRESS: UPLOAD READY"
        return "PROGRESS: WAITING"

    def _get_next_action(self, state, editing, queued, active, validation, upload) -> str:
        if active:
            return "Monitor or stop active mission"

        if queued:
            if not upload or not upload.success:
                return "Preview upload or upload to SITL"
            return "Run uploaded mission"

        if editing:
            if not validation:
                return "Validate mission"
            if validation.get("is_valid"):
                return "Queue mission plan"
            return "Fix validation errors"

        if state == "DRAWING":
            return "Generate mission"

        return "Draw Mission Path"

    def _disable_all_steps(self) -> None:
        for step_id in self.step_buttons:
            self._set_step(step_id, status="WAIT", visual="disabled", enabled=False)

    def _update_step_visuals(
        self,
        state,
        editing,
        queued,
        active,
        validation,
        upload,
        drone_connected,
    ) -> None:
        # 기본값
        for step_id in self.step_buttons:
            self._set_step(step_id, status="WAIT", visual="normal", enabled=True)

        # Draw
        if state == "DRAWING":
            self._set_step("draw", status="ACTIVE", visual="active", enabled=True)
        elif editing or queued or active:
            self._set_step("draw", status="DONE", visual="done", enabled=True)
        else:
            self._set_step("draw", status="READY", visual="normal", enabled=True)

        # Generate
        if editing or queued or active:
            self._set_step("generate", status="DONE", visual="done", enabled=True)
        else:
            self._set_step("generate", status="READY", visual="normal", enabled=True)

        # Edit
        self._set_step(
            "edit",
            status="READY" if editing else "WAIT",
            visual="normal" if editing else "disabled",
            enabled=bool(editing),
        )

        # Validate
        if validation:
            if validation.get("is_valid"):
                self._set_step("validate", status="DONE", visual="done", enabled=bool(editing))
            else:
                self._set_step("validate", status="FAIL", visual="error", enabled=bool(editing))
        else:
            self._set_step(
                "validate",
                status="READY" if editing else "WAIT",
                visual="normal" if editing else "disabled",
                enabled=bool(editing),
            )

        # Queue
        self._set_step(
            "queue",
            status="DONE" if queued else ("READY" if editing else "WAIT"),
            visual="done" if queued else ("normal" if editing else "disabled"),
            enabled=bool(editing and not active),
        )

        # Preview Upload
        self._set_step(
            "preview",
            status="DONE" if upload and upload.success and upload.dry_run else ("READY" if queued or editing else "WAIT"),
            visual="done" if upload and upload.success and upload.dry_run else ("normal" if queued or editing else "disabled"),
            enabled=bool(editing or queued),
        )

        # Upload
        self._set_step(
            "upload",
            status="READY" if queued and drone_connected else ("WAIT" if not queued else "LINK"),
            visual="normal" if queued and drone_connected else "disabled",
            enabled=bool(queued and drone_connected and not active),
        )

    def _set_step(self, step_id: str, status: str, visual: str, enabled: bool) -> None:
        button = self.step_buttons.get(step_id)
        label = self.step_status.get(step_id)

        if not button or not label:
            return

        theme.set_button_enabled(button, enabled)

        if visual == "active":
            theme.configure_button_as_active(button)
            label.config(text=status, bg=theme.ACCENT, fg=theme.BG_MAIN)

        elif visual == "done":
            theme.configure_button_as_done(button)
            label.config(text=status, bg=theme.ACCENT_DARK, fg=theme.TEXT_MAIN)

        elif visual == "error":
            button.config(bg=theme.ERROR, fg="white")
            label.config(text=status, bg=theme.ERROR, fg="white")

        elif visual == "disabled":
            theme.configure_button_as_disabled(button)
            label.config(text=status, bg=theme.BG_DARK, fg=theme.TEXT_DIM)

        else:
            theme.configure_button_as_normal(button)
            label.config(text=status, bg=theme.BG_DARK, fg=theme.ACCENT)

    # ============================================================
    # 버튼 동작
    # ============================================================
    def _run_draw_path(self) -> None:
        if hasattr(self.parent, "toggle_draw_mode"):
            self.parent.toggle_draw_mode()
        self.refresh()

    def _run_generate_mission(self) -> None:
        if hasattr(self.parent, "preview_draw_path"):
            self.parent.preview_draw_path()
        self.refresh()

    def _run_edit_waypoints(self) -> None:
        if hasattr(self.parent, "open_waypoint_list_window"):
            self.parent.open_waypoint_list_window()
        self.refresh()

    def _run_validate_mission(self) -> None:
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

    def _run_queue_mission(self) -> None:
        if hasattr(self.parent, "queue_mission"):
            self.parent.queue_mission()
        self.refresh()

    def _run_preview_upload(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        try:
            if getattr(mc, "queued_mission", None):
                result = mc.dry_run_upload_queued()
            elif getattr(mc, "editing_mission", None):
                result = mc.dry_run_upload_editing()
            else:
                messagebox.showinfo("Preview Upload", "Preview할 Mission이 없습니다.")
                return

            if result.success:
                messagebox.showinfo(
                    "Preview Upload",
                    f"{result.message}\n\nItem Count: {result.requested_count}",
                )
            else:
                messagebox.showerror("Preview Upload Failed", result.message)

        except Exception as exc:
            messagebox.showerror("Preview Upload Error", str(exc))

        self.refresh()

    def _run_upload_to_sitl(self) -> None:
        mc = getattr(self.parent, "mission_controller", None)

        if not mc:
            return

        if not getattr(mc, "queued_mission", None):
            messagebox.showinfo("Upload to SITL", "먼저 Queue Mission Plan을 실행하세요.")
            return

        if getattr(self.parent, "drone", None) is None:
            messagebox.showinfo("Upload to SITL", "먼저 Start Link로 SITL/MAVLink를 연결하세요.")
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

    def _open_mission_control(self) -> None:
        if hasattr(self.parent, "open_mission_manager_window"):
            self.parent.open_mission_manager_window()

    def _open_image_mission(self) -> None:
        if hasattr(self.parent, "open_image_to_path_window"):
            self.parent.open_image_to_path_window()

    def _open_manual_control(self) -> None:
        if hasattr(self.parent, "open_control_panel"):
            self.parent.open_control_panel()

    def _open_controller_setup(self) -> None:
        if hasattr(self.parent, "open_controller_settings"):
            self.parent.open_controller_settings()