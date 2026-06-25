"""Mission 편집 유틸리티.

Editing Mission 내부의 Waypoint를 수정하고 다음 데이터를 일관되게 유지한다.

- waypoint index
- START / WP / END role
- geo_points
- geo_alt_points
- start / end
- altitude 통계
- 2D / 3D Mission 구분
- local_points 동기화
- Mission 수정 상태 메타데이터

이 파일은 Tkinter UI와 분리된 순수 데이터 처리 모듈이다.
"""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence


# ----------------------------------------------------------------------
# 상수
# ----------------------------------------------------------------------
DEFAULT_ALTITUDE_M = 20.0
ALTITUDE_COMPARE_EPSILON = 0.001

THREE_DIMENSIONAL_SOURCES = {
    "THREE_AXIS",
    "MODEL_3D",
    "3D_MODEL",
    "3D_PROJECTION",
    "THREE_AXIS_PATH",
}


# ======================================================================
# 기본 검증 함수
# ======================================================================
def _validate_latitude(latitude: float) -> None:
    """위도 범위를 검사한다."""
    if not -90.0 <= latitude <= 90.0:
        raise ValueError(
            f"latitude는 -90~90 범위여야 합니다: {latitude}"
        )


def _validate_longitude(longitude: float) -> None:
    """경도 범위를 검사한다."""
    if not -180.0 <= longitude <= 180.0:
        raise ValueError(
            f"longitude는 -180~180 범위여야 합니다: {longitude}"
        )


def _validate_altitude(altitude: float) -> None:
    """상대 고도값을 검사한다."""
    if altitude <= 0:
        raise ValueError(
            f"altitude는 0보다 커야 합니다: {altitude}"
        )


def _normalize_waypoint(
    waypoint: Dict[str, Any],
    default_altitude: float,
) -> Dict[str, Any]:
    """Waypoint 한 개의 lat/lon/alt를 숫자로 정규화한다."""
    if not isinstance(waypoint, dict):
        raise ValueError("Waypoint가 dict 형식이 아닙니다.")

    if "lat" not in waypoint:
        raise ValueError("Waypoint에 lat 값이 없습니다.")

    if "lon" not in waypoint:
        raise ValueError("Waypoint에 lon 값이 없습니다.")

    latitude = float(waypoint["lat"])
    longitude = float(waypoint["lon"])
    altitude = float(
        waypoint.get("alt", default_altitude)
    )

    _validate_latitude(latitude)
    _validate_longitude(longitude)
    _validate_altitude(altitude)

    normalized = dict(waypoint)

    normalized["lat"] = latitude
    normalized["lon"] = longitude
    normalized["alt"] = altitude

    return normalized


def _get_waypoint_role(
    index: int,
    total_count: int,
) -> str:
    """Waypoint의 역할을 반환한다."""
    if index == 1:
        return "START"

    if index == total_count:
        return "END"

    return "WP"


def _altitudes_are_equal(
    altitude_values: Sequence[float],
) -> bool:
    """모든 Waypoint의 고도가 사실상 같은지 검사한다."""
    if not altitude_values:
        return True

    reference = altitude_values[0]

    return all(
        abs(value - reference) <= ALTITUDE_COMPARE_EPSILON
        for value in altitude_values
    )


def _detect_dimension(
    mission: Dict[str, Any],
    altitude_values: Sequence[float],
) -> str:
    """Mission이 2D인지 3D인지 판별한다.

    다음 조건 중 하나라도 만족하면 3D로 본다.

    - 기존 dimension이 3D
    - source가 THREE_AXIS / MODEL_3D 계열
    - coordinate_mode가 GEO_3D / LOCAL_ENU 계열
    - Waypoint별 고도가 서로 다름
    """
    current_dimension = str(
        mission.get("dimension", "")
    ).upper().strip()

    source = str(
        mission.get("source", "")
    ).upper().strip()

    coordinate_mode = str(
        mission.get("coordinate_mode", "")
    ).upper().strip()

    if current_dimension == "3D":
        return "3D"

    if source in THREE_DIMENSIONAL_SOURCES:
        return "3D"

    if coordinate_mode in {
        "GEO_3D",
        "LOCAL_ENU",
        "LOCAL_NED",
        "THREE_AXIS",
    }:
        return "3D"

    if not _altitudes_are_equal(altitude_values):
        return "3D"

    return "2D"


# ======================================================================
# Mission 파생 데이터 재생성
# ======================================================================
def normalize_mission_waypoints(
    mission: Dict[str, Any],
) -> Dict[str, Any]:
    """Mission의 Waypoint 및 파생 데이터를 다시 계산한다.

    규칙:
    - 첫 번째 Waypoint는 START
    - 마지막 Waypoint는 END
    - 나머지는 WP
    - index는 1부터 다시 부여
    - geo_points는 Waypoint 기준으로 재생성
    - geo_alt_points도 Waypoint 기준으로 재생성
    - start/end는 Waypoint 기준으로 재생성
    - 최소/최대/평균 고도를 재계산
    - 고도가 서로 다르면 3D Mission으로 처리
    """
    if not mission:
        raise ValueError("Mission 데이터가 없습니다.")

    normalized_mission = deepcopy(mission)

    waypoints = normalized_mission.get(
        "waypoints",
        [],
    )

    if not isinstance(waypoints, list):
        raise ValueError(
            "mission['waypoints']가 list 형식이 아닙니다."
        )

    if len(waypoints) < 2:
        raise ValueError(
            "Waypoint는 최소 START와 END 2개가 필요합니다."
        )

    try:
        default_altitude = float(
            normalized_mission.get(
                "altitude_m",
                DEFAULT_ALTITUDE_M,
            )
        )
    except (TypeError, ValueError):
        default_altitude = DEFAULT_ALTITUDE_M

    if default_altitude <= 0:
        default_altitude = DEFAULT_ALTITUDE_M

    normalized_waypoints: List[Dict[str, Any]] = []
    total_count = len(waypoints)

    for index, waypoint in enumerate(
        waypoints,
        start=1,
    ):
        normalized_waypoint = _normalize_waypoint(
            waypoint,
            default_altitude=default_altitude,
        )

        normalized_waypoint["index"] = index
        normalized_waypoint["role"] = _get_waypoint_role(
            index,
            total_count,
        )

        normalized_waypoints.append(
            normalized_waypoint
        )

    normalized_mission["waypoints"] = normalized_waypoints

    # ------------------------------------------------------------
    # 지도 표시용 2D 좌표
    # ------------------------------------------------------------
    normalized_mission["geo_points"] = [
        [
            float(waypoint["lat"]),
            float(waypoint["lon"]),
        ]
        for waypoint in normalized_waypoints
    ]

    # ------------------------------------------------------------
    # 3D Mission용 위도/경도/고도 좌표
    # ------------------------------------------------------------
    normalized_mission["geo_alt_points"] = [
        [
            float(waypoint["lat"]),
            float(waypoint["lon"]),
            float(waypoint["alt"]),
        ]
        for waypoint in normalized_waypoints
    ]

    first_waypoint = normalized_waypoints[0]
    last_waypoint = normalized_waypoints[-1]

    normalized_mission["start"] = {
        "lat": float(first_waypoint["lat"]),
        "lon": float(first_waypoint["lon"]),
        "alt": float(first_waypoint["alt"]),
    }

    normalized_mission["end"] = {
        "lat": float(last_waypoint["lat"]),
        "lon": float(last_waypoint["lon"]),
        "alt": float(last_waypoint["alt"]),
    }

    altitude_values = [
        float(waypoint["alt"])
        for waypoint in normalized_waypoints
    ]

    min_altitude = min(altitude_values)
    max_altitude = max(altitude_values)
    average_altitude = (
        sum(altitude_values) / len(altitude_values)
    )

    dimension = _detect_dimension(
        normalized_mission,
        altitude_values,
    )

    normalized_mission["dimension"] = dimension

    if dimension == "3D":
        normalized_mission["coordinate_mode"] = str(
            normalized_mission.get(
                "coordinate_mode",
                "GEO_3D",
            )
        ).upper()

        if normalized_mission["coordinate_mode"] == "GEO":
            normalized_mission["coordinate_mode"] = "GEO_3D"

    else:
        normalized_mission["coordinate_mode"] = str(
            normalized_mission.get(
                "coordinate_mode",
                "GEO",
            )
        ).upper()

    # 기존 Mission Service의 fallback 값으로 사용된다.
    # 실제 3D 비행에서는 각 waypoint["alt"] 값이 우선 적용된다.
    normalized_mission["altitude_m"] = float(
        first_waypoint["alt"]
    )

    normalized_mission["min_altitude_m"] = min_altitude
    normalized_mission["max_altitude_m"] = max_altitude
    normalized_mission["average_altitude_m"] = average_altitude

    metadata = normalized_mission.get("meta")

    if not isinstance(metadata, dict):
        metadata = {}

    metadata.update(
        {
            "dimension": dimension,
            "waypoint_count": len(normalized_waypoints),
            "stored_geo_count": len(normalized_waypoints),
            "min_altitude_m": min_altitude,
            "max_altitude_m": max_altitude,
            "average_altitude_m": average_altitude,
            "fixed_altitude": _altitudes_are_equal(
                altitude_values
            ),
        }
    )

    normalized_mission["meta"] = metadata

    return normalized_mission


# ======================================================================
# 편집 상태 표시
# ======================================================================
def _mark_mission_modified(
    mission: Dict[str, Any],
    edit_type: str,
    local_coordinate_stale: bool = False,
) -> None:
    """Mission이 수동 편집되었음을 meta에 기록한다."""
    metadata = mission.get("meta")

    if not isinstance(metadata, dict):
        metadata = {}

    metadata["manual_edit"] = True
    metadata["last_edit_type"] = edit_type
    metadata["modified_at"] = datetime.now().strftime(
        "%Y-%m-%d %H:%M:%S"
    )

    if local_coordinate_stale:
        metadata["local_coordinate_stale"] = True

    mission["meta"] = metadata


def _get_local_points_if_synchronized(
    mission: Dict[str, Any],
) -> Optional[List[List[float]]]:
    """Waypoint와 개수가 일치하는 local_points를 반환한다."""
    local_points = mission.get("local_points")

    if not isinstance(local_points, list):
        return None

    waypoint_count = len(
        mission.get("waypoints", [])
    )

    if len(local_points) != waypoint_count:
        return None

    normalized_local_points: List[List[float]] = []

    for point in local_points:
        if not isinstance(point, (list, tuple)):
            return None

        if len(point) < 3:
            return None

        normalized_local_points.append(
            [
                float(point[0]),
                float(point[1]),
                float(point[2]),
            ]
        )

    return normalized_local_points


# ======================================================================
# Waypoint 수정
# ======================================================================
def update_waypoint(
    mission: Dict[str, Any],
    index: int,
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    alt: Optional[float] = None,
) -> Dict[str, Any]:
    """특정 Waypoint의 위도·경도·고도를 수정한다.

    index는 1부터 시작한다.
    """
    new_mission = normalize_mission_waypoints(
        mission
    )

    waypoints = new_mission["waypoints"]

    if index < 1 or index > len(waypoints):
        raise IndexError(
            "수정할 Waypoint index가 범위를 벗어났습니다."
        )

    waypoint = waypoints[index - 1]

    location_changed = False

    if lat is not None:
        latitude = float(lat)
        _validate_latitude(latitude)

        waypoint["lat"] = latitude
        location_changed = True

    if lon is not None:
        longitude = float(lon)
        _validate_longitude(longitude)

        waypoint["lon"] = longitude
        location_changed = True

    if alt is not None:
        altitude = float(alt)
        _validate_altitude(altitude)

        waypoint["alt"] = altitude

        # local_points가 현재 Waypoint와 동기화되어 있다면
        # Z 값도 함께 갱신한다.
        local_points = _get_local_points_if_synchronized(
            new_mission
        )

        if local_points is not None:
            local_points[index - 1][2] = altitude
            new_mission["local_points"] = local_points

    _mark_mission_modified(
        new_mission,
        edit_type="UPDATE_WAYPOINT",
        local_coordinate_stale=location_changed,
    )

    return normalize_mission_waypoints(
        new_mission
    )


# ======================================================================
# Waypoint 삭제
# ======================================================================
def delete_waypoint(
    mission: Dict[str, Any],
    index: int,
) -> Dict[str, Any]:
    """특정 Waypoint를 삭제한다.

    START와 END 두 개만 남은 상태에서는 삭제하지 않는다.
    """
    new_mission = normalize_mission_waypoints(
        mission
    )

    waypoints = new_mission["waypoints"]

    if len(waypoints) <= 2:
        raise ValueError(
            "START와 END만 남은 상태에서는 "
            "Waypoint를 더 삭제할 수 없습니다."
        )

    if index < 1 or index > len(waypoints):
        raise IndexError(
            "삭제할 Waypoint index가 범위를 벗어났습니다."
        )

    local_points = _get_local_points_if_synchronized(
        new_mission
    )

    del waypoints[index - 1]

    if local_points is not None:
        del local_points[index - 1]
        new_mission["local_points"] = local_points

    _mark_mission_modified(
        new_mission,
        edit_type="DELETE_WAYPOINT",
    )

    return normalize_mission_waypoints(
        new_mission
    )


# ======================================================================
# Waypoint 추가
# ======================================================================
def _get_default_insert_altitude(
    waypoints: Sequence[Dict[str, Any]],
    selected_index: int,
    mission_default_altitude: float,
) -> float:
    """새 Waypoint의 기본 고도를 계산한다.

    선택 Waypoint와 다음 Waypoint가 있으면 두 고도의 평균값을 사용한다.
    마지막 Waypoint 뒤에 추가하면 선택 Waypoint의 고도를 사용한다.
    """
    current_position = selected_index - 1

    if current_position < 0:
        return mission_default_altitude

    if current_position >= len(waypoints):
        return mission_default_altitude

    current_altitude = float(
        waypoints[current_position].get(
            "alt",
            mission_default_altitude,
        )
    )

    next_position = current_position + 1

    if next_position < len(waypoints):
        next_altitude = float(
            waypoints[next_position].get(
                "alt",
                current_altitude,
            )
        )

        return (
            current_altitude + next_altitude
        ) / 2.0

    return current_altitude


def _interpolate_local_point(
    local_points: Sequence[Sequence[float]],
    selected_index: int,
    altitude: float,
) -> List[float]:
    """새 Waypoint에 대응할 로컬 좌표를 보간한다."""
    current_position = selected_index - 1

    if current_position < 0:
        return [0.0, 0.0, altitude]

    if current_position >= len(local_points):
        return [0.0, 0.0, altitude]

    current = local_points[current_position]

    next_position = current_position + 1

    if next_position < len(local_points):
        next_point = local_points[next_position]

        east = (
            float(current[0]) + float(next_point[0])
        ) / 2.0

        north = (
            float(current[1]) + float(next_point[1])
        ) / 2.0

        return [east, north, altitude]

    return [
        float(current[0]),
        float(current[1]),
        altitude,
    ]


def add_waypoint_after(
    mission: Dict[str, Any],
    index: int,
    lat: float,
    lon: float,
    alt: Optional[float] = None,
) -> Dict[str, Any]:
    """선택한 Waypoint 뒤에 새 Waypoint를 추가한다.

    index는 1부터 시작한다.

    3D Mission에서 alt를 생략하면 선택 지점과 다음 지점
    고도의 평균값을 사용한다.
    """
    new_mission = normalize_mission_waypoints(
        mission
    )

    waypoints = new_mission["waypoints"]

    if not waypoints:
        raise ValueError(
            "Waypoint 목록이 없습니다."
        )

    if index < 1:
        index = 1

    if index > len(waypoints):
        index = len(waypoints)

    latitude = float(lat)
    longitude = float(lon)

    _validate_latitude(latitude)
    _validate_longitude(longitude)

    mission_default_altitude = float(
        new_mission.get(
            "altitude_m",
            DEFAULT_ALTITUDE_M,
        )
    )

    if alt is None:
        altitude = _get_default_insert_altitude(
            waypoints,
            selected_index=index,
            mission_default_altitude=mission_default_altitude,
        )
    else:
        altitude = float(alt)

    _validate_altitude(altitude)

    new_waypoint = {
        "index": index + 1,
        "lat": latitude,
        "lon": longitude,
        "alt": altitude,
        "role": "WP",
    }

    # index는 1-based이며, 선택 지점 뒤에 넣으려면
    # Python list의 index 위치에 insert한다.
    waypoints.insert(
        index,
        new_waypoint,
    )

    local_points = _get_local_points_if_synchronized(
        new_mission
    )

    if local_points is not None:
        interpolated_local_point = _interpolate_local_point(
            local_points,
            selected_index=index,
            altitude=altitude,
        )

        local_points.insert(
            index,
            interpolated_local_point,
        )

        new_mission["local_points"] = local_points

    _mark_mission_modified(
        new_mission,
        edit_type="ADD_WAYPOINT",
        local_coordinate_stale=True,
    )

    return normalize_mission_waypoints(
        new_mission
    )


# ======================================================================
# Waypoint 순서 변경
# ======================================================================
def move_waypoint(
    mission: Dict[str, Any],
    index: int,
    direction: int,
) -> Dict[str, Any]:
    """Waypoint 순서를 이동한다.

    direction:
        -1: 한 칸 위
         1: 한 칸 아래

    이동 후 START / WP / END 역할은 새 순서를 기준으로 재계산된다.
    """
    if direction not in (-1, 1):
        raise ValueError(
            "direction은 -1 또는 1이어야 합니다."
        )

    new_mission = normalize_mission_waypoints(
        mission
    )

    waypoints = new_mission["waypoints"]

    if index < 1 or index > len(waypoints):
        raise IndexError(
            "이동할 Waypoint index가 범위를 벗어났습니다."
        )

    target_index = index + direction

    if target_index < 1 or target_index > len(waypoints):
        return new_mission

    current_position = index - 1
    target_position = target_index - 1

    waypoints[current_position], waypoints[target_position] = (
        waypoints[target_position],
        waypoints[current_position],
    )

    local_points = _get_local_points_if_synchronized(
        new_mission
    )

    if local_points is not None:
        local_points[current_position], local_points[target_position] = (
            local_points[target_position],
            local_points[current_position],
        )

        new_mission["local_points"] = local_points

    _mark_mission_modified(
        new_mission,
        edit_type="MOVE_WAYPOINT",
    )

    return normalize_mission_waypoints(
        new_mission
    )


# ======================================================================
# 조회 함수
# ======================================================================
def get_waypoint(
    mission: Dict[str, Any],
    index: int,
) -> Dict[str, Any]:
    """특정 Waypoint를 복사하여 반환한다."""
    normalized_mission = normalize_mission_waypoints(
        mission
    )

    waypoints = normalized_mission["waypoints"]

    if index < 1 or index > len(waypoints):
        raise IndexError(
            "Waypoint index가 범위를 벗어났습니다."
        )

    return deepcopy(
        waypoints[index - 1]
    )


def get_waypoint_count(
    mission: Optional[Dict[str, Any]],
) -> int:
    """Mission의 Waypoint 개수를 반환한다."""
    if not mission:
        return 0

    waypoints = mission.get(
        "waypoints",
        [],
    )

    if not isinstance(waypoints, list):
        return 0

    return len(waypoints)


def get_altitude_range(
    mission: Optional[Dict[str, Any]],
) -> Dict[str, Optional[float]]:
    """Mission의 최소·최대·평균 고도를 반환한다."""
    if not mission:
        return {
            "min": None,
            "max": None,
            "average": None,
        }

    try:
        normalized_mission = normalize_mission_waypoints(
            mission
        )

    except Exception:
        return {
            "min": None,
            "max": None,
            "average": None,
        }

    return {
        "min": normalized_mission.get(
            "min_altitude_m"
        ),
        "max": normalized_mission.get(
            "max_altitude_m"
        ),
        "average": normalized_mission.get(
            "average_altitude_m"
        ),
    }


def is_3d_mission(
    mission: Optional[Dict[str, Any]],
) -> bool:
    """Mission이 3D Mission인지 반환한다."""
    if not mission:
        return False

    try:
        normalized_mission = normalize_mission_waypoints(
            mission
        )

        return (
            normalized_mission.get(
                "dimension"
            ) == "3D"
        )

    except Exception:
        return False