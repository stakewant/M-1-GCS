"""자동차형 드론 컨트롤러 팝업.

- 연결 전에도 UI 확인 가능
- 상태 표시등 제공
- 컨트롤러 간 전환 버튼 제공
- 조작 모드 2개 제공
  1) Accel / Brake Mode
  2) Direct F/R Mode
"""

import math
import tkinter as tk
from tkinter import messagebox


class CarControllerWindow(tk.Toplevel):
    """자동차형 드론 컨트롤러 팝업."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("Car Style Drone Controller")
        self.geometry("900x660")
        self.minsize(840, 620)
        self.resizable(True, True)
        self.configure(bg="#0b0d10")

        self.protocol("WM_DELETE_WINDOW", self.hide)

        # 상태
        self.gear = "N"
        self.drive_mode = tk.StringVar(value="ACCEL_BRAKE")
        self.active_send = tk.BooleanVar(value=False)

        self.steering = 0
        self.power = 0

        self.accel_pressed = False
        self.brake_pressed = False

        self.direct_action = None

        self.roll = 1500
        self.pitch = 1500
        self.throttle = 1500
        self.yaw = 1500

        self.gear_positions = {
            "UP": 42,
            "F": 88,
            "N": 134,
            "R": 180,
            "DOWN": 226,
        }

        self._build_ui()
        self._update_control_values()
        self._loop_status()
        self._loop_input()
        self._loop_send()

        self.withdraw()

    # ============================================================
    # 창 제어
    # ============================================================
    def show(self):
        self.deiconify()
        self.lift()

    def hide(self):
        self.withdraw()

    def toggle(self):
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    # ============================================================
    # UI
    # ============================================================
    def _build_ui(self):
        # 상단 컨트롤러 전환
        switch_bar = tk.Frame(self, bg="#111111")
        switch_bar.pack(fill="x", padx=10, pady=(8, 4))

        tk.Button(
            switch_bar,
            text="Controller Select",
            command=self.parent.open_controller_settings,
            font=("맑은 고딕", 9, "bold"),
        ).pack(side="left", padx=4)

        tk.Button(
            switch_bar,
            text="Basic Drone",
            command=self.parent.open_basic_drone_controller,
            font=("맑은 고딕", 9, "bold"),
        ).pack(side="left", padx=4)

        tk.Button(
            switch_bar,
            text="Car",
            command=lambda: None,
            bg="#00b894",
            fg="white",
            font=("맑은 고딕", 9, "bold"),
        ).pack(side="left", padx=4)

        tk.Button(
            switch_bar,
            text="Cockpit 예정",
            command=lambda: messagebox.showinfo("준비 중", "Cockpit Controller는 후속 구현 예정입니다."),
            font=("맑은 고딕", 9, "bold"),
        ).pack(side="left", padx=4)

        tk.Button(
            switch_bar,
            text="FPS 예정",
            command=lambda: messagebox.showinfo("준비 중", "FPS는 메인 화면 WASD + 마우스 감도 방식으로 구현 예정입니다."),
            font=("맑은 고딕", 9, "bold"),
        ).pack(side="left", padx=4)

        tk.Label(
            self,
            text="CAR STYLE DRONE CONTROLLER",
            bg="#0b0d10",
            fg="#64ffd8",
            font=("Consolas", 20, "bold"),
        ).pack(pady=(6, 2))

        tk.Label(
            self,
            text="Steering Wheel + Gear Shift + Pedal Control",
            bg="#0b0d10",
            fg="#9aa4ad",
            font=("맑은 고딕", 10),
        ).pack(pady=(0, 8))

        # 상단 디스플레이
        top = tk.Frame(self, bg="#0b0d10")
        top.pack(fill="x", padx=12, pady=4)

        self._build_status_panel(top).pack(side="left", fill="both", padx=(0, 8))
        self._build_vehicle_display(top).pack(side="left", fill="both", expand=True)

        # 중앙 조작부
        middle = tk.Frame(self, bg="#0b0d10")
        middle.pack(fill="both", expand=True, padx=12, pady=6)

        self._build_steering_panel(middle).pack(side="left", fill="both", expand=True, padx=(0, 8))
        self._build_gear_panel(middle).pack(side="left", fill="y", padx=(0, 8))
        self._build_mode_panel(middle).pack(side="left", fill="y")

        # 하단 페달
        bottom = tk.Frame(self, bg="#0b0d10")
        bottom.pack(fill="x", padx=12, pady=(4, 10))

        self._build_pedal_panel(bottom).pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._build_send_panel(bottom).pack(side="left", fill="x", expand=True)

    def _build_status_panel(self, parent):
        frame = tk.LabelFrame(
            parent,
            text=" Status ",
            bg="#0b0d10",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
        )

        self.status_canvas = tk.Canvas(
            frame,
            width=260,
            height=74,
            bg="#0b0d10",
            highlightthickness=0,
        )
        self.status_canvas.pack(padx=8, pady=6)

        self.conn_light = self.status_canvas.create_oval(
            18, 22, 42, 46,
            fill="#e74c3c",
            outline="white",
            width=2,
        )
        self.status_canvas.create_text(
            50, 34,
            text="MAVLink",
            fill="white",
            font=("Consolas", 10, "bold"),
            anchor="w",
        )

        self.arm_light = self.status_canvas.create_oval(
            115, 22, 139, 46,
            fill="#e74c3c",
            outline="white",
            width=2,
        )
        self.status_canvas.create_text(
            147, 34,
            text="ARM",
            fill="white",
            font=("Consolas", 10, "bold"),
            anchor="w",
        )

        self.send_light = self.status_canvas.create_oval(
            185, 22, 209, 46,
            fill="#777777",
            outline="white",
            width=2,
        )
        self.status_canvas.create_text(
            217, 34,
            text="SEND",
            fill="white",
            font=("Consolas", 10, "bold"),
            anchor="w",
        )

        return frame

    def _build_vehicle_display(self, parent):
        frame = tk.LabelFrame(
            parent,
            text=" Vehicle Display ",
            bg="#0b0d10",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
        )

        inner = tk.Frame(frame, bg="#10151c")
        inner.pack(fill="both", expand=True, padx=8, pady=6)

        self.cmd_speed_var = tk.StringVar(value="0.0 km/h")
        self.actual_speed_var = tk.StringVar(value="--.- km/h")
        self.gear_var = tk.StringVar(value="GEAR N")
        self.power_var = tk.StringVar(value="POWER 0%")
        self.mode_var = tk.StringVar(value="MODE IDLE")
        self.rc_var = tk.StringVar(value="R1500 P1500 T1500 Y1500")

        row = tk.Frame(inner, bg="#10151c")
        row.pack(fill="x", padx=6, pady=4)

        self._display_label(row, "CMD", self.cmd_speed_var).pack(side="left", expand=True, fill="x", padx=3)
        self._display_label(row, "ACT", self.actual_speed_var).pack(side="left", expand=True, fill="x", padx=3)
        self._display_label(row, "GEAR", self.gear_var).pack(side="left", expand=True, fill="x", padx=3)
        self._display_label(row, "POWER", self.power_var).pack(side="left", expand=True, fill="x", padx=3)

        tk.Label(
            inner,
            textvariable=self.mode_var,
            bg="#10151c",
            fg="#64ffd8",
            font=("Consolas", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(2, 1))

        tk.Label(
            inner,
            textvariable=self.rc_var,
            bg="#10151c",
            fg="#6dff96",
            font=("Consolas", 11, "bold"),
            anchor="w",
        ).pack(fill="x", padx=10, pady=(1, 4))

        return frame

    def _display_label(self, parent, title, var):
        box = tk.Frame(parent, bg="#161c23", bd=1, relief="ridge")

        tk.Label(
            box,
            text=title,
            bg="#161c23",
            fg="#90a4b4",
            font=("Consolas", 8, "bold"),
        ).pack()

        tk.Label(
            box,
            textvariable=var,
            bg="#161c23",
            fg="#64ffd8",
            font=("Consolas", 12, "bold"),
        ).pack(pady=(0, 2))

        return box

    def _build_steering_panel(self, parent):
        frame = tk.LabelFrame(
            parent,
            text=" Steering Wheel ",
            bg="#0b0d10",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
        )

        self.wheel_canvas = tk.Canvas(
            frame,
            width=430,
            height=300,
            bg="#15181d",
            highlightthickness=1,
            highlightbackground="#333333",
        )
        self.wheel_canvas.pack(padx=10, pady=10)

        self.wheel_cx = 215
        self.wheel_cy = 140
        self.wheel_radius = 95

        self.wheel_canvas.bind("<B1-Motion>", self.on_steering_drag)
        self.wheel_canvas.bind("<ButtonRelease-1>", self.on_steering_release)

        self._draw_wheel()
        return frame

    def _build_gear_panel(self, parent):
        frame = tk.LabelFrame(
            parent,
            text=" Gear Shift ",
            bg="#0b0d10",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
        )

        self.gear_canvas = tk.Canvas(
            frame,
            width=150,
            height=300,
            bg="#15181d",
            highlightthickness=1,
            highlightbackground="#333333",
        )
        self.gear_canvas.pack(padx=10, pady=10)

        self.gear_canvas.bind("<Button-1>", self.on_gear_select)
        self.gear_canvas.bind("<B1-Motion>", self.on_gear_select)
        self.gear_canvas.bind("<ButtonRelease-1>", self.on_gear_select)

        self._draw_gear_shift()
        return frame

    def _build_mode_panel(self, parent):
        frame = tk.LabelFrame(
            parent,
            text=" Drive Mode ",
            bg="#0b0d10",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
        )

        tk.Radiobutton(
            frame,
            text="Accel / Brake",
            value="ACCEL_BRAKE",
            variable=self.drive_mode,
            bg="#0b0d10",
            fg="white",
            selectcolor="#1b1f25",
            activebackground="#0b0d10",
            activeforeground="white",
            font=("맑은 고딕", 10, "bold"),
            command=self.on_drive_mode_change,
        ).pack(anchor="w", padx=12, pady=(18, 6))

        tk.Radiobutton(
            frame,
            text="Direct F/R",
            value="DIRECT",
            variable=self.drive_mode,
            bg="#0b0d10",
            fg="white",
            selectcolor="#1b1f25",
            activebackground="#0b0d10",
            activeforeground="white",
            font=("맑은 고딕", 10, "bold"),
            command=self.on_drive_mode_change,
        ).pack(anchor="w", padx=12, pady=6)

        tk.Label(
            frame,
            text="Accel/Brake:\n엑셀=출력 증가\n브레이크=출력 감소\n\nDirect:\n누르는 동안\n즉시 방향 입력",
            bg="#0b0d10",
            fg="#9aa4ad",
            justify="left",
            font=("맑은 고딕", 8),
        ).pack(anchor="w", padx=12, pady=(12, 6))

        return frame

    def _build_pedal_panel(self, parent):
        frame = tk.LabelFrame(
            parent,
            text=" Pedals / Direct Control ",
            bg="#0b0d10",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
        )

        self.accel_btn = tk.Button(
            frame,
            text="ACCEL",
            width=12,
            height=3,
            bg="#27ae60",
            fg="white",
            font=("Consolas", 13, "bold"),
        )
        self.accel_btn.grid(row=0, column=0, padx=8, pady=8)

        self.brake_btn = tk.Button(
            frame,
            text="BRAKE",
            width=12,
            height=3,
            bg="#c0392b",
            fg="white",
            font=("Consolas", 13, "bold"),
        )
        self.brake_btn.grid(row=0, column=1, padx=8, pady=8)

        self.direct_forward_btn = tk.Button(
            frame,
            text="FORWARD",
            width=12,
            height=3,
            bg="#2980b9",
            fg="white",
            font=("Consolas", 13, "bold"),
        )
        self.direct_forward_btn.grid(row=0, column=2, padx=8, pady=8)

        self.direct_reverse_btn = tk.Button(
            frame,
            text="REVERSE",
            width=12,
            height=3,
            bg="#8e44ad",
            fg="white",
            font=("Consolas", 13, "bold"),
        )
        self.direct_reverse_btn.grid(row=0, column=3, padx=8, pady=8)

        self.accel_btn.bind("<ButtonPress-1>", self.on_accel_press)
        self.accel_btn.bind("<ButtonRelease-1>", self.on_accel_release)

        self.brake_btn.bind("<ButtonPress-1>", self.on_brake_press)
        self.brake_btn.bind("<ButtonRelease-1>", self.on_brake_release)

        self.direct_forward_btn.bind("<ButtonPress-1>", lambda e: self.set_direct_action("F"))
        self.direct_forward_btn.bind("<ButtonRelease-1>", lambda e: self.set_direct_action(None))

        self.direct_reverse_btn.bind("<ButtonPress-1>", lambda e: self.set_direct_action("R"))
        self.direct_reverse_btn.bind("<ButtonRelease-1>", lambda e: self.set_direct_action(None))

        return frame

    def _build_send_panel(self, parent):
        frame = tk.LabelFrame(
            parent,
            text=" RC Override ",
            bg="#0b0d10",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
        )

        tk.Checkbutton(
            frame,
            text="드론에 컨트롤 값 전송",
            variable=self.active_send,
            bg="#0b0d10",
            fg="white",
            selectcolor="#1b1f25",
            activebackground="#0b0d10",
            activeforeground="white",
            font=("맑은 고딕", 9, "bold"),
            command=self.on_active_send_toggle,
        ).pack(anchor="w", padx=10, pady=(8, 2))

        self.send_notice_var = tk.StringVar(
            value="연결 전에도 UI 조작 가능. 실제 전송은 연결 + ARM 필요."
        )

        tk.Label(
            frame,
            textvariable=self.send_notice_var,
            bg="#0b0d10",
            fg="#9aa4ad",
            font=("맑은 고딕", 8),
            wraplength=300,
            justify="left",
        ).pack(anchor="w", padx=10, pady=2)

        tk.Button(
            frame,
            text="FULL STOP",
            bg="#7f8c8d",
            fg="white",
            font=("Consolas", 10, "bold"),
            command=self.full_stop,
        ).pack(side="left", padx=10, pady=8)

        tk.Button(
            frame,
            text="닫기",
            command=self.hide,
        ).pack(side="left", padx=4, pady=8)

        return frame

    # ============================================================
    # 상태 루프
    # ============================================================
    def _loop_status(self):
        if not self.winfo_exists():
            return

        is_connected = bool(getattr(self.parent, "drone", None))
        is_armed = bool(getattr(self.parent, "d_is_armed", False))
        is_sending = bool(self.active_send.get())

        self.status_canvas.itemconfig(
            self.conn_light,
            fill="#2ecc71" if is_connected else "#e74c3c",
        )
        self.status_canvas.itemconfig(
            self.arm_light,
            fill="#2ecc71" if is_armed else "#e74c3c",
        )
        self.status_canvas.itemconfig(
            self.send_light,
            fill="#2ecc71" if is_sending else "#777777",
        )

        actual_speed_ms = getattr(self.parent, "d_speed", None)
        if actual_speed_ms is None:
            self.actual_speed_var.set("--.- km/h")
        else:
            self.actual_speed_var.set(f"{actual_speed_ms * 3.6:.1f} km/h")

        if not is_connected:
            self.send_notice_var.set("MAVLink 미연결. UI 조작만 가능.")
        elif not is_armed:
            self.send_notice_var.set("드론 연결됨. ARM 후 전송 가능.")
        elif is_sending:
            self.send_notice_var.set("RC Override 전송 중.")
        else:
            self.send_notice_var.set("전송 체크 시 드론으로 값 전달.")

        self.after(300, self._loop_status)

    # ============================================================
    # Drawing
    # ============================================================
    def _draw_wheel(self):
        self.wheel_canvas.delete("all")

        cx = self.wheel_cx
        cy = self.wheel_cy
        r = self.wheel_radius

        self.wheel_canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            outline="#64ffd8",
            width=6,
        )

        self.wheel_canvas.create_oval(
            cx - 30, cy - 30, cx + 30, cy + 30,
            outline="#8a8f95",
            width=3,
        )

        angle_deg = self.steering * 0.45
        angle_rad = math.radians(angle_deg)

        for base_deg in [90, 210, 330]:
            a = angle_rad + math.radians(base_deg)
            x = cx + math.cos(a) * (r - 14)
            y = cy + math.sin(a) * (r - 14)
            self.wheel_canvas.create_line(cx, cy, x, y, fill="#64ffd8", width=5)

        self.wheel_canvas.create_text(
            cx - r - 30,
            cy,
            text="L",
            fill="#9aa4ad",
            font=("Consolas", 16, "bold"),
        )

        self.wheel_canvas.create_text(
            cx + r + 30,
            cy,
            text="R",
            fill="#9aa4ad",
            font=("Consolas", 16, "bold"),
        )

        self.wheel_canvas.create_text(
            cx,
            270,
            text=f"STEERING {self.steering:+d}",
            fill="white",
            font=("Consolas", 14, "bold"),
        )

    def _draw_gear_shift(self):
        self.gear_canvas.delete("all")

        self.gear_canvas.create_rectangle(
            45, 22, 105, 255,
            fill="#1b1f25",
            outline="#555555",
            width=2,
        )

        self.gear_canvas.create_line(75, 35, 75, 238, fill="#8ea0af", width=5)

        for gear_name, y in self.gear_positions.items():
            self.gear_canvas.create_oval(
                65, y - 7, 85, y + 7,
                fill="#2c3e50",
                outline="white",
            )

            self.gear_canvas.create_text(
                112,
                y,
                text=gear_name,
                fill="white" if self.gear == gear_name else "#9aa4ad",
                font=("Consolas", 12, "bold"),
                anchor="w",
            )

        lever_y = self.gear_positions[self.gear]
        self.gear_canvas.create_oval(
            51, lever_y - 16, 99, lever_y + 16,
            fill="#64ffd8",
            outline="white",
            width=3,
        )

        self.gear_canvas.create_text(
            75,
            280,
            text=f"GEAR {self.gear}",
            fill="#64ffd8",
            font=("Consolas", 14, "bold"),
        )

    # ============================================================
    # Events
    # ============================================================
    def on_steering_drag(self, event):
        dx = event.x - self.wheel_cx
        self.steering = int(max(-100, min(100, dx)))
        self._update_control_values()
        self._draw_wheel()

    def on_steering_release(self, event):
        self.steering = 0
        self._update_control_values()
        self._draw_wheel()

    def _nearest_gear_by_y(self, y_value):
        best_gear = "N"
        best_dist = 999999

        for gear_name, gear_y in self.gear_positions.items():
            dist = abs(y_value - gear_y)
            if dist < best_dist:
                best_dist = dist
                best_gear = gear_name

        return best_gear

    def on_gear_select(self, event):
        self.gear = self._nearest_gear_by_y(event.y)
        self._draw_gear_shift()
        self._update_control_values()

    def on_drive_mode_change(self):
        self.accel_pressed = False
        self.brake_pressed = False
        self.direct_action = None
        self.power = 0
        self._update_control_values()

    def on_accel_press(self, event):
        if self.drive_mode.get() != "ACCEL_BRAKE":
            return

        self.accel_pressed = True
        self.brake_pressed = False
        self.accel_btn.config(relief="sunken")

    def on_accel_release(self, event):
        self.accel_pressed = False
        self.accel_btn.config(relief="raised")

    def on_brake_press(self, event):
        if self.drive_mode.get() != "ACCEL_BRAKE":
            return

        self.brake_pressed = True
        self.accel_pressed = False
        self.brake_btn.config(relief="sunken")

    def on_brake_release(self, event):
        self.brake_pressed = False
        self.brake_btn.config(relief="raised")

    def set_direct_action(self, action):
        if self.drive_mode.get() != "DIRECT":
            return

        self.direct_action = action

        if action is None:
            self.power = 0

        self._update_control_values()

    def _loop_input(self):
        if not self.winfo_exists():
            return

        changed = False

        if self.drive_mode.get() == "ACCEL_BRAKE":
            if self.accel_pressed:
                self.power = min(100, self.power + 2)
                changed = True

            if self.brake_pressed:
                self.power = max(0, self.power - 5)
                changed = True

        elif self.drive_mode.get() == "DIRECT":
            if self.direct_action in ["F", "R"]:
                self.power = 80
                changed = True

        if changed:
            self._update_control_values()

        self.after(80, self._loop_input)

    def full_stop(self):
        self.power = 0
        self.steering = 0
        self.gear = "N"
        self.direct_action = None

        self._draw_wheel()
        self._draw_gear_shift()
        self._update_control_values()

        if self.active_send.get():
            self._send_neutral_once()

    # ============================================================
    # 전송
    # ============================================================
    def on_active_send_toggle(self):
        if self.active_send.get():
            if not getattr(self.parent, "drone", None):
                messagebox.showwarning("연결 필요", "드론이 연결되지 않았습니다.")
                self.active_send.set(False)
                return

            if not getattr(self.parent, "d_is_armed", False):
                messagebox.showwarning("ARM 필요", "드론이 DISARM 상태입니다.")
                self.active_send.set(False)
                return
        else:
            self._send_neutral_once()

    # ============================================================
    # Mapping
    # ============================================================
    def _update_control_values(self):
        roll = 1500
        pitch = 1500
        throttle = 1500
        yaw = 1500 + int(self.steering * 5)
        yaw = max(1000, min(2000, yaw))

        active_gear = self.gear

        if self.drive_mode.get() == "DIRECT" and self.direct_action in ["F", "R"]:
            active_gear = self.direct_action

        if active_gear == "F":
            pitch = 1500 + int(self.power * 5)

        elif active_gear == "R":
            pitch = 1500 - int(self.power * 5)

        elif active_gear == "UP":
            throttle = 1500 + int(self.power * 5)

        elif active_gear == "DOWN":
            throttle = 1500 - int(self.power * 5)

        self.roll = max(1000, min(2000, roll))
        self.pitch = max(1000, min(2000, pitch))
        self.throttle = max(1000, min(2000, throttle))
        self.yaw = max(1000, min(2000, yaw))

        self.parent.js_roll = self.roll
        self.parent.js_pitch = self.pitch
        self.parent.js_throttle = self.throttle
        self.parent.js_yaw = self.yaw

        self._update_display_vars(active_gear)

    def _update_display_vars(self, active_gear):
        cmd_speed = 0.0
        mode_text = "IDLE"

        if active_gear == "F":
            cmd_speed = self.power * 0.45
            mode_text = "FORWARD"

        elif active_gear == "R":
            cmd_speed = self.power * 0.30
            mode_text = "REVERSE"

        elif active_gear == "UP":
            cmd_speed = self.power * 0.22
            mode_text = "ASCEND"

        elif active_gear == "DOWN":
            cmd_speed = self.power * 0.22
            mode_text = "DESCEND"

        self.cmd_speed_var.set(f"{cmd_speed:.1f} km/h")
        self.gear_var.set(f"GEAR {self.gear}")
        self.power_var.set(f"POWER {self.power}%")
        self.mode_var.set(f"MODE {mode_text}")
        self.rc_var.set(f"R{self.roll} P{self.pitch} T{self.throttle} Y{self.yaw}")

    # ============================================================
    # Send Loop
    # ============================================================
    def _loop_send(self):
        if not self.winfo_exists():
            return

        if self.active_send.get():
            self._send_rc_override()

        self.after(100, self._loop_send)

    def _send_rc_override(self):
        if not getattr(self.parent, "drone", None):
            self.active_send.set(False)
            return

        if not getattr(self.parent, "d_is_armed", False):
            self.active_send.set(False)
            self._send_neutral_once()
            return

        try:
            if hasattr(self.parent, "send_rc_override"):
                self.parent.send_rc_override(
                    roll=self.roll,
                    pitch=self.pitch,
                    throttle=self.throttle,
                    yaw=self.yaw,
                )
        except Exception as exc:
            print("[CAR CONTROLLER SEND ERROR]", exc)

    def _send_neutral_once(self):
        if not getattr(self.parent, "drone", None):
            return

        try:
            if hasattr(self.parent, "send_rc_neutral"):
                self.parent.send_rc_neutral()
        except Exception:
            pass