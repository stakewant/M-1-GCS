"""Controller selection window for M-1 GCS."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox
from typing import Callable, Optional

from ui import cockpit_theme as theme


class ControllerSelectWindow(tk.Toplevel):
    """Manual controller launcher."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent
        self.title("Controller Select")
        self.geometry("420x360")
        self.minsize(390, 320)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.link_var = tk.StringVar(value="LINK: DISCONNECTED")
        self.mode_var = tk.StringVar(value="MODE: DISCONN")
        self.arm_var = tk.StringVar(value="ARM: WAITING")

        self._build_ui()
        self.refresh()
        self._refresh_loop()
        self.withdraw()

    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.refresh()

    def hide(self) -> None:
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
            text="CONTROLLER SELECT",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 18, "bold"),
            anchor="w",
        ).pack(side="left", padx=14)

        status = tk.Frame(self, bg=theme.BG_PANEL)
        status.pack(fill="x", padx=12, pady=12)

        for var in (self.link_var, self.mode_var, self.arm_var):
            tk.Label(
                status,
                textvariable=var,
                bg=theme.BG_PANEL,
                fg=theme.TEXT_MAIN,
                font=theme.FONT_LABEL_BOLD,
                anchor="w",
            ).pack(fill="x", padx=12, pady=4)

        body = tk.Frame(self, bg=theme.BG_MAIN)
        body.pack(fill="both", expand=True, padx=12, pady=(0, 12))

        self._controller_button(
            body,
            "Basic Drone Controller",
            self._open_basic,
            "RC Override 기반 기본 수동 조작 패널",
        )
        self._controller_button(
            body,
            "Car Style Controller",
            self._open_car,
            "스티어링·기어·페달 방식 조작 패널",
        )

        bottom = tk.Frame(self, bg=theme.BG_MAIN)
        bottom.pack(fill="x", padx=12, pady=(0, 12))

        theme.make_neon_button(
            bottom,
            text="Close",
            command=self.hide,
            width=12,
        ).pack(side="right")

    def _controller_button(
        self,
        parent,
        title: str,
        command: Callable[[], None],
        description: str,
    ) -> None:
        frame = tk.Frame(
            parent,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        frame.pack(fill="x", pady=7)

        top = tk.Frame(frame, bg=theme.BG_PANEL)
        top.pack(fill="x", padx=10, pady=(10, 2))

        tk.Label(
            top,
            text=title,
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        theme.make_neon_button(
            top,
            text="Open",
            command=command,
            width=8,
        ).pack(side="right")

        tk.Label(
            frame,
            text=description,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=theme.FONT_SMALL,
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=10, pady=(0, 10))

    def _open_basic(self) -> None:
        opener = getattr(self.parent, "open_basic_drone_controller", None)
        if not opener:
            messagebox.showwarning(
                "Controller",
                "Basic Drone Controller 실행 함수를 찾을 수 없습니다.",
            )
            return
        opener()

    def _open_car(self) -> None:
        opener = getattr(self.parent, "open_car_controller", None)
        if not opener:
            messagebox.showwarning(
                "Controller",
                "Car Style Controller 실행 함수를 찾을 수 없습니다.",
            )
            return
        opener()

    def refresh(self) -> None:
        connected = bool(getattr(self.parent, "drone", None))
        mode = str(getattr(self.parent, "d_mode", "DISCONN"))
        armed = bool(getattr(self.parent, "d_is_armed", False))

        self.link_var.set("LINK: CONNECTED" if connected else "LINK: DISCONNECTED")
        self.mode_var.set(f"MODE: {mode}")
        self.arm_var.set("ARM: ARMED" if armed else "ARM: DISARMED")

    def _refresh_loop(self) -> None:
        try:
            self.refresh()
        finally:
            if self.winfo_exists():
                self.after(500, self._refresh_loop)
