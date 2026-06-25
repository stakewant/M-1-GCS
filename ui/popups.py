"""Tkinter 팝업 UI 모듈."""
import time
import tkinter as tk
from tkinter import ttk


class CountdownProgressBarPopup(tk.Toplevel):
    """지정 시간 동안 진행률을 표시하는 카운트다운 팝업."""

    def __init__(self, parent, seconds: int, target_time: float, title_text: str = "대기 중..."):
        super().__init__(parent)
        self.parent = parent
        self.target_time = target_time
        self.title(title_text)

        width, height = 300, 60
        parent.update_idletasks()
        parent_x, parent_y = parent.winfo_rootx(), parent.winfo_rooty()
        pos_x = parent_x + (parent.winfo_width() // 2) - (width // 2)
        pos_y = parent_y + (parent.winfo_height() // 2) - (height * 4)

        self.geometry(f"{width}x{height}+{pos_x}+{pos_y}")
        self.resizable(False, False)
        self.attributes("-topmost", True)

        self.progress = ttk.Progressbar(self, orient="horizontal", length=250, mode="determinate")
        self.progress.pack(pady=(10, 2))
        self.progress["maximum"] = seconds

        self.time_label = tk.Label(self, text=f"{seconds}초", font=("맑은 고딕", 10, "bold"))
        self.time_label.pack(pady=(0, 5))

        self.update_countdown()

    def update_countdown(self) -> None:
        now = time.time()
        remaining_float = self.target_time - now
        remaining_int = int(max(0, remaining_float))

        if remaining_float > 0:
            self.progress["value"] = self.progress["maximum"] - remaining_float
            self.time_label.config(text=f"{remaining_int}초 후 완료", fg="blue")
            if remaining_float < 5:
                self.parent.status_var.set(f"시스템 안정화 대기 중... ({remaining_int}초 남음)")
            self.after(100, self.update_countdown)
        else:
            self.parent.status_var.set("준비 완료!!")
            self.destroy()
