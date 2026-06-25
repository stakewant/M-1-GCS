"""메인 GCS 화면 모듈.

Cockpit UI 개편 버전.

역할:
- 검은색 + 네온 녹색 콕핏형 레이아웃
- 왼쪽 Mission Workflow Panel
- 중앙 Map
- 지도 가운데 아래 Start Link / Aircraft Skin Dock
- 오른쪽 Mission Status Panel + HUD
- SITL / MAVLink 연결
- 드론 위치 마커 표시
- 코드 기반 LINE 드론 아이콘 모드
- 지도 클릭 GUIDED 이동
- Draw Path / Path Analysis 연결
- MissionController 연결
- Mission Manager 팝업 호출
- Waypoint List 팝업 호출
- Manual Control 팝업 호출
- 3축 경로 설계 및 3D 모델 외곽선 추출 창 호출
- 지도 영역 다운로드 창 호출
"""

from __future__ import annotations

import atexit
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import traceback

import tkintermapview
from pymavlink import mavutil

from config import (
    DEFAULT_LAT,
    DEFAULT_LON,
    DEFAULT_ZOOM,
    GPS_ENABLE_DELAY_SEC,
    MAP_MAX_ZOOM,
    MAP_TILE_SERVER,
    MAVLINK_CONNECTION_STRING,
    MAVLINK_HEARTBEAT_TIMEOUT,
    SITL_BOOT_WAIT_SEC,
    WINDOW_SIZE,
    WINDOW_TITLE,
)

from services.mavlink_receiver import MAVLinkPositionReceiver
from services.sitl_manager import SITLManager
from services.mission_controller import MissionController

from ui import cockpit_theme as theme
from ui.popups import CountdownProgressBarPopup
from ui.hud import GCSHUD
from ui.path_analysis_window import PathAnalysisWindow
from ui.control_panel_window import ControlPanelWindow
from ui.image_to_path_window import ImageToPathWindow
from ui.three_axis_path_window import ThreeAxisPathWindow
from ui.model3d_outline_window import Model3DOutlineWindow
from ui.map_download_window import MapDownloadWindow
from ui.waypoint_list_window import WaypointListWindow
from ui.mission_status_panel import MissionStatusPanel
from ui.mission_manager_window import MissionManagerWindow
from ui.mission_workflow_panel import MissionWorkflowPanel
from ui.drone_icon_factory import (
    DRONE_ICON_ASSET,
    DRONE_ICON_LINE,
    create_drone_icon_photoimage,
)

from utils.assets import load_image_icon
from path.path_analyzer import analyze_draw_path

try:
    from path.drawing_layer import DrawingLayer
except ImportError:
    from ui.drawing_layer import DrawingLayer

try:
    from controller.controller_select_window import ControllerSelectWindow
except Exception:
    ControllerSelectWindow = None

try:
    from controller.car_controll_window import CarControllerWindow
except Exception:
    CarControllerWindow = None

try:
    from controller.basic_drone_controll_window import BasicDroneControllerWindow
except Exception:
    BasicDroneControllerWindow = None


class ToastMessage(tk.Toplevel):
    """자동으로 사라지는 안내 메시지."""

    def __init__(self, parent, message: str, duration: int = 2500):
        super().__init__(parent)

        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=theme.BG_CARD)

        tk.Label(
            self,
            text=message,
            fg=theme.TEXT_MAIN,
            bg=theme.BG_CARD,
            font=("맑은 고딕", 11, "bold"),
            padx=20,
            pady=12,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        ).pack()

        self.update_idletasks()

        x = parent.winfo_rootx() + (parent.winfo_width() // 2) - (self.winfo_width() // 2)
        y = parent.winfo_rooty() + (parent.winfo_height() // 2) - (self.winfo_height() // 2)

        self.geometry(f"+{int(x)}+{int(y)}")
        self.after(duration, self.destroy)


class TakeoffDialog(tk.Toplevel):
    """이륙 고도 입력 팝업."""

    def __init__(self, parent, callback):
        super().__init__(parent)

        self.title("Takeoff Altitude")
        self.geometry("270x145")
        self.resizable(False, False)
        self.configure(bg=theme.BG_PANEL)

        self.parent = parent
        self.callback = callback

        self.transient(parent)
        self.grab_set()

        parent.update_idletasks()

        pos_x = parent.winfo_rootx() + (parent.winfo_width() // 2) - 135
        pos_y = parent.winfo_rooty() + (parent.winfo_height() // 2) - 72

        self.geometry(f"270x145+{pos_x}+{pos_y}")

        tk.Label(
            self,
            text="TAKEOFF ALTITUDE (m)",
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
        ).pack(pady=(14, 8))

        self.alt_entry = tk.Entry(
            self,
            justify="center",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            relief="solid",
            bd=1,
        )
        self.alt_entry.insert(0, "10")
        self.alt_entry.pack(pady=4)
        self.alt_entry.focus_set()

        btn_frame = tk.Frame(self, bg=theme.BG_PANEL)
        btn_frame.pack(pady=10)

        theme.make_filled_button(
            btn_frame,
            text="TAKEOFF",
            width=10,
            bg=theme.SUCCESS,
            command=self.on_ok,
        ).pack(side="left", padx=5)

        theme.make_neon_button(
            btn_frame,
            text="CANCEL",
            width=10,
            command=self.destroy,
        ).pack(side="left", padx=5)

    def on_ok(self):
        try:
            altitude = float(self.alt_entry.get())

            if altitude <= 0:
                raise ValueError

            self.callback(altitude)
            self.destroy()

        except ValueError:
            messagebox.showwarning("Input Error", "올바른 고도 숫자를 입력하세요.")


class GuidedMoveDialog(tk.Toplevel):
    """지도 클릭 이동 고도 입력 팝업."""

    def __init__(self, parent, callback, lat: float, lon: float):
        super().__init__(parent)

        self.title("Guided Move")
        self.geometry("320x170")
        self.resizable(False, False)
        self.configure(bg=theme.BG_PANEL)

        self.parent = parent
        self.callback = callback
        self.lat = lat
        self.lon = lon

        self.transient(parent)
        self.grab_set()

        tk.Label(
            self,
            text=f"TARGET\nLAT {lat:.6f}, LON {lon:.6f}",
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
        ).pack(pady=(12, 6))

        tk.Label(
            self,
            text="Move Altitude (m)",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            font=theme.FONT_LABEL,
        ).pack(pady=2)

        self.alt_entry = tk.Entry(
            self,
            justify="center",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            relief="solid",
            bd=1,
        )
        self.alt_entry.insert(0, "10")
        self.alt_entry.pack(pady=5)
        self.alt_entry.focus_set()

        btn_frame = tk.Frame(self, bg=theme.BG_PANEL)
        btn_frame.pack(pady=10)

        theme.make_filled_button(
            btn_frame,
            text="MOVE",
            width=10,
            bg=theme.INFO,
            command=self.on_ok,
        ).pack(side="left", padx=5)

        theme.make_neon_button(
            btn_frame,
            text="CANCEL",
            width=10,
            command=self.destroy,
        ).pack(side="left", padx=5)

        parent.update_idletasks()

        x = parent.winfo_rootx() + (parent.winfo_width() // 2) - 160
        y = parent.winfo_rooty() + (parent.winfo_height() // 2) - 85

        self.geometry(f"+{int(x)}+{int(y)}")

    def on_ok(self):
        try:
            alt = float(self.alt_entry.get())

            if alt <= 0:
                raise ValueError

            self.callback(self.lat, self.lon, alt)
            self.destroy()

        except ValueError:
            messagebox.showwarning("Input Error", "올바른 고도를 입력하세요.")


class GCSMap(tk.Tk):
    """MAVLink GCS 메인 윈도우."""

    def __init__(self):
        super().__init__()

        self.title(WINDOW_TITLE)
        self.geometry(WINDOW_SIZE)
        self.configure(bg=theme.BG_MAIN)

        # ------------------------------------------------------------
        # 기능 객체
        # ------------------------------------------------------------
        self.sitl = SITLManager()
        self.drone = None

        self.mav_queue = queue.Queue()
        self.receiver = MAVLinkPositionReceiver(self.mav_queue)

        self.mav_lock = threading.Lock()
        self.mission_controller = MissionController(self)

        # ------------------------------------------------------------
        # 지도 마커 / 경로
        # ------------------------------------------------------------
        self.drone_marker = None
        self.home_marker = None
        self.target_marker = None

        self.path_line = None
        self.preview_path_line = None

        self.editing_path_line = None
        self.editing_markers = []

        self.queued_path_line = None
        self.queued_markers = []

        self.active_path_line = None
        self.active_markers = []

        self.home_icon = None
        self.target_icon = None

        # 드론 아이콘 모드
        self.drone_icon_mode = tk.StringVar(value=DRONE_ICON_LINE)
        self.drone_icon_size = 86
        self.drone_rotated_icon = None
        self.last_drone_icon_yaw_bucket = None

        # ------------------------------------------------------------
        # 텔레메트리
        # ------------------------------------------------------------
        self.d_lat = DEFAULT_LAT
        self.d_lon = DEFAULT_LON
        self.d_alt = 0.0

        self.d_roll = 0.0
        self.d_pitch = 0.0
        self.d_yaw = 0.0

        self.d_speed = 0.0
        self.d_mode = "DISCONN"
        self.d_sats = 0

        self.d_bat_v = 0.0
        self.d_bat_p = 0

        self.d_is_armed = False
        self.is_ready_to_arm = False

        # ------------------------------------------------------------
        # 프로그램 상태
        # ------------------------------------------------------------
        self.running = True
        self.init_msg_sent = False
        self.gps_enable_time = None
        self.after_id = None
        self.disarm_time = None

        # ------------------------------------------------------------
        # Draw Path 상태
        # ------------------------------------------------------------
        self.drawing_layer = None
        self.path_analysis_window = None
        self.last_path_analysis = None

        # ------------------------------------------------------------
        # 팝업 / 컨트롤러 상태
        # ------------------------------------------------------------
        self.control_panel_window = None
        self.controller_select_window = None
        self.basic_drone_controller_window = None
        self.car_controller_window = None
        self.image_to_path_window = None
        self.three_axis_path_window = None
        self.model3d_outline_window = None
        self.map_download_window = None
        self.waypoint_list_window = None
        self.mission_manager_window = None

        self.arm_status_label = None
        self.draw_btn = None

        # ------------------------------------------------------------
        # RC 상태
        # ------------------------------------------------------------
        self.js_roll = 1500
        self.js_pitch = 1500
        self.js_throttle = 1500
        self.js_yaw = 1500

        self.joystick_visible = tk.BooleanVar(value=False)

        # ------------------------------------------------------------
        # 지도 중심 이동 옵션
        # ------------------------------------------------------------
        self.map_center_mode = tk.IntVar(value=1)
        self.last_center_mode = 1
        self.last_map_center_update_time = 0

        # ------------------------------------------------------------
        # FPS 컨트롤러 예정 상태
        # ------------------------------------------------------------
        self.fps_mode_enabled = False
        self.fps_mouse_sensitivity = 1.0
        self.fps_key_state = {
            "w": False,
            "a": False,
            "s": False,
            "d": False,
            "q": False,
            "e": False,
            "space": False,
            "shift": False,
        }

        # ------------------------------------------------------------
        # UI 생성
        # ------------------------------------------------------------
        self._build_status_bar()
        self._build_layout()
        self._build_header_bar()
        self._build_main_content()
        self._build_map()
        self._build_hud()
        self._build_mission_status_panel()
        self._build_map_bottom_connection_dock()
        self._build_control_panel_window()
        self._build_controller_select_window()
        self._register_shutdown_handlers()

        # ------------------------------------------------------------
        # 수신 루프
        # ------------------------------------------------------------
        self.receiver.start()
        self.update_drone_data()

    # ==================================================================
    # MissionController 호환 property
    # ==================================================================
    @property
    def mission_state(self):
        return self.mission_controller.mission_state

    @property
    def mission_dirty(self):
        return self.mission_controller.mission_dirty

    @property
    def last_saved_mission_path(self):
        return self.mission_controller.last_saved_mission_path

    @property
    def editing_mission(self):
        return self.mission_controller.editing_mission

    @property
    def queued_mission(self):
        return self.mission_controller.queued_mission

    @property
    def active_mission(self):
        return self.mission_controller.active_mission

    @property
    def guided_target(self):
        return self.mission_controller.guided_target

    @property
    def selected_editing_wp_index(self):
        return self.mission_controller.selected_editing_wp_index

    @property
    def wp_relocate_mode(self):
        return self.mission_controller.wp_relocate_mode

    # ==================================================================
    # UI 구성
    # ==================================================================
    def _build_status_bar(self) -> None:
        self.status_var = tk.StringVar(value="SYSTEM READY / LINK DISCONNECTED")

        self.status_bar = tk.Label(
            self,
            textvariable=self.status_var,
            bd=0,
            relief="flat",
            anchor="w",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=theme.FONT_LABEL_BOLD,
            padx=12,
            pady=5,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.status_bar.pack(side="bottom", fill="x")

    def _build_layout(self) -> None:
        self.root_frame = tk.Frame(self, bg=theme.BG_MAIN)
        self.root_frame.pack(fill="both", expand=True)

    def _build_header_bar(self) -> None:
        self.header_bar = tk.Frame(
            self.root_frame,
            bg=theme.BG_DARK,
            height=42,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.header_bar.pack(side="top", fill="x")
        self.header_bar.pack_propagate(False)

        title = tk.Label(
            self.header_bar,
            text="MAVLINK MISSION COCKPIT",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 18, "bold"),
            anchor="w",
        )
        title.pack(side="left", padx=14)

        self.header_state_var = tk.StringVar(value="LINK: DISCONNECTED   MODE: IDLE   GPS: -   BAT: -")

        self.header_state_label = tk.Label(
            self.header_bar,
            textvariable=self.header_state_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            font=theme.FONT_LABEL_BOLD,
            anchor="e",
        )
        self.header_state_label.pack(side="right", padx=14)

    def _build_main_content(self) -> None:
        self.content_frame = tk.Frame(self.root_frame, bg=theme.BG_MAIN)
        self.content_frame.pack(fill="both", expand=True, padx=6, pady=6)

        self.left_panel_container = tk.Frame(
            self.content_frame,
            bg=theme.BG_PANEL,
            width=260,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.left_panel_container.pack(side="left", fill="y", padx=(0, 6))
        self.left_panel_container.pack_propagate(False)

        self.center_container = tk.Frame(
            self.content_frame,
            bg=theme.BG_MAIN,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        self.center_container.pack(side="left", fill="both", expand=True)

        self.right_panel_container = tk.Frame(
            self.content_frame,
            bg=theme.BG_PANEL,
            width=330,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        self.right_panel_container.pack(side="right", fill="y", padx=(6, 0))
        self.right_panel_container.pack_propagate(False)

        # 기존 코드 호환용
        self.left_container = self.center_container
        self.right_panel = self.right_panel_container

        self.workflow_panel = MissionWorkflowPanel(self)
        self.workflow_panel.pack(fill="both", expand=True)

    def _build_map(self) -> None:
        self.map_widget = tkintermapview.TkinterMapView(
            self.center_container,
            width=1000,
            height=700,
            corner_radius=0,
        )
        self.map_widget.pack(fill="both", expand=True)
        self.map_widget.set_tile_server(MAP_TILE_SERVER, max_zoom=MAP_MAX_ZOOM)

        try:
            self.map_widget.configure(
                highlightbackground=theme.BORDER_NEON,
                highlightthickness=1,
                bd=0,
            )
        except Exception:
            pass

        def init_map():
            self.map_widget.set_position(DEFAULT_LAT, DEFAULT_LON)
            self.map_widget.set_zoom(DEFAULT_ZOOM)

        self.after(100, init_map)

        self.map_widget.add_left_click_map_command(self.on_map_left_click)

        self.drawing_layer = DrawingLayer(
            self,
            self.map_widget,
            status_callback=lambda text: self.status_var.set(text),
            hud_callback=self.update_draw_hud,
        )

    def _build_hud(self) -> None:
        """지도 하단 중앙에 HUD를 작게 배치한다.

        HUD와 버튼을 같은 큰 배경으로 묶지 않고,
        하단 중앙에 compact console 형태로 배치한다.
        """
        self.map_bottom_console = tk.Frame(
            self.map_widget,
            bg=theme.BG_DARK,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            bd=0,
        )
        self.map_bottom_console.place(
            relx=0.5,
            rely=1.0,
            y=-6,
            anchor="s",
        )

        # HUD 영역
        self.hud_frame = tk.Frame(
            self.map_bottom_console,
            bg=theme.BG_DARK,
            bd=0,
        )
        self.hud_frame.pack(
            side="top",
            fill="x",
            padx=6,
            pady=(4, 1),
        )

        self.hud = GCSHUD(self.hud_frame)
        self.hud.pack(
            side="top",
            fill="x",
        )

    def _build_mission_status_panel(self) -> None:
        title = tk.Label(
            self.right_panel_container,
            text="MISSION PLAN",
            bg=theme.BG_PANEL,
            fg=theme.ACCENT,
            font=("Consolas", 18, "bold"),
            anchor="w",
        )
        title.pack(fill="x", padx=12, pady=(12, 6))

        self.mission_status_panel = MissionStatusPanel(self.right_panel_container)
        self.mission_status_panel.pack(fill="x", padx=10, pady=(0, 10))

        self._build_right_quick_status()
        self.refresh_mission_status_panel()

    def _build_right_quick_status(self) -> None:
        self.telemetry_card = theme.make_card(self.right_panel_container)
        self.telemetry_card.pack(fill="x", padx=10, pady=(0, 10))

        tk.Label(
            self.telemetry_card,
            text="TELEMETRY",
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=theme.FONT_SUBTITLE,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 4))

        self.telemetry_var = tk.StringVar(value="MODE: DISCONN\nALT : 0.0 m\nSPD : 0.0 m/s\nGPS : 0 sats\nBAT : 0%")

        tk.Label(
            self.telemetry_card,
            textvariable=self.telemetry_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=theme.FONT_LABEL,
            anchor="w",
            justify="left",
        ).pack(fill="x", padx=10, pady=(0, 10))

        self.aircraft_card = theme.make_card(self.right_panel_container)
        self.aircraft_card.pack(fill="x", padx=10, pady=(0, 10))

        tk.Label(
            self.aircraft_card,
            text="AIRCRAFT",
            bg=theme.BG_CARD,
            fg=theme.ACCENT,
            font=theme.FONT_SUBTITLE,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(8, 4))

        self.aircraft_skin_var = tk.StringVar(value="SKIN: LINE")

        tk.Label(
            self.aircraft_card,
            textvariable=self.aircraft_skin_var,
            bg=theme.BG_CARD,
            fg=theme.TEXT_MAIN,
            font=theme.FONT_LABEL,
            anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 6))

        theme.make_neon_button(
            self.aircraft_card,
            text="Toggle Aircraft Skin",
            width=24,
            command=self.toggle_drone_icon_mode,
        ).pack(fill="x", padx=10, pady=(0, 10))

    def _build_map_bottom_connection_dock(self) -> None:
        """HUD 아래에 최소 버튼만 배치한다.

        남기는 버튼:
        - START LINK / STOP LINK
        - MANUAL

        제거:
        - LINK 라벨
        - ARM
        - TAKEOFF
        - SKIN
        """
        if not hasattr(self, "map_bottom_console") or self.map_bottom_console is None:
            self.map_bottom_console = tk.Frame(
                self.map_widget,
                bg=theme.BG_DARK,
                highlightbackground=theme.BORDER_NEON,
                highlightthickness=1,
                bd=0,
            )
            self.map_bottom_console.place(
                relx=0.5,
                rely=1.0,
                y=-6,
                anchor="s",
            )

        self.connection_dock = tk.Frame(
            self.map_bottom_console,
            bg=theme.BG_DARK,
            bd=0,
        )
        self.connection_dock.pack(
            side="top",
            fill="x",
            padx=6,
            pady=(1, 5),
        )

        self.start_btn = theme.make_filled_button(
            self.connection_dock,
            text="START LINK",
            width=18,
            bg=theme.ERROR,
            fg="white",
            command=self.toggle_sitl,
        )
        self.start_btn.pack(side="left", padx=(2, 4))

        self.manual_btn = theme.make_neon_button(
            self.connection_dock,
            text="MANUAL PANEL",
            width=16,
            command=self.open_control_panel,
        )
        self.manual_btn.pack(side="left", padx=(4, 2))

    def _build_control_panel_window(self) -> None:
        self.control_panel_window = ControlPanelWindow(self)

    def open_control_panel(self) -> None:
        if self.control_panel_window is None or not self.control_panel_window.winfo_exists():
            self.control_panel_window = ControlPanelWindow(self)

        self.control_panel_window.toggle()

    def _build_controller_select_window(self) -> None:
        if ControllerSelectWindow is not None:
            self.controller_select_window = ControllerSelectWindow(self)
        else:
            self.controller_select_window = None

    def open_controller_settings(self) -> None:
        if ControllerSelectWindow is None:
            messagebox.showwarning(
                "Controller Import Error",
                "controller/controller_select_window.py 안에 ControllerSelectWindow 클래스를 찾을 수 없습니다.",
            )
            return

        if self.controller_select_window is None or not self.controller_select_window.winfo_exists():
            self.controller_select_window = ControllerSelectWindow(self)

        self.controller_select_window.toggle()

    def open_basic_drone_controller(self) -> None:
        if BasicDroneControllerWindow is None:
            messagebox.showwarning(
                "Controller Import Error",
                "controller/basic_drone_controll_window.py 안에 BasicDroneControllerWindow 클래스를 찾을 수 없습니다.",
            )
            return

        if self.basic_drone_controller_window is None or not self.basic_drone_controller_window.winfo_exists():
            self.basic_drone_controller_window = BasicDroneControllerWindow(self)

        self.basic_drone_controller_window.toggle()

    def open_car_controller(self) -> None:
        if CarControllerWindow is None:
            messagebox.showwarning(
                "Controller Import Error",
                "controller/car_controll_window.py 안에 CarControllerWindow 클래스를 찾을 수 없습니다.",
            )
            return

        if self.car_controller_window is None or not self.car_controller_window.winfo_exists():
            self.car_controller_window = CarControllerWindow(self)

        self.car_controller_window.toggle()

    def open_image_to_path_window(self) -> None:
        if self.image_to_path_window is None or not self.image_to_path_window.winfo_exists():
            self.image_to_path_window = ImageToPathWindow(self)

        self.image_to_path_window.toggle()

    def open_three_axis_path_window(self) -> None:
        """3축 투영 기반 3D 경로 설계 창을 연다.

        XY / XZ / YZ 경로를 하나의 3D Waypoint Mission으로 결합하는
        ThreeAxisPathWindow를 단일 인스턴스로 관리한다.
        """
        if (
            self.three_axis_path_window is None
            or not self.three_axis_path_window.winfo_exists()
        ):
            self.three_axis_path_window = ThreeAxisPathWindow(self)

        self.three_axis_path_window.toggle()

    def open_model3d_outline_window(self) -> None:
        """3D 모델 외곽선 추출 창을 연다.

        모델에서 추출한 XY / XZ / YZ 외곽선은
        ThreeAxisPathWindow로 전달하여 참고선 또는 실제 경로로 사용한다.
        """
        if (
            self.model3d_outline_window is None
            or not self.model3d_outline_window.winfo_exists()
        ):
            self.model3d_outline_window = Model3DOutlineWindow(self)

        self.model3d_outline_window.toggle()

    def open_map_download_window(self) -> None:
        """지도 다운로드 창을 단일 인스턴스로 열거나 다시 표시한다.

        MapDownloadWindow는 현재 지도 중심 좌표와 화면 범위를 기본값으로
        사용하며, 중심 좌표 방식과 시작/종료 좌표 방식으로 다운로드 영역을
        설정할 수 있다.
        """
        if (
            self.map_download_window is None
            or not self.map_download_window.winfo_exists()
        ):
            self.map_download_window = MapDownloadWindow(self)

        self.map_download_window.toggle()

    def open_waypoint_list_window(self) -> None:
        if self.waypoint_list_window is None or not self.waypoint_list_window.winfo_exists():
            self.waypoint_list_window = WaypointListWindow(self)

        self.waypoint_list_window.toggle()

    def open_mission_manager_window(self) -> None:
        if self.mission_manager_window is None or not self.mission_manager_window.winfo_exists():
            self.mission_manager_window = MissionManagerWindow(self)

        self.mission_manager_window.toggle()

    def _register_shutdown_handlers(self) -> None:
        atexit.register(self.cleanup)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        sys.excepthook = self.handle_crash

    # ==================================================================
    # Mission UI Refresh
    # ==================================================================
    def refresh_mission_status_panel(self) -> None:
        if hasattr(self, "mission_status_panel") and self.mission_status_panel:
            self.mission_status_panel.refresh()

        if hasattr(self, "workflow_panel") and self.workflow_panel:
            self.workflow_panel.refresh()

        self._update_header_status()

    def _update_header_status(self) -> None:
        link_state = "CONNECTED" if self.drone else "DISCONNECTED"
        mission_state = getattr(self.mission_controller, "mission_state", "IDLE")

        gps_text = f"{self.d_sats} SATS"
        bat_text = f"{self.d_bat_p}%"

        self.header_state_var.set(
            f"LINK: {link_state}   MODE: {self.d_mode}   MISSION: {mission_state}   GPS: {gps_text}   BAT: {bat_text}"
        )

        if link_state == "CONNECTED":
            self.header_state_label.config(fg=theme.ACCENT)
        else:
            self.header_state_label.config(fg=theme.TEXT_MUTED)

    def _update_right_telemetry(self) -> None:
        self.telemetry_var.set(
            f"MODE: {self.d_mode}\n"
            f"ALT : {self.d_alt:.1f} m\n"
            f"SPD : {self.d_speed:.1f} m/s\n"
            f"GPS : {self.d_sats} sats\n"
            f"BAT : {self.d_bat_p}% / {self.d_bat_v:.1f}V"
        )

    # ==================================================================
    # Aircraft Icon Mode
    # ==================================================================
    def toggle_drone_icon_mode(self) -> None:
        current = self.drone_icon_mode.get()

        if current == DRONE_ICON_LINE:
            self.drone_icon_mode.set(DRONE_ICON_ASSET)
            self.aircraft_skin_var.set("SKIN: ASSET")
            self.status_var.set("Aircraft Skin: ASSET")
        else:
            self.drone_icon_mode.set(DRONE_ICON_LINE)
            self.aircraft_skin_var.set("SKIN: LINE")
            self.status_var.set("Aircraft Skin: LINE")

        self.last_drone_icon_yaw_bucket = None

        if self.drone_marker:
            try:
                self.drone_marker.delete()
            except Exception:
                pass
            self.drone_marker = None

    def _create_current_drone_icon(self):
        mode = self.drone_icon_mode.get()

        try:
            yaw_bucket = int(round(float(self.d_yaw) / 10.0) * 10)
        except Exception:
            yaw_bucket = 0

        self.last_drone_icon_yaw_bucket = yaw_bucket

        # ASSET 모드는 현재 기존 파일 대신 LINE fallback 사용.
        # 필요하면 asset_path를 넘겨서 흰 배경 제거 이미지 사용 가능.
        if mode == DRONE_ICON_ASSET:
            return create_drone_icon_photoimage(
                mode=DRONE_ICON_LINE,
                yaw_deg=yaw_bucket,
                size=self.drone_icon_size,
                line_color=theme.ACCENT,
            )

        return create_drone_icon_photoimage(
            mode=DRONE_ICON_LINE,
            yaw_deg=yaw_bucket,
            size=self.drone_icon_size,
            line_color=theme.ACCENT,
        )

    def _should_refresh_drone_icon(self) -> bool:
        try:
            yaw_bucket = int(round(float(self.d_yaw) / 10.0) * 10)
        except Exception:
            yaw_bucket = 0

        return yaw_bucket != self.last_drone_icon_yaw_bucket

    # ==================================================================
    # MissionController 연결
    # ==================================================================
    def create_editing_mission_from_geo_points(
        self,
        geo_points,
        source="DRAW",
        altitude=20.0,
        return_mode="NONE",
        image_points=None,
        meta=None,
    ) -> None:
        try:
            mission = self.mission_controller.create_editing_from_geo_points(
                geo_points=geo_points,
                source=source,
                altitude=altitude,
                return_mode=return_mode,
                image_points=image_points,
                meta=meta,
            )

            self.status_var.set(
                f"Editing Mission Created: {source} / WP {len(mission.get('waypoints', []))} / ALT {altitude}m"
            )

        except Exception as exc:
            self.status_var.set(f"Editing Mission 생성 실패: {exc}")
            messagebox.showerror("Mission Error", str(exc))

    def create_editing_mission_from_3d_points(
        self,
        geo_alt_points,
        source="THREE_AXIS",
        return_mode="NONE",
        meta=None,
        name=None,
        max_waypoints=60,
        projection_paths=None,
        local_points=None,
    ):
        """3차원 좌표 목록을 Editing Mission으로 생성한다.

        Args:
            geo_alt_points:
                [(latitude, longitude, altitude), ...] 형식의 경로.

            source:
                THREE_AXIS 또는 MODEL_3D 등의 입력 출처.

            projection_paths:
                설계에 사용한 XY / XZ / YZ 투영 경로.

            local_points:
                지도 좌표 변환 전 (east, north, up) 로컬 경로.

        Returns:
            생성된 Mission dict. 실패 시 None.
        """
        try:
            mission = self.mission_controller.create_editing_from_3d_points(
                geo_alt_points=geo_alt_points,
                source=source,
                return_mode=return_mode,
                meta=meta,
                name=name,
                max_waypoints=max_waypoints,
                projection_paths=projection_paths,
                local_points=local_points,
            )

            waypoint_count = len(mission.get("waypoints", []))
            min_altitude = float(mission.get("min_altitude_m", 0.0))
            max_altitude = float(mission.get("max_altitude_m", 0.0))

            self.status_var.set(
                f"3D Editing Mission Created: {source} / "
                f"WP {waypoint_count} / "
                f"ALT {min_altitude:.1f}~{max_altitude:.1f}m"
            )

            try:
                self.focus_map_to_geo_points(
                    [
                        (point[0], point[1])
                        for point in geo_alt_points
                    ]
                )
            except Exception as exc:
                print("[3D MISSION MAP FOCUS ERROR]", exc)

            return mission

        except Exception as exc:
            self.status_var.set(f"3D Editing Mission 생성 실패: {exc}")
            messagebox.showerror("3D Mission Error", str(exc))
            return None

    def save_editing_mission(self) -> None:
        try:
            file_path = self.mission_controller.save_editing()
            self.status_var.set(f"Mission Saved: {file_path}")
            messagebox.showinfo("Mission Save", f"Mission 저장 완료\n{file_path}")

        except Exception as exc:
            self.status_var.set(f"Mission 저장 실패: {exc}")
            messagebox.showerror("Mission Save Error", str(exc))

    def load_editing_mission(self, file_path: str) -> None:
        try:
            mission = self.mission_controller.load_editing(file_path)
            self.status_var.set(f"Mission Loaded: {mission.get('name', file_path)}")

        except Exception as exc:
            self.status_var.set(f"Mission 불러오기 실패: {exc}")
            messagebox.showerror("Mission Load Error", str(exc))

    def update_editing_waypoint(self, index: int, lat=None, lon=None, alt=None) -> None:
        try:
            self.mission_controller.update_waypoint(
                index=index,
                lat=lat,
                lon=lon,
                alt=alt,
            )
            self.status_var.set(f"WP{index} Updated")

        except Exception as exc:
            messagebox.showerror("Waypoint Update Error", str(exc))

    def delete_editing_waypoint(self, index: int) -> None:
        try:
            self.mission_controller.delete_waypoint(index)
            self.status_var.set(f"WP{index} Deleted")

        except Exception as exc:
            messagebox.showerror("Waypoint Delete Error", str(exc))

    def add_editing_waypoint_after(self, index: int, lat: float, lon: float, alt=None) -> None:
        try:
            self.mission_controller.add_waypoint_after(
                index=index,
                lat=lat,
                lon=lon,
                alt=alt,
            )
            self.status_var.set(f"WP{index + 1} Added")

        except Exception as exc:
            messagebox.showerror("Waypoint Add Error", str(exc))

    def move_editing_waypoint(self, index: int, direction: int) -> None:
        try:
            self.mission_controller.move_waypoint(
                index=index,
                direction=direction,
            )
            self.status_var.set("Waypoint Order Changed")

        except Exception as exc:
            messagebox.showerror("Waypoint Move Error", str(exc))

    def start_relocate_waypoint_on_map(self, index: int) -> None:
        if not self.editing_mission:
            messagebox.showinfo("Waypoint", "위치를 변경할 Editing Mission이 없습니다.")
            return

        self.mission_controller.selected_editing_wp_index = index
        self.mission_controller.wp_relocate_mode = True
        self.mission_controller.mission_state = "EDITING"

        self.refresh_mission_status_panel()
        self.status_var.set(f"WP{index} Relocate Mode: 지도에서 새 위치를 클릭하세요.")

    def finish_relocate_waypoint_on_map(self, lat: float, lon: float) -> None:
        if not self.wp_relocate_mode or not self.selected_editing_wp_index:
            return

        index = self.selected_editing_wp_index

        self.update_editing_waypoint(
            index=index,
            lat=lat,
            lon=lon,
            alt=None,
        )

        self.mission_controller.wp_relocate_mode = False
        self.status_var.set(f"WP{index} 위치가 지도 클릭 좌표로 변경되었습니다.")
        self.refresh_mission_status_panel()

    def queue_mission(self) -> None:
        try:
            mission = self.mission_controller.queue_mission()
            self.status_var.set(f"Mission Queued: {mission.get('name', '-')}")
            messagebox.showinfo("Mission Queue", "Editing Mission이 실행 대기 상태로 등록되었습니다.")

        except Exception as exc:
            self.status_var.set(f"Mission Queue 실패: {exc}")
            messagebox.showerror("Mission Queue Error", str(exc))

    def start_mission(self) -> None:
        try:
            mission = self.mission_controller.start_mission()
            self.status_var.set(f"Mission Started: {mission.get('name', '-')}")
            messagebox.showinfo(
                "Mission Start",
                "Mission 실행 시뮬레이션을 시작했습니다.\n현재 단계에서는 실제 MAVLink Mission Upload가 아니라 내부 상태 전환입니다.",
            )

        except Exception as exc:
            self.status_var.set(f"Mission Start 실패: {exc}")
            messagebox.showerror("Mission Start Error", str(exc))

    def stop_mission(self) -> None:
        try:
            self.mission_controller.stop_mission()
            self.status_var.set("Mission Stopped")
            messagebox.showinfo("Mission Stop", "Active Mission을 중지했습니다.")

        except Exception as exc:
            self.status_var.set(f"Mission Stop 실패: {exc}")
            messagebox.showerror("Mission Stop Error", str(exc))

    def clear_all_missions(self) -> None:
        try:
            self.clear_editing_mission_display()
            self.clear_queued_mission_display()
            self.clear_active_mission_display()

            self.mission_controller.clear_all_missions()

            if self.waypoint_list_window and self.waypoint_list_window.winfo_exists():
                self.waypoint_list_window.refresh()

            self.status_var.set("All Missions cleared.")

        except Exception as exc:
            self.status_var.set(f"Mission Clear 실패: {exc}")
            messagebox.showerror("Mission Clear Error", str(exc))

    # ==================================================================
    # Mission 지도 표시
    # ==================================================================
    def clear_editing_mission_display(self) -> None:
        if self.editing_path_line:
            try:
                self.editing_path_line.delete()
            except Exception:
                pass
            self.editing_path_line = None

        for marker in self.editing_markers:
            try:
                marker.delete()
            except Exception:
                pass

        self.editing_markers = []

    def show_editing_mission(self, mission=None, max_markers=16) -> None:
        """Editing Mission을 지도에 표시한다.

        - 경로선: 전체 geo_points 표시
        - 마커: START / END / 일부 WP만 표시
        """
        if mission is None:
            mission = self.mission_controller.editing_mission

        if not mission:
            return

        geo_points = mission.get("geo_points", [])

        if not geo_points or len(geo_points) < 2:
            return

        self.clear_editing_mission_display()

        try:
            self.editing_path_line = self.map_widget.set_path(
                geo_points,
                color=theme.WARNING,
                width=3,
            )
        except Exception as exc:
            print("[EDITING MISSION PATH DRAW ERROR]", exc)

        waypoints = mission.get("waypoints", [])

        if not waypoints:
            return

        altitude = mission.get("altitude_m", 20)
        selected_index = getattr(self.mission_controller, "selected_editing_wp_index", None)

        def add_marker(wp, text):
            marker_text = text

            if selected_index == wp.get("index"):
                marker_text += "\nSELECTED"

            marker = self.map_widget.set_marker(
                wp["lat"],
                wp["lon"],
                text=marker_text,
            )
            self.editing_markers.append(marker)

        # START / END는 무조건 표시
        add_marker(waypoints[0], f"START\nALT {altitude}m")

        # 중간 waypoint는 일부만 표시
        middle = waypoints[1:-1]

        if middle:
            if len(middle) > max_markers:
                step = max(1, len(middle) // max_markers)
                sampled = middle[::step]
            else:
                sampled = middle

            for waypoint in sampled:
                add_marker(waypoint, f"WP{waypoint.get('index')}")

        add_marker(waypoints[-1], f"END\nALT {altitude}m")

        self.refresh_mission_status_panel()

    def clear_queued_mission_display(self) -> None:
        if self.queued_path_line:
            try:
                self.queued_path_line.delete()
            except Exception:
                pass
            self.queued_path_line = None

        for marker in self.queued_markers:
            try:
                marker.delete()
            except Exception:
                pass

        self.queued_markers = []

    def show_queued_mission(self, mission=None, max_markers=20) -> None:
        if mission is None:
            mission = self.queued_mission

        if not mission:
            return

        geo_points = mission.get("geo_points", [])

        if not geo_points or len(geo_points) < 2:
            return

        self.clear_queued_mission_display()

        try:
            self.queued_path_line = self.map_widget.set_path(
                geo_points,
                color=theme.INFO,
                width=3,
            )
        except Exception as exc:
            print("[QUEUED MISSION PATH DRAW ERROR]", exc)

        waypoints = mission.get("waypoints", [])

        if not waypoints:
            return

        self.queued_markers.append(
            self.map_widget.set_marker(
                waypoints[0]["lat"],
                waypoints[0]["lon"],
                text="Q-START",
            )
        )

        self.queued_markers.append(
            self.map_widget.set_marker(
                waypoints[-1]["lat"],
                waypoints[-1]["lon"],
                text="Q-END",
            )
        )

    def clear_active_mission_display(self) -> None:
        if self.active_path_line:
            try:
                self.active_path_line.delete()
            except Exception:
                pass
            self.active_path_line = None

        for marker in self.active_markers:
            try:
                marker.delete()
            except Exception:
                pass

        self.active_markers = []

    def show_active_mission(self, mission=None, max_markers=20) -> None:
        if mission is None:
            mission = self.active_mission

        if not mission:
            return

        geo_points = mission.get("geo_points", [])

        if not geo_points or len(geo_points) < 2:
            return

        self.clear_active_mission_display()

        try:
            self.active_path_line = self.map_widget.set_path(
                geo_points,
                color=theme.SUCCESS,
                width=4,
            )
        except Exception as exc:
            print("[ACTIVE MISSION PATH DRAW ERROR]", exc)

        waypoints = mission.get("waypoints", [])

        if not waypoints:
            return

        self.active_markers.append(
            self.map_widget.set_marker(
                waypoints[0]["lat"],
                waypoints[0]["lon"],
                text="A-START",
            )
        )

        self.active_markers.append(
            self.map_widget.set_marker(
                waypoints[-1]["lat"],
                waypoints[-1]["lon"],
                text="A-END",
            )
        )

    # ==================================================================
    # Draw-to-Path 기능
    # ==================================================================
    def toggle_draw_mode(self) -> None:
        if not self.drawing_layer:
            return

        enabled = self.drawing_layer.toggle()

        if enabled:
            if self.draw_btn:
                self.draw_btn.config(text="Draw ON")

            self.mission_controller.mission_state = "DRAWING"
            self.status_var.set("Draw Mode ON: 지도 위에 Mission Path를 그리세요.")

        else:
            if self.draw_btn:
                self.draw_btn.config(text="Draw OFF")

            self.mission_controller.mission_state = "EDITING" if self.editing_mission else "IDLE"
            self.status_var.set("Draw Mode OFF")

        self.refresh_mission_status_panel()

    def clear_draw_canvas_only(self) -> None:
        """지도 위에 직접 그린 Draw Path stroke와 preview line만 지운다.

        MissionController의 editing_mission은 건드리지 않는다.
        Image-to-Path 결과를 지도에 올릴 때 기존 손그림만 제거하기 위해 사용한다.
        """
        if self.drawing_layer:
            try:
                self.drawing_layer.clear()
            except Exception as exc:
                print("[DRAW CANVAS CLEAR ERROR]", exc)

        self.last_path_analysis = None

        if self.preview_path_line:
            try:
                self.preview_path_line.delete()
            except Exception:
                pass
            self.preview_path_line = None

    def focus_map_to_geo_points(self, geo_points) -> None:
        """geo_points 중심으로 지도를 이동한다."""
        if not geo_points:
            return

        try:
            lats = [float(point[0]) for point in geo_points]
            lons = [float(point[1]) for point in geo_points]

            center_lat = (min(lats) + max(lats)) / 2.0
            center_lon = (min(lons) + max(lons)) / 2.0

            self.map_widget.set_position(center_lat, center_lon)

        except Exception as exc:
            print("[FOCUS MAP ERROR]", exc)

    def undo_draw_path(self) -> None:
        if not self.drawing_layer:
            return

        self.drawing_layer.undo()
        self.last_path_analysis = None

        if self.preview_path_line:
            try:
                self.preview_path_line.delete()
            except Exception:
                pass
            self.preview_path_line = None

        self.status_var.set("Last draw stroke removed.")

    def open_path_analysis_window(self) -> None:
        if self.path_analysis_window is None or not self.path_analysis_window.winfo_exists():
            self.path_analysis_window = PathAnalysisWindow(self)

        if self.last_path_analysis:
            self.path_analysis_window.update_analysis(self.last_path_analysis)
        else:
            self.path_analysis_window.show()

    def preview_draw_path(self) -> None:
        """Draw Path를 분석하여 Editing Mission으로 변환한다."""
        if not self.drawing_layer:
            return

        points = self.drawing_layer.get_all_points()

        if not points:
            self.status_var.set("분석할 Draw Path가 없습니다.")
            messagebox.showinfo("Path Analysis", "먼저 지도 위에 경로를 그려주세요.")
            return

        try:
            analysis = analyze_draw_path(
                self.map_widget,
                points,
                min_pixel_distance=30,
                max_waypoints=60,
            )

            self.last_path_analysis = analysis

            self.status_var.set(
                f"Mission Generated: "
                f"{analysis['raw_count']} → "
                f"{analysis['limited_count']} WPs, "
                f"{analysis['distance_m']:.1f}m"
            )

            if self.path_analysis_window is None or not self.path_analysis_window.winfo_exists():
                self.path_analysis_window = PathAnalysisWindow(self)

            self.path_analysis_window.update_analysis(analysis)

            if self.preview_path_line:
                try:
                    self.preview_path_line.delete()
                except Exception:
                    pass
                self.preview_path_line = None

            meta = {
                "distance_m": analysis.get("distance_m"),
                "raw_count": analysis.get("raw_count"),
                "simplified_count": analysis.get("simplified_count"),
                "limited_count": analysis.get("limited_count"),
                "waypoint_count": analysis.get("waypoint_count"),
                "bounds": analysis.get("bounds"),
                "min_pixel_distance": analysis.get("min_pixel_distance"),
                "max_waypoints": analysis.get("max_waypoints"),
            }

            self.create_editing_mission_from_geo_points(
                analysis["geo_points"],
                source="DRAW",
                altitude=20.0,
                return_mode="NONE",
                meta=meta,
            )

            print("[PATH ANALYSIS]")
            print("원본 점:", analysis["raw_count"])
            print("단순화 점:", analysis["simplified_count"])
            print("제한 후 점:", analysis["limited_count"])
            print("거리(m):", analysis["distance_m"])
            print("waypoints:", analysis["waypoint_count"])
            print("bounds:", analysis["bounds"])
            print("앞쪽 geo point 5개:", analysis["geo_points"][:5])

        except Exception as exc:
            self.mission_controller.mission_state = "ERROR"
            self.refresh_mission_status_panel()
            self.status_var.set(f"Path 분석 실패: {exc}")
            messagebox.showerror("Path Analysis Error", str(exc))

    def update_draw_hud(self, data: dict) -> None:
        draw_mode = data.get("draw_mode", False)
        stroke_count = data.get("stroke_count", 0)
        point_count = data.get("point_count", 0)

        if draw_mode:
            self.status_var.set(
                f"Draw Mode ON / strokes={stroke_count}, points={point_count}"
            )

    def is_draw_mode_on(self) -> bool:
        if not self.drawing_layer:
            return False

        for attr in ["draw_mode", "enabled", "is_enabled", "drawing_enabled"]:
            if hasattr(self.drawing_layer, attr):
                return bool(getattr(self.drawing_layer, attr))

        return False

    # ==================================================================
    # SITL / MAVLink 연결
    # ==================================================================
    def toggle_sitl(self) -> None:
        if self.sitl.proc is None:
            self.start_sitl_thread()
        else:
            self.stop_sitl_action()

    def start_sitl_thread(self) -> None:
        threading.Thread(target=self.start_sitl, daemon=True).start()

    def start_sitl(self) -> None:
        if self.sitl.proc:
            return

        self.after(0, lambda: self.config(cursor="watch"))
        self.after(0, lambda: self.map_widget.config(cursor="watch"))
        self.after(0, lambda: self.right_panel.config(cursor="watch"))
        self.after(0, lambda: self.start_btn.config(state="disabled"))
        self.after(0, lambda: self.status_var.set("SITL process starting..."))
        self.after(0, self._delete_home_marker)

        try:
            lat = float(self.lat_entry.get()) if hasattr(self, "lat_entry") else DEFAULT_LAT
            lon = float(self.lon_entry.get()) if hasattr(self, "lon_entry") else DEFAULT_LON
        except ValueError:
            lat = DEFAULT_LAT
            lon = DEFAULT_LON

        if not self.sitl.start(lat, lon):
            self.after(0, lambda: self.config(cursor=""))
            self.after(0, lambda: self.map_widget.config(cursor=""))
            self.after(0, lambda: self.right_panel.config(cursor=""))
            self.after(0, lambda: self.start_btn.config(state="normal"))
            return

        self.after(0, lambda: self.status_var.set(f"SITL booting... ({SITL_BOOT_WAIT_SEC}s)"))

        time.sleep(SITL_BOOT_WAIT_SEC / 2)
        print("[INFO] Waiting SITL boot...")
        time.sleep(SITL_BOOT_WAIT_SEC / 2)

        self.after(0, lambda: self.status_var.set("MAVLink heartbeat waiting..."))

        try:
            self.drone = mavutil.mavlink_connection(MAVLINK_CONNECTION_STRING)
            self.drone.wait_heartbeat(timeout=MAVLINK_HEARTBEAT_TIMEOUT)

            self.receiver.set_drone(self.drone)

            self.after(1000, lambda: self.status_var.set("MAVLink connected. Home setting..."))
            print("[MAVLink] Connected")

            self.after(
                0,
                lambda: self.start_btn.config(
                    text="STOP LINK",
                    bg=theme.ERROR,
                    fg="white",
                    state="normal",
                ),
            )

        except Exception as exc:
            self.after(0, lambda exc=exc: self.status_var.set(f"Connection failed: {exc}"))
            self.after(0, lambda: self.start_btn.config(state="normal"))
            self.after(0, lambda: self.config(cursor=""))
            self.after(0, lambda: self.map_widget.config(cursor=""))
            self.after(0, lambda: self.right_panel.config(cursor=""))
            return

        self.after(0, lambda: self.config(cursor=""))
        self.after(0, lambda: self.map_widget.config(cursor=""))
        self.after(0, lambda: self.right_panel.config(cursor=""))

        time.sleep(2)

        self.after(10, lambda: self.status_var.set("Map home position setting..."))
        self.after(0, lambda: self._set_home_position(lat, lon))

        self._request_all_data_streams()

        self.after(0, lambda: self.status_var.set("SYSTEM READY / GPS initializing..."))

        self.gps_enable_time = time.time() + GPS_ENABLE_DELAY_SEC

        self.after(
            0,
            lambda: CountdownProgressBarPopup(
                self,
                GPS_ENABLE_DELAY_SEC,
                self.gps_enable_time,
                "GPS 초기화...",
            ),
        )

    def _delete_home_marker(self) -> None:
        if self.home_marker:
            self.home_marker.delete()
            self.home_marker = None

    def _set_home_position(self, lat: float, lon: float) -> None:
        self.map_widget.set_position(lat, lon)

        self.home_icon = load_image_icon("home.png", (60, 60))

        if self.home_icon:
            self.home_marker = self.map_widget.set_marker(
                lat,
                lon,
                text="HOME",
                icon=self.home_icon,
            )
        else:
            self.home_marker = self.map_widget.set_marker(
                lat,
                lon,
                text="HOME",
            )

    def _request_all_data_streams(self) -> None:
        if not self.drone:
            return

        with self.mav_lock:
            for stream_id, rate in [
                (mavutil.mavlink.MAV_DATA_STREAM_ALL, 10),
                (mavutil.mavlink.MAV_DATA_STREAM_EXTRA1, 20),
                (mavutil.mavlink.MAV_DATA_STREAM_EXTRA2, 10),
                (mavutil.mavlink.MAV_DATA_STREAM_POSITION, 10),
                (mavutil.mavlink.MAV_DATA_STREAM_EXTENDED_STATUS, 2),
            ]:
                self.drone.mav.request_data_stream_send(
                    self.drone.target_system,
                    self.drone.target_component,
                    stream_id,
                    rate,
                    1,
                )

    def stop_sitl_action(self) -> None:
        if self.drone:
            try:
                self.send_rc_neutral()
                self.drone.close()
            except Exception:
                pass

            self.drone = None

        self.sitl.stop()

        for attr in ["drone_marker", "home_marker", "target_marker"]:
            marker = getattr(self, attr, None)

            if marker:
                try:
                    marker.delete()
                except Exception:
                    pass

                setattr(self, attr, None)

        for attr in ["path_line", "preview_path_line"]:
            line = getattr(self, attr, None)

            if line:
                try:
                    line.delete()
                except Exception:
                    pass

                setattr(self, attr, None)

        self.mission_controller.clear_guided_target()

        self.init_msg_sent = False
        self.gps_enable_time = None

        self.d_roll = 0.0
        self.d_pitch = 0.0
        self.d_alt = 0.0
        self.d_speed = 0.0
        self.d_mode = "DISCONN"
        self.d_sats = 0
        self.d_bat_v = 0.0
        self.d_bat_p = 0
        self.d_is_armed = False
        self.is_ready_to_arm = False

        self.js_roll = 1500
        self.js_pitch = 1500
        self.js_throttle = 1500
        self.js_yaw = 1500

        self._update_hud_display()
        self._update_right_telemetry()
        self._update_header_status()

        if self.arm_status_label:
            self.arm_status_label.config(
                text="상태: 연결 대기중",
                fg=theme.TEXT_MAIN,
            )

        self.start_btn.config(
            text="START LINK",
            bg=theme.ERROR,
            fg="white",
            state="normal",
        )

        self.config(cursor="")
        self.map_widget.config(cursor="")
        self.right_panel.config(cursor="")

        self.status_var.set("SITL stopped. LINK DISCONNECTED.")

    # ==================================================================
    # 비행 모드 / 명령
    # ==================================================================
    def set_drone_mode(self, mode_name: str) -> None:
        if not self.drone:
            messagebox.showwarning("Link Error", "드론이 연결되지 않았습니다.")
            return

        with self.mav_lock:
            try:
                self.drone.set_mode(mode_name.upper())
                self.status_var.set(f"Mode command sent: {mode_name}")
                print(f"[명령] 비행 모드 변경 시도: {mode_name}")

            except Exception as exc:
                print(f"[Mode Error: {exc}]")
                self.status_var.set(f"Mode change failed: {exc}")

    def cmd_arm(self) -> None:
        if not self.drone:
            messagebox.showwarning("Link Error", "드론이 연결되지 않았습니다.")
            return

        allowed_modes = ["STABILIZE", "LOITER", "GUIDED", "ALT_HOLD"]
        current_mode = self.d_mode.strip().upper()

        if current_mode not in allowed_modes:
            messagebox.showwarning(
                "ARM Blocked",
                f"현재 {current_mode} 모드에서는 시동을 걸 수 없습니다.\n"
                "STABILIZE, LOITER, GUIDED 등으로 모드를 변경해 주세요.",
            )
            return

        with self.mav_lock:
            self.drone.mav.command_long_send(
                self.drone.target_system,
                self.drone.target_component,
                mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
                0,
                1,
                0,
                0,
                0,
                0,
                0,
                0,
            )

        print(f"[명령] {current_mode} 모드에서 ARM 명령 전송")
        self.status_var.set("ARM command sent")

    def cmd_disarm(self) -> None:
        if not self.drone:
            messagebox.showwarning("Link Error", "드론이 연결되지 않았습니다.")
            return

        with self.mav_lock:
            self.drone.mav.command_long_send(
                self.drone.target_system,
                self.drone.target_component,
                mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
            )

        print("[명령] DISARM 명령 전송")
        self.status_var.set("DISARM command sent")

    def cmd_takeoff_popup(self) -> None:
        if not self.drone:
            messagebox.showwarning("Link Error", "드론이 연결되지 않았습니다.")
            return

        TakeoffDialog(self, self.send_takeoff_cmd)

    def send_takeoff_cmd(self, altitude: float) -> None:
        if not self.drone:
            return

        if self.d_mode.strip().upper() != "GUIDED":
            ToastMessage(self, "GUIDED 모드로 변경하였습니다.", duration=3000)
            self.set_drone_mode("GUIDED")
            time.sleep(0.5)

        with self.mav_lock:
            self.drone.mav.command_long_send(
                self.drone.target_system,
                self.drone.target_component,
                mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                altitude,
            )

        self.status_var.set(f"TAKEOFF command sent: {altitude}m")
        print(f"[명령] TAKEOFF 명령 전송: {altitude}m")

    def cmd_battery_reset(self) -> None:
        if not self.drone:
            messagebox.showwarning("Link Error", "드론이 연결되지 않았습니다.")
            return

        if self.d_is_armed:
            confirm = messagebox.askyesno(
                "Battery Reset Warning",
                "현재 드론이 ARM 상태입니다.\n\n"
                "비행 중 배터리를 100%로 강제 초기화하시겠습니까?",
            )
        else:
            confirm = messagebox.askyesno(
                "Battery Reset",
                "배터리 소모량을 리셋하고 100%로 다시 채우시겠습니까?",
            )

        if not confirm:
            return

        with self.mav_lock:
            try:
                self.drone.mav.command_long_send(
                    self.drone.target_system,
                    self.drone.target_component,
                    mavutil.mavlink.MAV_CMD_BATTERY_RESET,
                    0,
                    1,
                    100,
                    0,
                    0,
                    0,
                    0,
                    0,
                )

                self.status_var.set("Battery reset command sent")
                print("[명령] 배터리 초기화 명령 전송")

            except Exception as exc:
                print(f"[명령 에러] 배터리 초기화 실패: {exc}")

    # ==================================================================
    # 지도 클릭 GUIDED 이동 / WP 위치 변경
    # ==================================================================
    def on_map_left_click(self, coords) -> None:
        if self.is_draw_mode_on():
            return

        if self.wp_relocate_mode:
            lat, lon = coords
            self.finish_relocate_waypoint_on_map(lat, lon)
            return

        if self.drone is None or self.sitl.proc is None:
            return

        if not self.d_is_armed:
            messagebox.showinfo("Guide", "드론 ARM 상태에서만 이동이 가능합니다.")
            return

        lat, lon = coords

        if self.target_marker:
            self.target_marker.delete()

        self.target_icon = load_image_icon("target.png", (45, 45))

        if self.target_icon:
            self.target_marker = self.map_widget.set_marker(
                lat,
                lon,
                text="TARGET",
                icon=self.target_icon,
            )
        else:
            self.target_marker = self.map_widget.set_marker(
                lat,
                lon,
                text="TARGET",
            )

        self.mission_controller.set_guided_target(lat, lon, alt=None)
        GuidedMoveDialog(self, self.send_guided_move_cmd, lat, lon)

    def send_guided_move_cmd(self, lat: float, lon: float, alt: float) -> None:
        if not self.drone:
            return

        if self.d_alt < 0.5:
            messagebox.showwarning("Blocked", "드론이 지상에 있습니다. 이륙 후 이동하세요.")
            return

        self.mission_controller.set_guided_target(lat, lon, alt=alt)

        if self.d_mode.strip().upper() != "GUIDED":
            self.set_drone_mode("GUIDED")

            self.after(500, lambda: self.execute_position_target(lat, lon, alt))

            ToastMessage(
                self,
                "GUIDED 모드로 변경합니다.\nGUIDED 모드에서만 이동이 가능합니다.",
                duration=3000,
            )
            self.status_var.set("GUIDED mode switching...")
            return

        self.execute_position_target(lat, lon, alt)

    def execute_position_target(self, lat: float, lon: float, alt: float) -> None:
        if not self.drone:
            return

        with self.mav_lock:
            try:
                self.drone.mav.set_position_target_global_int_send(
                    0,
                    self.drone.target_system,
                    self.drone.target_component,
                    mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                    0b110111111000,
                    int(lat * 1e7),
                    int(lon * 1e7),
                    alt,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                )

                self.status_var.set("GUIDED target command sent")

            except Exception as exc:
                self.status_var.set("GUIDED move command error")
                print(f"[드론 이동 에러] {exc}")

    # ==================================================================
    # 지도 중심 이동 옵션
    # ==================================================================
    def on_center_mode_change(self) -> None:
        center_current_mode = self.map_center_mode.get()

        if center_current_mode == 2 and self.last_center_mode == 2:
            self.map_center_mode.set(0)
            center_current_mode = 0

        if center_current_mode == 0:
            self.status_var.set("지도 자동 이동이 비활성화되었습니다.")

        elif center_current_mode == 1:
            try:
                lat = DEFAULT_LAT
                lon = DEFAULT_LON

                if hasattr(self, "lat_entry"):
                    lat = float(self.lat_entry.get())

                if hasattr(self, "lon_entry"):
                    lon = float(self.lon_entry.get())

                self.map_widget.set_position(lat, lon)
                self.status_var.set("지도를 홈 마커 중심으로 정렬했습니다.")
            except Exception:
                pass

        elif center_current_mode == 2:
            if self.gps_enable_time and time.time() > self.gps_enable_time:
                self.map_widget.set_position(self.d_lat, self.d_lon)
                self.status_var.set("실시간 드론 추적 중앙 고정이 활성화되었습니다.")

        self.last_center_mode = center_current_mode

    # ==================================================================
    # RC Override
    # ==================================================================
    def send_rc_override(self, roll=1500, pitch=1500, throttle=1500, yaw=1500) -> None:
        if not self.drone:
            return

        with self.mav_lock:
            try:
                self.drone.mav.rc_channels_override_send(
                    self.drone.target_system,
                    self.drone.target_component,
                    int(roll),
                    int(pitch),
                    int(throttle),
                    int(yaw),
                    0,
                    0,
                    0,
                    0,
                )
            except Exception as exc:
                print("[RC OVERRIDE SEND ERROR]", exc)

    def send_rc_neutral(self) -> None:
        if not self.drone:
            return

        with self.mav_lock:
            try:
                self.drone.mav.rc_channels_override_send(
                    self.drone.target_system,
                    self.drone.target_component,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                )
            except Exception:
                pass

    # ==================================================================
    # 지도 / HUD 갱신
    # ==================================================================
    def update_drone_data(self) -> None:
        if not self.running or not self.winfo_exists():
            return

        has_position_update = False

        while not self.mav_queue.empty():
            data = self.mav_queue.get()

            if isinstance(data, tuple) and len(data) == 2:
                self.d_lat, self.d_lon = data
                has_position_update = True
                continue

            if not isinstance(data, dict):
                continue

            msg_type = data.get("type")

            if msg_type == "GLOBAL_POSITION_INT":
                self.d_lat = data.get("lat", self.d_lat)
                self.d_lon = data.get("lon", self.d_lon)
                self.d_alt = data.get("alt", self.d_alt)
                has_position_update = True

            elif msg_type == "ATTITUDE":
                self.d_roll = data.get("roll", self.d_roll)
                self.d_pitch = data.get("pitch", self.d_pitch)
                self.d_yaw = data.get("yaw", self.d_yaw)

            elif msg_type == "VFR_HUD":
                self.d_speed = data.get("speed", self.d_speed)

                if "heading" in data:
                    self.d_yaw = data["heading"]

            elif msg_type == "GPS_RAW_INT":
                self.d_sats = data.get("sats", self.d_sats)

            elif msg_type == "SYS_STATUS":
                self.d_bat_v = data.get("bat_v", self.d_bat_v)
                self.d_bat_p = data.get("bat_p", self.d_bat_p)

                if data.get("is_ready_to_arm") is not None:
                    self.is_ready_to_arm = data.get("is_ready_to_arm")

            elif msg_type == "HEARTBEAT":
                self.d_mode = data.get("mode", self.d_mode)
                self.d_is_armed = data.get("is_armed", self.d_is_armed)

            elif msg_type == "STATUSTEXT":
                text = data.get("text", "")

                if "Arming checks passed" in text:
                    self.is_ready_to_arm = True
                    self.status_var.set("시동 준비 완료 (PreArm Passed)")

        self._update_hud_display()
        self._update_arm_status_label()
        self._update_right_telemetry()
        self._update_header_status()

        if self.gps_enable_time and time.time() < self.gps_enable_time:
            self.after_id = self.after(100, self.update_drone_data)
            return

        if has_position_update:
            if not self.init_msg_sent:
                self.init_msg_sent = True
                self.after(5000, lambda: self.status_var.set("LIVE TELEMETRY RECEIVING"))

            self._update_drone_marker(self.d_lat, self.d_lon)

        self.after_id = self.after(50, self.update_drone_data)

    def _update_hud_display(self) -> None:
        if not hasattr(self, "hud") or self.hud is None:
            return

        self.hud.update_hud(
            roll=self.d_roll,
            pitch=self.d_pitch,
            alt=self.d_alt,
            speed=self.d_speed,
            mode=self.d_mode,
            sats=self.d_sats,
            bat_v=self.d_bat_v,
            bat_p=self.d_bat_p,
            is_armed=self.d_is_armed,
            yaw=self.d_yaw,
        )

    def _update_arm_status_label(self) -> None:
        armable_modes = ["STABILIZE", "LOITER", "GUIDED", "ALT_HOLD", "POSHOLD"]
        current_mode = self.d_mode.strip().upper()

        if not self.drone:
            arm_text = "상태: 연결 대기중"
            arm_color = theme.TEXT_MAIN

        elif self.d_is_armed:
            arm_text = "상태: ARMED"
            arm_color = theme.SUCCESS

        else:
            if current_mode not in armable_modes:
                arm_text = f"상태: 시동 불가 ({current_mode})"
                arm_color = theme.TEXT_MUTED
            elif not self.is_ready_to_arm:
                arm_text = "상태: PreArm 점검 중..."
                arm_color = theme.ORANGE
            else:
                arm_text = "상태: READY"
                arm_color = theme.INFO

        if self.arm_status_label:
            self.arm_status_label.config(
                text=arm_text,
                fg=arm_color,
                font=("맑은 고딕", 11, "bold"),
            )

    def _update_drone_marker(self, lat: float, lon: float) -> None:
        if self.drone_marker is None:
            try:
                self.drone_rotated_icon = self._create_current_drone_icon()

                self.drone_marker = self.map_widget.set_marker(
                    lat,
                    lon,
                    icon=self.drone_rotated_icon,
                    text="",
                )

            except Exception as exc:
                print("[DRONE ICON ERROR]", exc)
                self.drone_marker = self.map_widget.set_marker(
                    lat,
                    lon,
                    text="Drone",
                )

            self.map_widget.set_position(lat, lon)

        else:
            try:
                self.drone_marker.set_position(lat, lon)

                if self._should_refresh_drone_icon():
                    self.drone_rotated_icon = self._create_current_drone_icon()

                    try:
                        self.drone_marker.change_icon(self.drone_rotated_icon)
                    except Exception:
                        try:
                            self.drone_marker.delete()
                        except Exception:
                            pass

                        self.drone_marker = self.map_widget.set_marker(
                            lat,
                            lon,
                            icon=self.drone_rotated_icon,
                            text="",
                        )

            except Exception as exc:
                print("[MARKER ERROR]", exc)

        if self.target_marker:
            t_pos = self.target_marker.position

            if self.path_line:
                self.path_line.set_position_list([(self.d_lat, self.d_lon), t_pos])
            else:
                self.path_line = self.map_widget.set_path(
                    [(self.d_lat, self.d_lon), t_pos],
                    color=theme.PURPLE,
                    width=2,
                )

        elif self.path_line:
            self.path_line.delete()
            self.path_line = None

        if self.map_center_mode.get() == 2:
            now = time.time()

            if now - self.last_map_center_update_time > 10:
                self.map_widget.set_position(self.d_lat, self.d_lon)
                self.last_map_center_update_time = now

        if not self.d_is_armed:
            if self.target_marker or self.path_line:
                if self.disarm_time is None:
                    self.disarm_time = time.time()

                elif time.time() - self.disarm_time > 2.0:
                    if self.target_marker:
                        self.target_marker.delete()
                        self.target_marker = None

                    if self.path_line:
                        self.path_line.delete()
                        self.path_line = None

                    self.mission_controller.clear_guided_target()
                    self.disarm_time = None
                    self.status_var.set("DISARM detected. Target marker and path cleared.")

                    ToastMessage(
                        self,
                        "착륙 후 시동 해제가 감지되어 목적지 마커와 이동선을 정리했습니다.",
                        duration=3000,
                    )

        else:
            self.disarm_time = None

    # ==================================================================
    # 종료 처리
    # ==================================================================
    def cleanup(self) -> None:
        print("[EXIT] cleanup SITL")

        try:
            self.sitl.stop()
        except Exception:
            pass

    def on_close(self) -> None:
        print("[INFO] closing...")
        self.running = False

        try:
            if self.after_id:
                self.after_cancel(self.after_id)
                self.after_id = None
        except Exception as exc:
            print("[after_cancel ERROR]", exc)

        try:
            self.receiver.stop()
        except Exception as exc:
            print("[RECEIVER STOP ERROR]", exc)

        try:
            if self.drone:
                self.send_rc_neutral()
                self.drone.close()
                self.drone = None
        except Exception as exc:
            print("[DRONE CLOSE ERROR]", exc)

        for clear_func in [
            self.clear_editing_mission_display,
            self.clear_queued_mission_display,
            self.clear_active_mission_display,
        ]:
            try:
                clear_func()
            except Exception:
                pass

        try:
            if self.preview_path_line:
                self.preview_path_line.delete()
                self.preview_path_line = None
        except Exception:
            pass

        try:
            self.cleanup()
        except Exception as exc:
            print("[CLEANUP ERROR]", exc)

        for win in [
            self.control_panel_window,
            self.controller_select_window,
            self.basic_drone_controller_window,
            self.car_controller_window,
            self.image_to_path_window,
            self.three_axis_path_window,
            self.model3d_outline_window,
            self.map_download_window,
            self.waypoint_list_window,
            self.mission_manager_window,
            self.path_analysis_window,
        ]:
            try:
                if win and win.winfo_exists():
                    win.destroy()
            except Exception:
                pass

        try:
            if self.map_widget:
                self.map_widget.set_tile_server("", max_zoom=1)

                if hasattr(self.map_widget, "canvas") and self.map_widget.canvas:
                    self.map_widget.canvas.delete("all")

                self.map_widget.delete_all_marker()
                self.map_widget.destroy()
                self.map_widget = None

        except Exception as exc:
            print("[MAP DESTROY ERROR]", exc)

        try:
            self.destroy()
            print("[INFO] Closed successfully without errors.")
        except Exception:
            pass

        os._exit(0)

    def handle_crash(self, exc_type, exc_value, exc_traceback) -> None:
        print("[FATAL ERROR]")
        traceback.print_exception(exc_type, exc_value, exc_traceback)
        self.cleanup()
        sys.exit(1)