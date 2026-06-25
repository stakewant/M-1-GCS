"""Mission Service.

GCS 내부 Mission 데이터를 MAVLink Mission으로 변환하고,
SITL 또는 Flight Controller에 업로드하기 위한 서비스 모듈.

지원 기능:
- GCS mission dict 검증
- waypoints -> MAVLink mission item dict 변환
- Dry Run Upload
- 실제 MAVLink Mission Upload
- 업로드된 Mission Start 명령 전송
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from pymavlink import mavutil

from path.mission_validator import validate_mission


@dataclass
class MissionUploadResult:
    """Mission Upload 결과."""

    success: bool
    message: str
    uploaded_count: int = 0
    requested_count: int = 0
    ack_type: Optional[int] = None
    dry_run: bool = False
    items: Optional[List[Dict[str, Any]]] = None


class MissionUploadError(Exception):
    """Mission Upload 중 발생한 오류."""

    pass


class _NullLock:
    """mav_lock이 없을 때 with 문 호환용."""

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False


def _get_waypoints(mission: Dict[str, Any]) -> List[Dict[str, Any]]:
    """mission에서 waypoint 목록을 가져온다."""
    waypoints = mission.get("waypoints", [])

    if not isinstance(waypoints, list):
        raise MissionUploadError("mission['waypoints']가 list가 아닙니다.")

    if len(waypoints) < 2:
        raise MissionUploadError("Mission waypoint는 최소 2개 이상 필요합니다.")

    return waypoints


def _get_home_position(
    mission: Dict[str, Any],
    fallback_home: Optional[Tuple[float, float]] = None,
) -> Tuple[float, float]:
    """Return Mode HOME/START에서 사용할 home position을 얻는다."""
    if fallback_home:
        return fallback_home

    start = mission.get("start")

    if start:
        return float(start["lat"]), float(start["lon"])

    waypoints = _get_waypoints(mission)
    first = waypoints[0]

    return float(first["lat"]), float(first["lon"])


def build_mavlink_mission_items(
    mission: Dict[str, Any],
    home_position: Optional[Tuple[float, float]] = None,
    include_takeoff: bool = True,
) -> List[Dict[str, Any]]:
    """GCS mission dict를 MAVLink Mission Item 중간 dict 목록으로 변환한다.

    기본 구조:
    - seq 0: TAKEOFF
    - seq 1..N: WAYPOINT
    - optional final: RTL / START 복귀 / LAND_END
    """
    validation_result = validate_mission(
        mission,
        home_position=home_position,
        strict=False,
    )

    if not validation_result.get("is_valid"):
        errors = validation_result.get("errors", [])
        raise MissionUploadError(
            "Mission 검증 실패:\n" + "\n".join(f"- {error}" for error in errors)
        )

    waypoints = _get_waypoints(mission)
    return_mode = str(mission.get("return_mode", "NONE")).upper().strip()
    default_alt = float(mission.get("altitude_m", 20.0))

    items: List[Dict[str, Any]] = []
    seq = 0

    if include_takeoff:
        start_wp = waypoints[0]
        takeoff_alt = float(start_wp.get("alt", default_alt))

        items.append(
            {
                "seq": seq,
                "frame": mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                "command": mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
                "current": 1,
                "autocontinue": 1,
                "param1": 0,
                "param2": 0,
                "param3": 0,
                "param4": 0,
                "x": int(float(start_wp["lat"]) * 1e7),
                "y": int(float(start_wp["lon"]) * 1e7),
                "z": takeoff_alt,
                "label": "TAKEOFF",
            }
        )

        seq += 1

    for waypoint in waypoints:
        lat = float(waypoint["lat"])
        lon = float(waypoint["lon"])
        alt = float(waypoint.get("alt", default_alt))
        role = waypoint.get("role", "WP")

        items.append(
            {
                "seq": seq,
                "frame": mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                "command": mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,
                "current": 0 if seq > 0 else 1,
                "autocontinue": 1,
                "param1": 0,
                "param2": 0,
                "param3": 0,
                "param4": 0,
                "x": int(lat * 1e7),
                "y": int(lon * 1e7),
                "z": alt,
                "label": role,
            }
        )

        seq += 1

    if return_mode == "HOME":
        items.append(
            {
                "seq": seq,
                "frame": mavutil.mavlink.MAV_FRAME_MISSION,
                "command": mavutil.mavlink.MAV_CMD_NAV_RETURN_TO_LAUNCH,
                "current": 0,
                "autocontinue": 1,
                "param1": 0,
                "param2": 0,
                "param3": 0,
                "param4": 0,
                "x": 0,
                "y": 0,
                "z": 0,
                "label": "RTL",
            }
        )

    elif return_mode == "START":
        start_lat, start_lon = _get_home_position(mission, home_position)
        start_alt = default_alt

        items.append(
            {
                "seq": seq,
                "frame": mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                "command": mavutil.mavlink.MAV_CMD_NAV_WAYPOINT,
                "current": 0,
                "autocontinue": 1,
                "param1": 0,
                "param2": 0,
                "param3": 0,
                "param4": 0,
                "x": int(start_lat * 1e7),
                "y": int(start_lon * 1e7),
                "z": start_alt,
                "label": "RETURN_START",
            }
        )

    elif return_mode == "LAND_END":
        end_wp = waypoints[-1]

        items.append(
            {
                "seq": seq,
                "frame": mavutil.mavlink.MAV_FRAME_GLOBAL_RELATIVE_ALT_INT,
                "command": mavutil.mavlink.MAV_CMD_NAV_LAND,
                "current": 0,
                "autocontinue": 1,
                "param1": 0,
                "param2": 0,
                "param3": 0,
                "param4": 0,
                "x": int(float(end_wp["lat"]) * 1e7),
                "y": int(float(end_wp["lon"]) * 1e7),
                "z": 0,
                "label": "LAND_END",
            }
        )

    return items


def dry_run_upload_mission(
    mission: Dict[str, Any],
    home_position: Optional[Tuple[float, float]] = None,
    include_takeoff: bool = True,
) -> MissionUploadResult:
    """실제 FC에 보내지 않고 MAVLink Mission Item 변환만 테스트한다."""
    try:
        items = build_mavlink_mission_items(
            mission=mission,
            home_position=home_position,
            include_takeoff=include_takeoff,
        )

        return MissionUploadResult(
            success=True,
            message=f"Dry Run 성공: MAVLink Mission Item {len(items)}개 생성",
            uploaded_count=0,
            requested_count=len(items),
            ack_type=None,
            dry_run=True,
            items=items,
        )

    except Exception as exc:
        return MissionUploadResult(
            success=False,
            message=f"Dry Run 실패: {exc}",
            uploaded_count=0,
            requested_count=0,
            ack_type=None,
            dry_run=True,
            items=[],
        )


def _wait_match_message(drone, message_types, timeout: float):
    """지정된 MAVLink 메시지를 timeout 동안 기다린다."""
    start_time = time.time()

    while time.time() - start_time < timeout:
        msg = drone.recv_match(
            type=message_types,
            blocking=True,
            timeout=0.5,
        )

        if msg:
            return msg

    return None


def _send_mission_clear_all(drone) -> None:
    """기존 Mission을 모두 삭제한다."""
    drone.mav.mission_clear_all_send(
        drone.target_system,
        drone.target_component,
    )


def _send_mission_count(drone, count: int) -> None:
    """업로드할 Mission Item 개수를 전송한다."""
    drone.mav.mission_count_send(
        drone.target_system,
        drone.target_component,
        count,
    )


def _send_mission_item_int(drone, item: Dict[str, Any]) -> None:
    """MISSION_ITEM_INT 메시지 전송."""
    drone.mav.mission_item_int_send(
        drone.target_system,
        drone.target_component,
        int(item["seq"]),
        int(item["frame"]),
        int(item["command"]),
        int(item["current"]),
        int(item["autocontinue"]),
        float(item["param1"]),
        float(item["param2"]),
        float(item["param3"]),
        float(item["param4"]),
        int(item["x"]),
        int(item["y"]),
        float(item["z"]),
    )


def upload_mission_to_fc(
    drone,
    mission: Dict[str, Any],
    mav_lock=None,
    home_position: Optional[Tuple[float, float]] = None,
    include_takeoff: bool = True,
    timeout: float = 15.0,
) -> MissionUploadResult:
    """Mission을 실제 Flight Controller 또는 SITL에 업로드한다.

    절차:
    1. MISSION_CLEAR_ALL
    2. MISSION_COUNT
    3. MISSION_REQUEST_INT / MISSION_REQUEST 대기
    4. 요청 seq에 해당하는 MISSION_ITEM_INT 전송
    5. MISSION_ACK 확인
    """
    if drone is None:
        return MissionUploadResult(
            success=False,
            message="드론 연결 객체가 없습니다.",
        )

    try:
        items = build_mavlink_mission_items(
            mission=mission,
            home_position=home_position,
            include_takeoff=include_takeoff,
        )

    except Exception as exc:
        return MissionUploadResult(
            success=False,
            message=f"MAVLink Mission Item 생성 실패: {exc}",
        )

    if not items:
        return MissionUploadResult(
            success=False,
            message="업로드할 Mission Item이 없습니다.",
        )

    uploaded_count = 0
    requested_sequences = set()

    try:
        lock_context = mav_lock if mav_lock is not None else _NullLock()

        with lock_context:
            _send_mission_clear_all(drone)
            time.sleep(0.3)

            _send_mission_count(drone, len(items))

            start_time = time.time()

            while time.time() - start_time < timeout:
                msg = _wait_match_message(
                    drone,
                    ["MISSION_REQUEST_INT", "MISSION_REQUEST", "MISSION_ACK"],
                    timeout=1.0,
                )

                if msg is None:
                    continue

                msg_type = msg.get_type()

                if msg_type == "MISSION_ACK":
                    ack_type = getattr(msg, "type", None)

                    if ack_type == mavutil.mavlink.MAV_MISSION_ACCEPTED:
                        return MissionUploadResult(
                            success=True,
                            message=f"Mission Upload 성공: {uploaded_count}/{len(items)} items",
                            uploaded_count=uploaded_count,
                            requested_count=len(requested_sequences),
                            ack_type=ack_type,
                            dry_run=False,
                            items=items,
                        )

                    return MissionUploadResult(
                        success=False,
                        message=f"Mission Upload ACK 실패: ack_type={ack_type}",
                        uploaded_count=uploaded_count,
                        requested_count=len(requested_sequences),
                        ack_type=ack_type,
                        dry_run=False,
                        items=items,
                    )

                if msg_type in ["MISSION_REQUEST_INT", "MISSION_REQUEST"]:
                    seq = int(getattr(msg, "seq", -1))

                    if seq < 0 or seq >= len(items):
                        return MissionUploadResult(
                            success=False,
                            message=f"잘못된 mission request seq: {seq}",
                            uploaded_count=uploaded_count,
                            requested_count=len(requested_sequences),
                            dry_run=False,
                            items=items,
                        )

                    requested_sequences.add(seq)
                    _send_mission_item_int(drone, items[seq])
                    uploaded_count += 1

            ack = _wait_match_message(
                drone,
                ["MISSION_ACK"],
                timeout=2.0,
            )

            if ack:
                ack_type = getattr(ack, "type", None)

                if ack_type == mavutil.mavlink.MAV_MISSION_ACCEPTED:
                    return MissionUploadResult(
                        success=True,
                        message=f"Mission Upload 성공: {uploaded_count}/{len(items)} items",
                        uploaded_count=uploaded_count,
                        requested_count=len(requested_sequences),
                        ack_type=ack_type,
                        dry_run=False,
                        items=items,
                    )

                return MissionUploadResult(
                    success=False,
                    message=f"Mission Upload ACK 실패: ack_type={ack_type}",
                    uploaded_count=uploaded_count,
                    requested_count=len(requested_sequences),
                    ack_type=ack_type,
                    dry_run=False,
                    items=items,
                )

            return MissionUploadResult(
                success=False,
                message=f"Mission Upload Timeout: {uploaded_count}/{len(items)} items sent/requested",
                uploaded_count=uploaded_count,
                requested_count=len(requested_sequences),
                dry_run=False,
                items=items,
            )

    except Exception as exc:
        return MissionUploadResult(
            success=False,
            message=f"Mission Upload Exception: {exc}",
            uploaded_count=uploaded_count,
            requested_count=len(requested_sequences),
            dry_run=False,
            items=items,
        )


def start_uploaded_mission(
    drone,
    mav_lock=None,
) -> MissionUploadResult:
    """업로드된 Mission 실행 명령을 보낸다."""
    if drone is None:
        return MissionUploadResult(
            success=False,
            message="드론 연결 객체가 없습니다.",
        )

    try:
        lock_context = mav_lock if mav_lock is not None else _NullLock()

        with lock_context:
            drone.mav.command_long_send(
                drone.target_system,
                drone.target_component,
                mavutil.mavlink.MAV_CMD_MISSION_START,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
            )

        return MissionUploadResult(
            success=True,
            message="MAV_CMD_MISSION_START 전송 완료",
        )

    except Exception as exc:
        return MissionUploadResult(
            success=False,
            message=f"Mission Start 명령 실패: {exc}",
        )