import queue
import threading
import time
from typing import Optional

from pymavlink import mavutil


class MAVLinkPositionReceiver:
    """
    MAVLink 텔레메트리 수신 스레드.

    수신 메시지:
    - HEARTBEAT: 모드, ARM 상태
    - GLOBAL_POSITION_INT: 위도, 경도, 상대고도
    - ATTITUDE: Roll, Pitch, Yaw
    - VFR_HUD: 속도, Heading
    - GPS_RAW_INT: 위성 수
    - SYS_STATUS: 배터리, 센서 상태
    - STATUSTEXT: PreArm / 상태 메시지

    Mission Upload 중에는 pause()로 잠시 수신을 멈춘다.
    그래야 MISSION_REQUEST_INT / MISSION_ACK를 mission_service가 정상적으로 받을 수 있다.
    """

    def __init__(self, data_queue: queue.Queue):
        self.data_queue = data_queue
        self.running = False
        self.paused = False
        self.drone = None
        self.thread: Optional[threading.Thread] = None

        self.last_msg_time = 0.0
        self.last_heartbeat_print_time = 0.0

    def set_drone(self, drone) -> None:
        self.drone = drone
        print("[MAVLinkReceiver] drone object set")

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return

        self.running = True
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()
        print("[MAVLinkReceiver] receiver thread started")

    def stop(self) -> None:
        self.running = False

        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=0.5)

    def pause(self) -> None:
        self.paused = True
        print("[MAVLinkReceiver] paused")

    def resume(self) -> None:
        self.paused = False
        print("[MAVLinkReceiver] resumed")

    def _loop(self) -> None:
        while self.running:
            if self.paused:
                time.sleep(0.05)
                continue

            if not self.drone:
                time.sleep(0.1)
                continue

            try:
                msg = self.drone.recv_match(blocking=True, timeout=0.2)

                if msg is None:
                    continue

                self.last_msg_time = time.time()

                msg_type = msg.get_type()
                data = {"type": msg_type}

                if msg_type == "GLOBAL_POSITION_INT":
                    data.update(
                        lat=msg.lat / 1e7,
                        lon=msg.lon / 1e7,
                        alt=msg.relative_alt / 1000.0,
                    )

                elif msg_type == "ATTITUDE":
                    data.update(
                        roll=math_degrees(msg.roll),
                        pitch=math_degrees(msg.pitch),
                        yaw=math_degrees(msg.yaw),
                    )

                elif msg_type == "VFR_HUD":
                    data.update(
                        speed=msg.groundspeed,
                        heading=msg.heading,
                    )

                elif msg_type == "GPS_RAW_INT":
                    data.update(
                        sats=msg.satellites_visible,
                    )

                elif msg_type == "SYS_STATUS":
                    bat_v = 0.0
                    bat_p = 0

                    if msg.voltage_battery not in (-1, 65535):
                        bat_v = msg.voltage_battery / 1000.0

                    if msg.battery_remaining != -1:
                        bat_p = msg.battery_remaining

                    is_ready_to_arm = False
                    try:
                        is_ready_to_arm = (
                            msg.onboard_control_sensors_health
                            & msg.onboard_control_sensors_enabled
                        ) == msg.onboard_control_sensors_enabled
                    except Exception:
                        pass

                    data.update(
                        bat_v=bat_v,
                        bat_p=bat_p,
                        is_ready_to_arm=is_ready_to_arm,
                    )

                elif msg_type == "HEARTBEAT":
                    try:
                        mode = mavutil.mode_string_v10(msg)
                    except Exception:
                        mode = "UNKNOWN"

                    is_armed = bool(
                        msg.base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                    )

                    data.update(
                        mode=mode,
                        is_armed=is_armed,
                    )

                    now = time.time()
                    if now - self.last_heartbeat_print_time > 3.0:
                        print(f"[HEARTBEAT] mode={mode}, armed={is_armed}")
                        self.last_heartbeat_print_time = now

                elif msg_type == "STATUSTEXT":
                    text = getattr(msg, "text", "")
                    data.update(text=text)

                    if text:
                        print(f"[STATUSTEXT] {text}")

                else:
                    continue

                # 중요: main_window.py의 update_drone_data()로 전달
                self.data_queue.put(data)

            except OSError:
                print("[MAVLinkReceiver] socket closed")
                break

            except Exception as exc:
                print("[MAVLinkReceiver ERROR]", exc)
                time.sleep(0.1)


def math_degrees(rad):
    return rad * 57.29577951308232