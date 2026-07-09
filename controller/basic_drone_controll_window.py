"""Basic RC override controller window for M-1 GCS."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox
from typing import Dict

from ui import cockpit_theme as theme


class BasicDroneControllerWindow(tk.Toplevel):
    """Keyboard and button based RC override controller."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent
        self.title("Basic Drone Controller")
        self.geometry("520x470")
        self.minsize(480, 430)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.step = 120
        self.throttle_step = 80
        self.active_send = tk.BooleanVar(value=False)

        self.channels: Dict[str, int] = {
            "roll": 1500,
            "pitch": 1500,
            "throttle": 1500,
            "yaw": 1500,
        }

        self.link_var = tk.StringVar(value="LINK: DISCONNECTED")
        self.mode_var = tk.StringVar(value="MODE: DISCONN")
        self.arm_var = tk.StringVar(value="ARM: DISARMED")
        self.rc_var = tk.StringVar(value=self._format_rc())
        self.status_var = tk.StringVar(value="STATUS: RC neutral")

        self._build_ui()
        self._bind_keys()
        self._refresh_loop()
        self._send_loop()
        self.withdraw()

    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.focus_set()
        self.refresh()

    def hide(self) -> None:
        self.active_send.set(False)
        self._neutral(send=True)
        self.withdraw()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    def _build_ui(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=64,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="BASIC DRONE CONTROLLER",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 17, "bold"),
            anchor="w",
        ).pack(side="left", padx=14)

        status = tk.Frame(self, bg=theme.BG_PANEL)
        status.pack(fill="x", padx=12, pady=12)

        for var in (self.link_var, self.mode_var, self.arm_var, self.rc_var):
            tk.Label(
                status,
                textvariable=var,
                bg=theme.BG_PANEL,
                fg=theme.TEXT_MAIN,
                font=theme.FONT_LABEL_BOLD,
                anchor="w",
            ).pack(fill="x", padx=12, pady=3)

        controls = tk.Frame(self, bg=theme.BG_MAIN)
        controls.pack(fill="both", expand=True, padx=12, pady=(0, 8))

        left = tk.Frame(controls, bg=theme.BG_PANEL)
        left.pack(side="left", fill="both", expand=True, padx=(0, 6))

        right = tk.Frame(controls, bg=theme.BG_PANEL)
        right.pack(side="left", fill="both", expand=True, padx=(6, 0))

        self._section_title(left, "Movement")
        self._button_grid(
            left,
            [
                ("Forward / W", lambda: self._pulse("pitch", 1500 + self.step)),
                ("Backward / S", lambda: self._pulse("pitch", 1500 - self.step)),
                ("Left / A", lambda: self._pulse("roll", 1500 - self.step)),
                ("Right / D", lambda: self._pulse("roll", 1500 + self.step)),
            ],
        )

        self._section_title(right, "Altitude / Yaw")
        self._button_grid(
            right,
            [
                ("Throttle + / R", lambda: self._pulse("throttle", 1500 + self.throttle_step)),
                ("Throttle - / F", lambda: self._pulse("throttle", 1500 - self.throttle_step)),
                ("Yaw Left / Q", lambda: self._pulse("yaw", 1500 - self.step)),
                ("Yaw Right / E", lambda: self._pulse("yaw", 1500 + self.step)),
            ],
        )

        send_frame = tk.Frame(self, bg=theme.BG_PANEL)
        send_frame.pack(fill="x", padx=12, pady=(0, 10))

        tk.Checkbutton(
            send_frame,
            text="Continuous RC Override",
            variable=self.active_send,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            selectcolor=theme.BG_DARK,
            activebackground=theme.BG_PANEL,
            activeforeground=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
        ).pack(side="left", padx=10, pady=8)

        theme.make_neon_button(
            send_frame,
            text="Neutral",
            command=lambda: self._neutral(send=True),
            width=10,
        ).pack(side="right", padx=8)

        theme.make_neon_button(
            send_frame,
            text="Close",
            command=self.hide,
            width=8,
        ).pack(side="right", padx=(0, 4))

        tk.Label(
            self,
            textvariable=self.status_var,
            bg=theme.BG_MAIN,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            anchor="w",
        ).pack(fill="x", padx=14, pady=(0, 10))

    def _section_title(self, parent, text: str) -> None:
        tk.Label(
            parent,
            text=text,
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(10, 6))

    def _button_grid(self, parent, items) -> None:
        for text, command in items:
            theme.make_neon_button(
                parent,
                text=text,
                command=command,
                width=20,
            ).pack(fill="x", padx=10, pady=4)

    def _bind_keys(self) -> None:
        key_map = {
            "w": lambda: self._pulse("pitch", 1500 + self.step),
            "s": lambda: self._pulse("pitch", 1500 - self.step),
            "a": lambda: self._pulse("roll", 1500 - self.step),
            "d": lambda: self._pulse("roll", 1500 + self.step),
            "q": lambda: self._pulse("yaw", 1500 - self.step),
            "e": lambda: self._pulse("yaw", 1500 + self.step),
            "r": lambda: self._pulse("throttle", 1500 + self.throttle_step),
            "f": lambda: self._pulse("throttle", 1500 - self.throttle_step),
            "space": lambda: self._neutral(send=True),
        }

        for key, callback in key_map.items():
            self.bind(f"<{key}>", lambda _event, cb=callback: cb())
            self.bind(f"<{key.upper()}>", lambda _event, cb=callback: cb())

    def _format_rc(self) -> str:
        return (
            f"RC: ROLL {self.channels['roll']} / "
            f"PITCH {self.channels['pitch']} / "
            f"THR {self.channels['throttle']} / "
            f"YAW {self.channels['yaw']}"
        )

    def _pulse(self, channel: str, value: int) -> None:
        if channel not in self.channels:
            return

        self.channels[channel] = max(1000, min(2000, int(value)))
        self.rc_var.set(self._format_rc())
        self.status_var.set(f"STATUS: {channel.upper()} {self.channels[channel]}")
        self._send_once()

        if not self.active_send.get():
            self.after(180, lambda: self._neutral(send=True))

    def _neutral(self, send: bool = False) -> None:
        self.channels.update(
            {
                "roll": 1500,
                "pitch": 1500,
                "throttle": 1500,
                "yaw": 1500,
            }
        )
        self.rc_var.set(self._format_rc())
        self.status_var.set("STATUS: RC neutral")

        if send:
            sender = getattr(self.parent, "send_rc_neutral", None)
            if sender:
                sender()

    def _send_once(self) -> None:
        sender = getattr(self.parent, "send_rc_override", None)
        if not sender:
            self.status_var.set("STATUS: send_rc_override 함수를 찾을 수 없습니다.")
            return

        sender(
            roll=self.channels["roll"],
            pitch=self.channels["pitch"],
            throttle=self.channels["throttle"],
            yaw=self.channels["yaw"],
        )

    def _send_loop(self) -> None:
        try:
            if self.winfo_viewable() and self.active_send.get():
                self._send_once()
        finally:
            if self.winfo_exists():
                self.after(100, self._send_loop)

    def refresh(self) -> None:
        connected = bool(getattr(self.parent, "drone", None))
        mode = str(getattr(self.parent, "d_mode", "DISCONN"))
        armed = bool(getattr(self.parent, "d_is_armed", False))

        self.link_var.set("LINK: CONNECTED" if connected else "LINK: DISCONNECTED")
        self.mode_var.set(f"MODE: {mode}")
        self.arm_var.set("ARM: ARMED" if armed else "ARM: DISARMED")
        self.rc_var.set(self._format_rc())

    def _refresh_loop(self) -> None:
        try:
            self.refresh()
        finally:
            if self.winfo_exists():
                self.after(500, self._refresh_loop)
