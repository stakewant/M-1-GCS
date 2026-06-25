"""Cockpit UI Theme.

검은색 기반 + 밝은 녹색 테두리의 SF cockpit 스타일 공통 테마.
각 UI 파일에서 색상/폰트/버튼 스타일을 통일하기 위해 사용한다.
"""

from __future__ import annotations

import tkinter as tk


# ============================================================
# Base Colors
# ============================================================
BG_MAIN = "#050807"          # 거의 검은색
BG_PANEL = "#0b1210"         # 짙은 녹흑색
BG_CARD = "#101a17"          # 카드 배경
BG_DARK = "#030504"          # 더 어두운 배경

BORDER_NEON = "#00ff99"      # 밝은 녹색 테두리
BORDER_DIM = "#007a4d"       # 어두운 녹색 테두리

TEXT_MAIN = "#d8fff0"        # 밝은 민트 흰색
TEXT_MUTED = "#7fae9b"       # 흐린 녹색
TEXT_DIM = "#4d806d"         # 더 흐린 녹색

ACCENT = "#00ff99"           # 네온 녹색
ACCENT_DIM = "#008f5f"       # 어두운 녹색
ACCENT_DARK = "#003d29"      # 매우 어두운 녹색

WARNING = "#f1c40f"
ERROR = "#ff4d4d"
INFO = "#3498db"
SUCCESS = "#2ecc71"
PURPLE = "#9b59b6"
ORANGE = "#e67e22"


# ============================================================
# Mission State Colors
# ============================================================
STATE_COLORS = {
    "IDLE": "#7f8c8d",
    "DRAWING": "#e67e22",
    "EDITING": "#f1c40f",
    "QUEUED": "#3498db",
    "ACTIVE": "#2ecc71",
    "GUIDED": "#9b59b6",
    "STOPPED": "#95a5a6",
    "ERROR": "#e74c3c",
}


# ============================================================
# Fonts
# ============================================================
FONT_TITLE = ("Consolas", 16, "bold")
FONT_SUBTITLE = ("Consolas", 12, "bold")
FONT_LABEL = ("Consolas", 10)
FONT_LABEL_BOLD = ("Consolas", 10, "bold")
FONT_SMALL = ("Consolas", 9)
FONT_BUTTON = ("맑은 고딕", 10, "bold")
FONT_BUTTON_SMALL = ("맑은 고딕", 9, "bold")


# ============================================================
# Common Helpers
# ============================================================
def apply_root_theme(root: tk.Misc) -> None:
    """root window 또는 frame에 기본 배경을 적용한다."""
    try:
        root.configure(bg=BG_MAIN)
    except Exception:
        pass


def make_panel(
    parent,
    bg: str = BG_PANEL,
    border: str = BORDER_NEON,
    border_width: int = 1,
    relief: str = "solid",
) -> tk.Frame:
    """네온 테두리 패널 생성."""
    return tk.Frame(
        parent,
        bg=bg,
        highlightbackground=border,
        highlightcolor=border,
        highlightthickness=border_width,
        bd=0,
        relief=relief,
    )


def make_card(
    parent,
    bg: str = BG_CARD,
    border: str = BORDER_DIM,
    border_width: int = 1,
) -> tk.Frame:
    """정보 표시용 카드 패널 생성."""
    return tk.Frame(
        parent,
        bg=bg,
        highlightbackground=border,
        highlightcolor=border,
        highlightthickness=border_width,
        bd=0,
    )


def make_title_label(parent, text: str) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=BG_PANEL,
        fg=ACCENT,
        font=FONT_TITLE,
        anchor="w",
    )


def make_section_label(parent, text: str) -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        bg=BG_PANEL,
        fg=TEXT_MAIN,
        font=FONT_SUBTITLE,
        anchor="w",
    )


def make_value_label(parent, textvariable=None, text: str = "") -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        textvariable=textvariable,
        bg=BG_PANEL,
        fg=TEXT_MAIN,
        font=FONT_LABEL,
        anchor="w",
    )


def make_muted_label(parent, textvariable=None, text: str = "") -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        textvariable=textvariable,
        bg=BG_PANEL,
        fg=TEXT_MUTED,
        font=FONT_SMALL,
        anchor="w",
    )


def make_status_badge(parent, textvariable=None, text: str = "") -> tk.Label:
    return tk.Label(
        parent,
        text=text,
        textvariable=textvariable,
        bg=ACCENT_DARK,
        fg=ACCENT,
        font=FONT_LABEL_BOLD,
        padx=8,
        pady=3,
        anchor="center",
        highlightbackground=BORDER_NEON,
        highlightthickness=1,
    )


def make_neon_button(
    parent,
    text: str,
    command=None,
    width: int = 18,
    bg: str = BG_DARK,
    fg: str = ACCENT,
    active_bg: str = ACCENT_DARK,
    active_fg: str = TEXT_MAIN,
) -> tk.Button:
    """검은색+네온 녹색 버튼."""
    return tk.Button(
        parent,
        text=text,
        command=command,
        width=width,
        bg=bg,
        fg=fg,
        activebackground=active_bg,
        activeforeground=active_fg,
        disabledforeground=TEXT_DIM,
        font=FONT_BUTTON_SMALL,
        relief="solid",
        bd=1,
        highlightbackground=BORDER_NEON,
        highlightcolor=BORDER_NEON,
        highlightthickness=1,
        cursor="hand2",
    )


def make_filled_button(
    parent,
    text: str,
    command=None,
    width: int = 18,
    bg: str = ACCENT_DIM,
    fg: str = TEXT_MAIN,
) -> tk.Button:
    """강조 버튼."""
    return tk.Button(
        parent,
        text=text,
        command=command,
        width=width,
        bg=bg,
        fg=fg,
        activebackground=ACCENT,
        activeforeground=BG_MAIN,
        disabledforeground=TEXT_DIM,
        font=FONT_BUTTON_SMALL,
        relief="solid",
        bd=1,
        highlightbackground=BORDER_NEON,
        highlightcolor=BORDER_NEON,
        highlightthickness=1,
        cursor="hand2",
    )


def set_button_enabled(button: tk.Button, enabled: bool) -> None:
    """버튼 활성/비활성 상태 설정."""
    try:
        button.config(state="normal" if enabled else "disabled")
    except Exception:
        pass


def get_state_color(state: str) -> str:
    """Mission state 색상 반환."""
    return STATE_COLORS.get(str(state).upper(), "#7f8c8d")


def apply_neon_border(widget, color: str = BORDER_NEON, width: int = 1) -> None:
    """기존 위젯에 네온 테두리 적용."""
    try:
        widget.configure(
            highlightbackground=color,
            highlightcolor=color,
            highlightthickness=width,
        )
    except Exception:
        pass


def configure_button_as_active(button: tk.Button) -> None:
    """버튼을 현재 활성 단계처럼 표시."""
    try:
        button.config(
            bg=ACCENT,
            fg=BG_MAIN,
            activebackground=TEXT_MAIN,
            activeforeground=BG_MAIN,
        )
    except Exception:
        pass


def configure_button_as_normal(button: tk.Button) -> None:
    """버튼을 기본 네온 스타일로 표시."""
    try:
        button.config(
            bg=BG_DARK,
            fg=ACCENT,
            activebackground=ACCENT_DARK,
            activeforeground=TEXT_MAIN,
        )
    except Exception:
        pass


def configure_button_as_done(button: tk.Button) -> None:
    """완료된 단계 버튼 스타일."""
    try:
        button.config(
            bg=ACCENT_DARK,
            fg=TEXT_MAIN,
            activebackground=ACCENT_DIM,
            activeforeground=TEXT_MAIN,
        )
    except Exception:
        pass


def configure_button_as_disabled(button: tk.Button) -> None:
    """비활성 단계 버튼 스타일."""
    try:
        button.config(
            bg="#07100d",
            fg=TEXT_DIM,
            activebackground="#07100d",
            activeforeground=TEXT_DIM,
        )
    except Exception:
        pass