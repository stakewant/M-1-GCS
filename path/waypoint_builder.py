"""Waypoint Mission 생성 유틸리티.

지원 입력:
1. 기존 2D 경로
   [(lat, lon), ...]

2. 3축 경로에서 생성된 3D 경로
   [(lat, lon, alt), ...]

생성된 Mission은 기존 MissionController, Mission Validator,
Waypoint Editor, MAVLink Mission Upload 구조와 호환된다.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple, TypeVar


# ----------------------------------------------------------------------
# 타입 정의
# ----------------------------------------------------------------------
GeoPoint = Tuple[float, float]
GeoAltPoint = Tuple[float, float, float]

PointType = TypeVar("PointType")


# Mission 생성 시 기본 최대 Waypoint 수
DEFAULT_MAX_WAYPOINTS = 60

# 지원하는 Mission 종료 방식
VALID_RETURN_MODES = {
    "NONE",
    "HOME",
    "START",
    "LAND_END",
}


# ======================================================================
# 공통 검증 및 변환 함수
# ======================================================================
def _normalize_source(source: str, default: str = "DRAW") -> str:
    """Mission source 문자열을 정규화한다."""
    normalized = str(source or default).strip().upper()

    if not normalized:
        normalized = default

    return normalized


def _normalize_return_mode(return_mode: str) -> str:
    """Return Mode를 지원하는 값으로 정규화한다."""
    normalized = str(return_mode or "NONE").strip().upper()

    if normalized not in VALID_RETURN_MODES:
        return "NONE"

    return normalized


def _generate_mission_name(source: str) -> str:
    """Mission 기본 이름을 생성한다."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{source.lower()}_mission_{timestamp}"


def _validate_lat_lon(lat: float, lon: float) -> None:
    """위도와 경도 범위를 검사한다."""
    if not -90.0 <= lat <= 90.0:
        raise ValueError(f"latitude 범위 오류: {lat}")

    if not -180.0 <= lon <= 180.0:
        raise ValueError(f"longitude 범위 오류: {lon}")


def _to_float_geo_point(point: Sequence[float]) -> GeoPoint:
    """입력값을 (lat, lon) float tuple로 변환한다."""
    if len(point) < 2:
        raise ValueError(
            "2D geo point에는 최소한 lat, lon 값이 필요합니다."
        )

    lat = float(point[0])
    lon = float(point[1])

    _validate_lat_lon(lat, lon)

    return lat, lon


def _to_float_geo_alt_point(point: Sequence[float]) -> GeoAltPoint:
    """입력값을 (lat, lon, alt) float tuple로 변환한다."""
    if len(point) < 3:
        raise ValueError(
            "3D geo point에는 lat, lon, alt 값이 필요합니다."
        )

    lat = float(point[0])
    lon = float(point[1])
    alt = float(point[2])

    _validate_lat_lon(lat, lon)

    if alt <= 0:
        raise ValueError(
            f"Waypoint altitude는 0보다 커야 합니다: {alt}"
        )

    return lat, lon, alt


def _limit_points_evenly(
    points: List[PointType],
    max_points: int,
) -> List[PointType]:
    """점 목록을 최대 개수 이하로 균등 샘플링한다.

    첫 번째 점과 마지막 점은 항상 보존한다.
    """
    if not points:
        return []

    if max_points <= 0:
        return list(points)

    if len(points) <= max_points:
        return list(points)

    if max_points == 1:
        return [points[0]]

    step = (len(points) - 1) / float(max_points - 1)

    limited: List[PointType] = []
    used_indices = set()

    for output_index in range(max_points):
        source_index = int(round(output_index * step))

        source_index = max(0, source_index)
        source_index = min(len(points) - 1, source_index)

        if source_index in used_indices:
            continue

        limited.append(points[source_index])
        used_indices.add(source_index)

    # 안전하게 시작점과 끝점 보존
    if limited[0] != points[0]:
        limited.insert(0, points[0])

    if limited[-1] != points[-1]:
        limited.append(points[-1])

    # 삽입 과정에서 max_points를 초과했을 가능성에 대비
    if len(limited) > max_points:
        limited = _limit_points_evenly(limited, max_points)

    return limited


def limit_geo_points_evenly(
    points: List[GeoPoint],
    max_points: int = DEFAULT_MAX_WAYPOINTS,
) -> List[GeoPoint]:
    """2D geo point 개수를 제한한다."""
    return _limit_points_evenly(points, max_points)


def limit_geo_alt_points_evenly(
    points: List[GeoAltPoint],
    max_points: int = DEFAULT_MAX_WAYPOINTS,
) -> List[GeoAltPoint]:
    """3D geo point 개수를 제한한다.

    각 점의 고도값도 동일한 순번으로 함께 보존된다.
    """
    return _limit_points_evenly(points, max_points)


def _get_waypoint_role(index: int, total_count: int) -> str:
    """Waypoint 순번에 따라 START/WP/END 역할을 반환한다."""
    if index == 1:
        return "START"

    if index == total_count:
        return "END"

    return "WP"


# ======================================================================
# 기존 2D Mission 생성
# ======================================================================
def build_waypoint_mission(
    geo_points: Sequence[Sequence[float]],
    source: str = "DRAW",
    altitude: float = 20.0,
    return_mode: str = "NONE",
    image_points: Optional[List[Any]] = None,
    meta: Optional[Dict[str, Any]] = None,
    name: Optional[str] = None,
    max_waypoints: int = DEFAULT_MAX_WAYPOINTS,
) -> Dict[str, Any]:
    """2D 경로를 기존 Waypoint Mission으로 변환한다.

    Args:
        geo_points:
            [(lat, lon), ...] 형식의 지도 경로.

        source:
            DRAW, IMAGE 등의 입력 출처.

        altitude:
            모든 Waypoint에 공통으로 적용할 고도.

        return_mode:
            NONE, HOME, START, LAND_END 중 하나.

        image_points:
            Image-to-Path 원본 또는 단순화 픽셀 좌표.

        meta:
            Mission 관련 추가 정보.

        name:
            Mission 이름. 생략 시 자동 생성.

        max_waypoints:
            생성할 최대 Waypoint 개수.

    Returns:
        기존 MissionController 및 Mission Upload와 호환되는 dict.
    """
    if not geo_points or len(geo_points) < 2:
        raise ValueError(
            "Mission을 만들기 위한 geo point가 최소 2개 필요합니다."
        )

    altitude = float(altitude)

    if altitude <= 0:
        raise ValueError("altitude는 0보다 커야 합니다.")

    source = _normalize_source(source)
    return_mode = _normalize_return_mode(return_mode)

    if name is None:
        name = _generate_mission_name(source)

    original_count = len(geo_points)

    clean_points: List[GeoPoint] = [
        _to_float_geo_point(point)
        for point in geo_points
    ]

    clean_points = limit_geo_points_evenly(
        clean_points,
        max_points=max_waypoints,
    )

    total_count = len(clean_points)

    if total_count < 2:
        raise ValueError(
            "Waypoint 제한 처리 후 Mission point가 2개 미만입니다."
        )

    waypoints: List[Dict[str, Any]] = []

    for index, (lat, lon) in enumerate(clean_points, start=1):
        waypoints.append(
            {
                "index": index,
                "lat": lat,
                "lon": lon,
                "alt": altitude,
                "role": _get_waypoint_role(index, total_count),
            }
        )

    start_lat, start_lon = clean_points[0]
    end_lat, end_lon = clean_points[-1]

    mission_meta = dict(meta or {})
    mission_meta.update(
        {
            "dimension": "2D",
            "coordinate_mode": "GEO",
            "input_geo_count": original_count,
            "stored_geo_count": total_count,
            "max_waypoints": max_waypoints,
            "fixed_altitude": True,
        }
    )

    mission: Dict[str, Any] = {
        "name": str(name),
        "source": source,
        "dimension": "2D",
        "coordinate_mode": "GEO",
        "altitude_m": altitude,
        "min_altitude_m": altitude,
        "max_altitude_m": altitude,
        "return_mode": return_mode,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        "start": {
            "lat": start_lat,
            "lon": start_lon,
            "alt": altitude,
        },

        "waypoints": waypoints,

        "end": {
            "lat": end_lat,
            "lon": end_lon,
            "alt": altitude,
        },

        # 기존 코드와의 호환을 위해 lat/lon만 저장
        "geo_points": [
            [lat, lon]
            for lat, lon in clean_points
        ],

        # 2D Mission도 형식을 통일하기 위해 추가
        "geo_alt_points": [
            [lat, lon, altitude]
            for lat, lon in clean_points
        ],

        "image_points": list(image_points or []),
        "projection_paths": {},
        "local_points": [],
        "meta": mission_meta,
    }

    return mission


# ======================================================================
# 새 3D Mission 생성
# ======================================================================
def build_3d_waypoint_mission(
    geo_alt_points: Sequence[Sequence[float]],
    source: str = "THREE_AXIS",
    return_mode: str = "NONE",
    meta: Optional[Dict[str, Any]] = None,
    name: Optional[str] = None,
    max_waypoints: int = DEFAULT_MAX_WAYPOINTS,
    projection_paths: Optional[Dict[str, Any]] = None,
    local_points: Optional[Sequence[Sequence[float]]] = None,
) -> Dict[str, Any]:
    """3축 경로에서 생성된 3D 좌표를 Mission으로 변환한다.

    각 Waypoint는 서로 다른 고도값을 가질 수 있다.

    Args:
        geo_alt_points:
            [(lat, lon, alt), ...] 형식의 최종 3D 경로.

        source:
            일반적으로 THREE_AXIS 또는 MODEL_3D.

        return_mode:
            NONE, HOME, START, LAND_END 중 하나.

        meta:
            3축 결합 결과, 검증 정보 등 추가 데이터.

        name:
            Mission 이름. 생략 시 자동 생성.

        max_waypoints:
            최종 Mission 최대 Waypoint 개수.

        projection_paths:
            XY/XZ/YZ 입력 또는 모델 외곽선 데이터.

            예:
            {
                "xy": [[x, y], ...],
                "xz": [[x, z], ...],
                "yz": [[y, z], ...],
            }

        local_points:
            지도 좌표 변환 이전의 로컬 3D 좌표.

            예:
            [
                [east, north, up],
                ...
            ]

    Returns:
        기존 MissionController, Validator, Editor,
        MAVLink Mission Upload와 호환되는 Mission dict.
    """
    if not geo_alt_points or len(geo_alt_points) < 2:
        raise ValueError(
            "3D Mission을 만들기 위한 "
            "(lat, lon, alt) point가 최소 2개 필요합니다."
        )

    source = _normalize_source(source, default="THREE_AXIS")
    return_mode = _normalize_return_mode(return_mode)

    if name is None:
        name = _generate_mission_name(source)

    original_count = len(geo_alt_points)

    clean_points: List[GeoAltPoint] = [
        _to_float_geo_alt_point(point)
        for point in geo_alt_points
    ]

    clean_points = limit_geo_alt_points_evenly(
        clean_points,
        max_points=max_waypoints,
    )

    total_count = len(clean_points)

    if total_count < 2:
        raise ValueError(
            "Waypoint 제한 처리 후 3D Mission point가 2개 미만입니다."
        )

    altitude_values = [
        alt
        for _, _, alt in clean_points
    ]

    min_altitude = min(altitude_values)
    max_altitude = max(altitude_values)
    average_altitude = sum(altitude_values) / len(altitude_values)

    waypoints: List[Dict[str, Any]] = []

    for index, (lat, lon, alt) in enumerate(clean_points, start=1):
        waypoints.append(
            {
                "index": index,
                "lat": lat,
                "lon": lon,
                "alt": alt,
                "role": _get_waypoint_role(index, total_count),
            }
        )

    start_lat, start_lon, start_alt = clean_points[0]
    end_lat, end_lon, end_alt = clean_points[-1]

    mission_meta = dict(meta or {})
    mission_meta.update(
        {
            "dimension": "3D",
            "coordinate_mode": "GEO_3D",
            "input_geo_count": original_count,
            "stored_geo_count": total_count,
            "max_waypoints": max_waypoints,
            "fixed_altitude": False,
            "min_altitude_m": min_altitude,
            "max_altitude_m": max_altitude,
            "average_altitude_m": average_altitude,
        }
    )

    stored_local_points: List[List[float]] = []

    if local_points:
        for point in local_points:
            if len(point) < 3:
                continue

            stored_local_points.append(
                [
                    float(point[0]),
                    float(point[1]),
                    float(point[2]),
                ]
            )

    mission: Dict[str, Any] = {
        "name": str(name),
        "source": source,
        "dimension": "3D",
        "coordinate_mode": "GEO_3D",

        # 기존 UI와 Mission Service의 fallback 호환값.
        # 실제 비행에서는 각 waypoint["alt"] 값이 사용된다.
        "altitude_m": start_alt,

        "min_altitude_m": min_altitude,
        "max_altitude_m": max_altitude,
        "average_altitude_m": average_altitude,

        "return_mode": return_mode,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),

        "start": {
            "lat": start_lat,
            "lon": start_lon,
            "alt": start_alt,
        },

        "waypoints": waypoints,

        "end": {
            "lat": end_lat,
            "lon": end_lon,
            "alt": end_alt,
        },

        # 기존 지도 경로 및 Validator와 호환되는 데이터
        "geo_points": [
            [lat, lon]
            for lat, lon, _ in clean_points
        ],

        # 새 3D 경로 원본
        "geo_alt_points": [
            [lat, lon, alt]
            for lat, lon, alt in clean_points
        ],

        # 3축 설계 창에서 만든 로컬 ENU 좌표
        "local_points": stored_local_points,

        # XY/XZ/YZ 입력 경로 또는 3D 모델 외곽선
        "projection_paths": dict(projection_paths or {}),

        # 기존 Image Mission 필드와 구조 호환
        "image_points": [],

        "meta": mission_meta,
    }

    return mission