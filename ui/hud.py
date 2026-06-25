"""GCS HUD.

Cockpit UI 테마에 맞춘 compact HUD.

역할:
- 지도 하단 중앙에 작은 계기판처럼 표시
- Roll / Pitch / Yaw
- Altitude / Speed
- Mode / Armed / GPS / Battery
- Mission 상태 요약 표시

main_window.py에서 사용하는 방식:
    self.hud = GCSHUD(parent)
    self.hud.pack(...)
    self.hud.update_hud(...)
"""

from __future__ import annotations

import tkinter as tk
import math

from ui import cockpit_theme as theme


class GCSHUD(tk.Frame):
    """Compact Cockpit HUD."""

    def __init__(self, parent):
        super().__init__(
            parent,
            bg=theme.BG_DARK,
            highlightbackground=theme.BORDER_NEON,
            highlightcolor=theme.BORDER_NEON,
            highlightthickness=1,
            bd=0,
        )

        # ------------------------------------------------------------
        # HUD Values
        # ------------------------------------------------------------
        self.mode_var = tk.StringVar(value="MODE DISCONN")
        self.arm_var = tk.StringVar(value="DISARMED")
        self.alt_var = tk.StringVar(value="ALT 0.0m")
        self.speed_var = tk.StringVar(value="SPD 0.0m/s")
        self.yaw_var = tk.StringVar(value="HDG 000")
        self.gps_var = tk.StringVar(value="GPS 0")
        self.bat_var = tk.StringVar(value="BAT 0%")
        self.att_var = tk.StringVar(value="R 0.0 / P 0.0")

        self.mission_var = tk.StringVar(value="MISSION IDLE")
        self.source_var = tk.StringVar(value="SRC -")
        self.wp_var = tk.StringVar(value="WP -")
        self.guided_var = tk.StringVar(value="GUIDED -")

        self.roll = 0.0
        self.pitch = 0.0
        self.yaw = 0.0

        self._build_ui()

    # ============================================================
    # UI Build
    # ============================================================
    def _build_ui(self) -> None:
        self.configure(width=520, height=78)
        self.pack_propagate(False)

        top = tk.Frame(self, bg=theme.BG_DARK)
        top.pack(fill="x", padx=6, pady=(5, 2))

        bottom = tk.Frame(self, bg=theme.BG_DARK)
        bottom.pack(fill="x", padx=6, pady=(1, 5))

        # 왼쪽 비행 상태
        left = tk.Frame(top, bg=theme.BG_DARK)
        left.pack(side="left", fill="y")

        self.mode_badge = self._badge(
            left,
            self.mode_var,
            width=13,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
        )
        self.mode_badge.pack(side="left", padx=2)

        self.arm_badge = self._badge(
            left,
            self.arm_var,
            width=10,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
        )
        self.arm_badge.pack(side="left", padx=2)

        # 중앙 간이 자세계
        center = tk.Frame(top, bg=theme.BG_DARK)
        center.pack(side="left", expand=True, padx=6)

        self.att_canvas = tk.Canvas(
            center,
            width=86,
            height=38,
            bg=theme.BG_DARK,
            bd=0,
            highlightthickness=1,
            highlightbackground=theme.BORDER_DIM,
        )
        self.att_canvas.pack(side="left", padx=4)

        self._draw_attitude_indicator()

        self._mini_label(center, self.att_var, width=16).pack(side="left", padx=3)

        # 오른쪽 핵심 계기
        right = tk.Frame(top, bg=theme.BG_DARK)
        right.pack(side="right")

        self._mini_label(right, self.alt_var, width=11).pack(side="left", padx=2)
        self._mini_label(right, self.speed_var, width=12).pack(side="left", padx=2)
        self._mini_label(right, self.yaw_var, width=9).pack(side="left", padx=2)

        # Mission 줄
        self._mission_label(bottom, self.mission_var, width=15).pack(side="left", padx=2)
        self._mission_label(bottom, self.source_var, width=10).pack(side="left", padx=2)
        self._mission_label(bottom, self.wp_var, width=10).pack(side="left", padx=2)
        self._mission_label(bottom, self.guided_var, width=12).pack(side="left", padx=2)

        spacer = tk.Frame(bottom, bg=theme.BG_DARK)
        spacer.pack(side="left", expand=True)

        self._mini_label(bottom, self.gps_var, width=8).pack(side="right", padx=2)
        self.bat_label = self._mini_label(bottom, self.bat_var, width=10)
        self.bat_label.pack(side="right", padx=2)

    def _badge(
        self,
        parent,
        var: tk.StringVar,
        width: int,
        bg: str,
        fg: str,
    ) -> tk.Label:
        return tk.Label(
            parent,
            textvariable=var,
            bg=bg,
            fg=fg,
            width=width,
            font=("Consolas", 9, "bold"),
            padx=4,
            pady=3,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )

    def _mini_label(
        self,
        parent,
        var: tk.StringVar,
        width: int,
    ) -> tk.Label:
        return tk.Label(
            parent,
            textvariable=var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            width=width,
            font=("Consolas", 8, "bold"),
            padx=3,
            pady=2,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )

    def _mission_label(
        self,
        parent,
        var: tk.StringVar,
        width: int,
    ) -> tk.Label:
        return tk.Label(
            parent,
            textvariable=var,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            width=width,
            font=("Consolas", 8, "bold"),
            padx=3,
            pady=2,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )

    # ============================================================
    # Drawing
    # ============================================================
    def _draw_attitude_indicator(self) -> None:
        """작은 자세계 표시."""
        c = self.att_canvas
        c.delete("all")

        w = 86
        h = 38
        cx = w / 2
        cy = h / 2

        # 기준선
        c.create_line(
            4,
            cy,
            w - 4,
            cy,
            fill=theme.BORDER_DIM,
            width=1,
        )

        # pitch에 따른 수평선 이동
        pitch_offset = max(-12, min(12, -self.pitch * 0.6))

        # roll 회전선
        roll_rad = math.radians(self.roll)
        length = 32

        x1 = cx - math.cos(roll_rad) * length
        y1 = cy + pitch_offset - math.sin(roll_rad) * length
        x2 = cx + math.cos(roll_rad) * length
        y2 = cy + pitch_offset + math.sin(roll_rad) * length

        c.create_line(
            x1,
            y1,
            x2,
            y2,
            fill=theme.ACCENT,
            width=2,
        )

        # 중앙 기준점
        c.create_oval(
            cx - 3,
            cy - 3,
            cx + 3,
            cy + 3,
            outline=theme.ACCENT,
            width=1,
        )

        # 좌우 마커
        c.create_line(cx - 18, cy, cx - 8, cy, fill=theme.TEXT_MAIN, width=1)
        c.create_line(cx + 8, cy, cx + 18, cy, fill=theme.TEXT_MAIN, width=1)

        # heading tick
        c.create_text(
            cx,
            h - 7,
            text=f"{int(self.yaw) % 360:03d}",
            fill=theme.TEXT_MUTED,
            font=("Consolas", 7, "bold"),
        )

    # ============================================================
    # Update
    # ============================================================
    def update_hud(
        self,
        roll=0.0,
        pitch=0.0,
        alt=0.0,
        speed=0.0,
        mode="DISCONN",
        sats=0,
        bat_v=0.0,
        bat_p=0,
        is_armed=False,
        yaw=0.0,
        mission_state=None,
        mission_source=None,
        mission_wp=None,
        guided_target=None,
    ) -> None:
        """HUD 값 갱신.

        기존 main_window.py 호환을 위해 mission 관련 인자는 optional이다.
        """
        self.roll = self._safe_float(roll)
        self.pitch = self._safe_float(pitch)
        self.yaw = self._safe_float(yaw)

        alt = self._safe_float(alt)
        speed = self._safe_float(speed)
        bat_v = self._safe_float(bat_v)
        bat_p = self._safe_int(bat_p)
        sats = self._safe_int(sats)

        mode_text = str(mode or "DISCONN").upper()

        self.mode_var.set(f"MODE {mode_text}")
        self.arm_var.set("ARMED" if is_armed else "DISARMED")
        self.alt_var.set(f"ALT {alt:.1f}m")
        self.speed_var.set(f"SPD {speed:.1f}m/s")
        self.yaw_var.set(f"HDG {int(self.yaw) % 360:03d}")
        self.gps_var.set(f"GPS {sats}")
        self.bat_var.set(f"BAT {bat_p}%")
        self.att_var.set(f"R {self.roll:.1f} / P {self.pitch:.1f}")

        # 색상 상태
        if is_armed:
            self.arm_badge.config(bg=theme.SUCCESS, fg="white")
        else:
            self.arm_badge.config(bg=theme.BG_PANEL, fg=theme.TEXT_MUTED)

        if mode_text == "DISCONN":
            self.mode_badge.config(bg=theme.BG_PANEL, fg=theme.TEXT_MUTED)
        elif mode_text == "GUIDED":
            self.mode_badge.config(bg=theme.PURPLE, fg="white")
        elif mode_text == "AUTO":
            self.mode_badge.config(bg=theme.SUCCESS, fg="white")
        elif mode_text in ["RTL", "LAND"]:
            self.mode_badge.config(bg=theme.WARNING, fg=theme.BG_MAIN)
        else:
            self.mode_badge.config(bg=theme.ACCENT_DARK, fg=theme.ACCENT)

        if bat_p <= 20 and bat_p > 0:
            self.bat_label.config(bg=theme.ERROR, fg="white")
        elif bat_p <= 40 and bat_p > 0:
            self.bat_label.config(bg=theme.WARNING, fg=theme.BG_MAIN)
        else:
            self.bat_label.config(bg=theme.BG_PANEL, fg=theme.TEXT_MAIN)

        # Mission optional
        if mission_state is not None:
            self.mission_var.set(f"MISSION {str(mission_state).upper()}")
        else:
            self.mission_var.set("MISSION -")

        if mission_source is not None:
            self.source_var.set(f"SRC {mission_source}")
        else:
            self.source_var.set("SRC -")

        if mission_wp is not None:
            self.wp_var.set(f"WP {mission_wp}")
        else:
            self.wp_var.set("WP -")

        if guided_target:
            self.guided_var.set("GUIDED SET")
        else:
            self.guided_var.set("GUIDED -")

        self._draw_attitude_indicator()

    # ============================================================
    # Helpers
    # ============================================================
    def _safe_float(self, value) -> float:
        try:
            return float(value)
        except Exception:
            return 0.0

    def _safe_int(self, value) -> int:
        try:
            return int(value)
        except Exception:
            return 0