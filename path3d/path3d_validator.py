"""3차원 비행 경로 검증 모듈.

3축 경로 설계기에서 생성된 로컬 3D 경로 또는
위도·경도·고도 기반 Mission 경로를 검증한다.

지원 좌표 형식
--------------
1. 로컬 ENU 좌표

    [
        (east_m, north_m, altitude_m),
        ...
    ]

2. 지도 좌표

    [
        (latitude, longitude, altitude_m),
        ...
    ]

검증 항목
---------
- Waypoint 최소/최대 개수
- 좌표 숫자 및 유한값 검사
- 위도/경도 범위 검사
- 최소/최대 고도 검사
- 인접 Waypoint 중복 검사
- 인접 Waypoint 수평 거리 검사
- 인접 Waypoint 3D 거리 검사
- 급격한 상승/하강량 검사
- 상승/하강 각도 검사
- 전체 비행 거리 검사
- 시작점과 종료점 거리 검사
- 경로 폐쇄 여부 확인

반환 형식
---------
{
    "is_valid": True,
    "errors": [],
    "warnings": [],
    "stats": {...},
    "settings": {...},
}
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


# ======================================================================
# 타입 정의
# ======================================================================
Point3D = Tuple[float, float, float]


# ======================================================================
# 지구 상수
# ======================================================================
EARTH_RADIUS_M = 6_371_000.0


# ======================================================================
# 기본 검증 설정
# ======================================================================
DEFAULT_MIN_WAYPOINTS = 2
DEFAULT_MAX_WAYPOINTS = 80

DEFAULT_MIN_ALTITUDE_M = 1.0
DEFAULT_MAX_ALTITUDE_M = 120.0

DEFAULT_MIN_HORIZONTAL_DISTANCE_M = 0.5
DEFAULT_MAX_HORIZONTAL_DISTANCE_M = 100.0

DEFAULT_MAX_SEGMENT_DISTANCE_3D_M = 120.0
DEFAULT_MAX_ALTITUDE_CHANGE_M = 20.0
DEFAULT_MAX_CLIMB_ANGLE_DEG = 35.0

DEFAULT_MAX_TOTAL_DISTANCE_M = 5000.0

DEFAULT_DUPLICATE_TOLERANCE_M = 0.05
DEFAULT_CLOSED_PATH_TOLERANCE_M = 3.0


class Path3DValidationError(ValueError):
    """3D 경로 검증 입력 오류."""


# ======================================================================
# 숫자 및 좌표 정규화
# ======================================================================
def _to_finite_float(
    value: Any,
    field_name: str,
) -> float:
    """값을 유한한 float로 변환한다."""
    try:
        result = float(value)

    except (TypeError, ValueError) as exc:
        raise Path3DValidationError(
            f"{field_name} 값을 숫자로 변환할 수 없습니다: {value!r}"
        ) from exc

    if not math.isfinite(result):
        raise Path3DValidationError(
            f"{field_name} 값은 유한한 숫자여야 합니다: {value!r}"
        )

    return result


def normalize_local_point(
    point: Sequence[float],
) -> Point3D:
    """로컬 ENU 좌표를 float tuple로 변환한다."""
    if not isinstance(point, (list, tuple)):
        raise Path3DValidationError(
            f"로컬 좌표는 list 또는 tuple이어야 합니다: {point!r}"
        )

    if len(point) < 3:
        raise Path3DValidationError(
            f"로컬 좌표에는 east, north, altitude가 필요합니다: {point!r}"
        )

    east = _to_finite_float(
        point[0],
        "east",
    )

    north = _to_finite_float(
        point[1],
        "north",
    )

    altitude = _to_finite_float(
        point[2],
        "altitude",
    )

    return east, north, altitude


def normalize_geo_alt_point(
    point: Sequence[float],
) -> Point3D:
    """위도·경도·고도 좌표를 float tuple로 변환한다."""
    if not isinstance(point, (list, tuple)):
        raise Path3DValidationError(
            f"지도 좌표는 list 또는 tuple이어야 합니다: {point!r}"
        )

    if len(point) < 3:
        raise Path3DValidationError(
            f"지도 좌표에는 latitude, longitude, altitude가 필요합니다: {point!r}"
        )

    latitude = _to_finite_float(
        point[0],
        "latitude",
    )

    longitude = _to_finite_float(
        point[1],
        "longitude",
    )

    altitude = _to_finite_float(
        point[2],
        "altitude",
    )

    if not -90.0 <= latitude <= 90.0:
        raise Path3DValidationError(
            f"latitude는 -90~90 범위여야 합니다: {latitude}"
        )

    if not -180.0 <= longitude <= 180.0:
        raise Path3DValidationError(
            f"longitude는 -180~180 범위여야 합니다: {longitude}"
        )

    return latitude, longitude, altitude


def normalize_local_points(
    points: Iterable[Sequence[float]],
) -> List[Point3D]:
    """로컬 경로 전체를 정규화한다."""
    if points is None:
        raise Path3DValidationError(
            "로컬 3D 경로 데이터가 없습니다."
        )

    return [
        normalize_local_point(point)
        for point in points
    ]


def normalize_geo_alt_points(
    points: Iterable[Sequence[float]],
) -> List[Point3D]:
    """지도 경로 전체를 정규화한다."""
    if points is None:
        raise Path3DValidationError(
            "지도 3D 경로 데이터가 없습니다."
        )

    return [
        normalize_geo_alt_point(point)
        for point in points
    ]


# ======================================================================
# 거리 계산
# ======================================================================
def calculate_local_horizontal_distance(
    first: Point3D,
    second: Point3D,
) -> float:
    """로컬 좌표 두 점 사이의 수평 거리를 계산한다."""
    delta_east = second[0] - first[0]
    delta_north = second[1] - first[1]

    return math.hypot(
        delta_east,
        delta_north,
    )


def calculate_local_distance_3d(
    first: Point3D,
    second: Point3D,
) -> float:
    """로컬 좌표 두 점 사이의 3차원 거리를 계산한다."""
    horizontal_distance = calculate_local_horizontal_distance(
        first,
        second,
    )

    altitude_difference = second[2] - first[2]

    return math.hypot(
        horizontal_distance,
        altitude_difference,
    )


def calculate_geo_horizontal_distance(
    first: Point3D,
    second: Point3D,
) -> float:
    """위도·경도 두 점 사이의 수평 거리를 계산한다."""
    latitude1 = math.radians(first[0])
    latitude2 = math.radians(second[0])

    delta_latitude = math.radians(
        second[0] - first[0]
    )

    delta_longitude = math.radians(
        second[1] - first[1]
    )

    haversine_value = (
        math.sin(delta_latitude / 2.0) ** 2
        + math.cos(latitude1)
        * math.cos(latitude2)
        * math.sin(delta_longitude / 2.0) ** 2
    )

    central_angle = 2.0 * math.atan2(
        math.sqrt(haversine_value),
        math.sqrt(max(0.0, 1.0 - haversine_value)),
    )

    return EARTH_RADIUS_M * central_angle


def calculate_geo_distance_3d(
    first: Point3D,
    second: Point3D,
) -> float:
    """지도 좌표 두 점 사이의 3차원 거리를 계산한다."""
    horizontal_distance = calculate_geo_horizontal_distance(
        first,
        second,
    )

    altitude_difference = second[2] - first[2]

    return math.hypot(
        horizontal_distance,
        altitude_difference,
    )


def calculate_climb_angle_deg(
    horizontal_distance: float,
    altitude_change: float,
) -> float:
    """수평 거리와 고도 변화량으로 상승·하강 각도를 계산한다."""
    horizontal_distance = abs(
        float(horizontal_distance)
    )

    altitude_change = abs(
        float(altitude_change)
    )

    if horizontal_distance <= 1e-9:
        if altitude_change <= 1e-9:
            return 0.0

        return 90.0

    return math.degrees(
        math.atan2(
            altitude_change,
            horizontal_distance,
        )
    )


# ======================================================================
# 공통 설정 검증
# ======================================================================
def _validate_settings(
    min_waypoints: int,
    max_waypoints: int,
    min_altitude_m: float,
    max_altitude_m: float,
    min_horizontal_distance_m: float,
    max_horizontal_distance_m: float,
    max_segment_distance_3d_m: float,
    max_altitude_change_m: float,
    max_climb_angle_deg: float,
    max_total_distance_m: Optional[float],
) -> None:
    """검증 설정값 자체를 검사한다."""
    if min_waypoints < 2:
        raise Path3DValidationError(
            "min_waypoints는 최소 2 이상이어야 합니다."
        )

    if max_waypoints < min_waypoints:
        raise Path3DValidationError(
            "max_waypoints는 min_waypoints 이상이어야 합니다."
        )

    if min_altitude_m <= 0:
        raise Path3DValidationError(
            "min_altitude_m은 0보다 커야 합니다."
        )

    if max_altitude_m <= min_altitude_m:
        raise Path3DValidationError(
            "max_altitude_m은 min_altitude_m보다 커야 합니다."
        )

    if min_horizontal_distance_m < 0:
        raise Path3DValidationError(
            "min_horizontal_distance_m은 0 이상이어야 합니다."
        )

    if max_horizontal_distance_m <= 0:
        raise Path3DValidationError(
            "max_horizontal_distance_m은 0보다 커야 합니다."
        )

    if max_segment_distance_3d_m <= 0:
        raise Path3DValidationError(
            "max_segment_distance_3d_m은 0보다 커야 합니다."
        )

    if max_altitude_change_m <= 0:
        raise Path3DValidationError(
            "max_altitude_change_m은 0보다 커야 합니다."
        )

    if not 0 < max_climb_angle_deg <= 90:
        raise Path3DValidationError(
            "max_climb_angle_deg는 0보다 크고 90 이하여야 합니다."
        )

    if (
        max_total_distance_m is not None
        and max_total_distance_m <= 0
    ):
        raise Path3DValidationError(
            "max_total_distance_m은 0보다 커야 합니다."
        )


# ======================================================================
# 공통 경로 검증
# ======================================================================
def _validate_normalized_path(
    points: Sequence[Point3D],
    coordinate_type: str,
    min_waypoints: int,
    max_waypoints: int,
    min_altitude_m: float,
    max_altitude_m: float,
    min_horizontal_distance_m: float,
    max_horizontal_distance_m: float,
    max_segment_distance_3d_m: float,
    max_altitude_change_m: float,
    max_climb_angle_deg: float,
    max_total_distance_m: Optional[float],
    duplicate_tolerance_m: float,
    require_closed_path: bool,
    closed_path_tolerance_m: float,
) -> Dict[str, Any]:
    """정규화된 경로를 공통 규칙으로 검증한다."""
    coordinate_type = str(
        coordinate_type
    ).upper()

    if coordinate_type not in {
        "LOCAL",
        "GEO",
    }:
        raise Path3DValidationError(
            "coordinate_type은 LOCAL 또는 GEO여야 합니다."
        )

    errors: List[str] = []
    warnings: List[str] = []

    point_count = len(points)

    if point_count < min_waypoints:
        errors.append(
            f"Waypoint가 부족합니다: "
            f"{point_count}/{min_waypoints}"
        )

    if point_count > max_waypoints:
        errors.append(
            f"Waypoint가 너무 많습니다: "
            f"{point_count}/{max_waypoints}"
        )

    if not points:
        return {
            "is_valid": False,
            "errors": errors or [
                "검증할 3D 경로가 없습니다."
            ],
            "warnings": warnings,
            "stats": {
                "point_count": 0,
            },
            "settings": {},
        }

    altitude_values = [
        point[2]
        for point in points
    ]

    min_altitude = min(altitude_values)
    max_altitude = max(altitude_values)
    average_altitude = (
        sum(altitude_values)
        / len(altitude_values)
    )

    for index, altitude in enumerate(
        altitude_values,
        start=1,
    ):
        if altitude < min_altitude_m:
            errors.append(
                f"WP{index} 고도가 최소값보다 낮습니다: "
                f"{altitude:.2f}m < {min_altitude_m:.2f}m"
            )

        if altitude > max_altitude_m:
            errors.append(
                f"WP{index} 고도가 최대값을 초과합니다: "
                f"{altitude:.2f}m > {max_altitude_m:.2f}m"
            )

    horizontal_distances: List[float] = []
    distances_3d: List[float] = []
    altitude_changes: List[float] = []
    climb_angles: List[float] = []

    duplicate_segment_count = 0
    short_segment_count = 0
    long_segment_count = 0
    steep_segment_count = 0

    total_horizontal_distance = 0.0
    total_distance_3d = 0.0

    maximum_horizontal_distance = 0.0
    maximum_distance_3d = 0.0
    maximum_altitude_change = 0.0
    maximum_climb_angle = 0.0

    for index in range(1, point_count):
        previous = points[index - 1]
        current = points[index]

        if coordinate_type == "LOCAL":
            horizontal_distance = (
                calculate_local_horizontal_distance(
                    previous,
                    current,
                )
            )

            distance_3d = calculate_local_distance_3d(
                previous,
                current,
            )

        else:
            horizontal_distance = (
                calculate_geo_horizontal_distance(
                    previous,
                    current,
                )
            )

            distance_3d = calculate_geo_distance_3d(
                previous,
                current,
            )

        altitude_change = (
            current[2] - previous[2]
        )

        climb_angle = calculate_climb_angle_deg(
            horizontal_distance=horizontal_distance,
            altitude_change=altitude_change,
        )

        horizontal_distances.append(
            horizontal_distance
        )

        distances_3d.append(
            distance_3d
        )

        altitude_changes.append(
            altitude_change
        )

        climb_angles.append(
            climb_angle
        )

        total_horizontal_distance += (
            horizontal_distance
        )

        total_distance_3d += distance_3d

        maximum_horizontal_distance = max(
            maximum_horizontal_distance,
            horizontal_distance,
        )

        maximum_distance_3d = max(
            maximum_distance_3d,
            distance_3d,
        )

        maximum_altitude_change = max(
            maximum_altitude_change,
            abs(altitude_change),
        )

        maximum_climb_angle = max(
            maximum_climb_angle,
            climb_angle,
        )

        segment_number = index

        if distance_3d <= duplicate_tolerance_m:
            duplicate_segment_count += 1

            errors.append(
                f"WP{segment_number}과 WP{segment_number + 1}이 "
                f"사실상 동일한 위치입니다: {distance_3d:.3f}m"
            )

            continue

        if horizontal_distance < min_horizontal_distance_m:
            short_segment_count += 1

            warnings.append(
                f"WP{segment_number}→WP{segment_number + 1} "
                f"수평 거리가 너무 짧습니다: "
                f"{horizontal_distance:.2f}m"
            )

        if horizontal_distance > max_horizontal_distance_m:
            long_segment_count += 1

            warnings.append(
                f"WP{segment_number}→WP{segment_number + 1} "
                f"수평 거리가 큽니다: "
                f"{horizontal_distance:.2f}m"
            )

        if distance_3d > max_segment_distance_3d_m:
            errors.append(
                f"WP{segment_number}→WP{segment_number + 1} "
                f"3D 거리가 제한을 초과합니다: "
                f"{distance_3d:.2f}m > "
                f"{max_segment_distance_3d_m:.2f}m"
            )

        if abs(altitude_change) > max_altitude_change_m:
            errors.append(
                f"WP{segment_number}→WP{segment_number + 1} "
                f"고도 변화가 너무 큽니다: "
                f"{altitude_change:+.2f}m"
            )

        if climb_angle > max_climb_angle_deg:
            steep_segment_count += 1

            errors.append(
                f"WP{segment_number}→WP{segment_number + 1} "
                f"상승·하강 각도가 너무 큽니다: "
                f"{climb_angle:.1f}° > "
                f"{max_climb_angle_deg:.1f}°"
            )

    if (
        max_total_distance_m is not None
        and total_distance_3d > max_total_distance_m
    ):
        errors.append(
            f"전체 3D 비행 거리가 제한을 초과합니다: "
            f"{total_distance_3d:.1f}m > "
            f"{max_total_distance_m:.1f}m"
        )

    # --------------------------------------------------------------
    # 시작점과 종료점 검사
    # --------------------------------------------------------------
    if point_count >= 2:
        if coordinate_type == "LOCAL":
            start_end_horizontal_distance = (
                calculate_local_horizontal_distance(
                    points[0],
                    points[-1],
                )
            )

            start_end_distance_3d = (
                calculate_local_distance_3d(
                    points[0],
                    points[-1],
                )
            )

        else:
            start_end_horizontal_distance = (
                calculate_geo_horizontal_distance(
                    points[0],
                    points[-1],
                )
            )

            start_end_distance_3d = (
                calculate_geo_distance_3d(
                    points[0],
                    points[-1],
                )
            )

    else:
        start_end_horizontal_distance = 0.0
        start_end_distance_3d = 0.0

    is_closed_path = (
        start_end_distance_3d
        <= closed_path_tolerance_m
    )

    if require_closed_path and not is_closed_path:
        errors.append(
            f"닫힌 경로가 아닙니다. 시작점과 종료점 거리: "
            f"{start_end_distance_3d:.2f}m"
        )

    elif not require_closed_path and is_closed_path:
        warnings.append(
            f"시작점과 종료점이 가까운 닫힌 경로입니다: "
            f"{start_end_distance_3d:.2f}m"
        )

    # --------------------------------------------------------------
    # 고도 변화가 없는 경우
    # --------------------------------------------------------------
    if (
        max_altitude - min_altitude
        <= 0.01
    ):
        warnings.append(
            "모든 Waypoint의 고도가 거의 동일합니다. "
            "현재 경로는 사실상 2D 수평 Mission입니다."
        )

    stats: Dict[str, Any] = {
        "coordinate_type": coordinate_type,
        "point_count": point_count,

        "min_altitude_m": min_altitude,
        "max_altitude_m": max_altitude,
        "average_altitude_m": average_altitude,
        "altitude_range_m": (
            max_altitude - min_altitude
        ),

        "total_horizontal_distance_m": (
            total_horizontal_distance
        ),

        "total_distance_3d_m": (
            total_distance_3d
        ),

        "maximum_horizontal_segment_m": (
            maximum_horizontal_distance
        ),

        "maximum_segment_distance_3d_m": (
            maximum_distance_3d
        ),

        "maximum_altitude_change_m": (
            maximum_altitude_change
        ),

        "maximum_climb_angle_deg": (
            maximum_climb_angle
        ),

        "duplicate_segment_count": (
            duplicate_segment_count
        ),

        "short_segment_count": (
            short_segment_count
        ),

        "long_segment_count": (
            long_segment_count
        ),

        "steep_segment_count": (
            steep_segment_count
        ),

        "start_end_horizontal_distance_m": (
            start_end_horizontal_distance
        ),

        "start_end_distance_3d_m": (
            start_end_distance_3d
        ),

        "is_closed_path": is_closed_path,

        "horizontal_distances_m": (
            horizontal_distances
        ),

        "segment_distances_3d_m": (
            distances_3d
        ),

        "altitude_changes_m": (
            altitude_changes
        ),

        "climb_angles_deg": climb_angles,
    }

    settings = {
        "min_waypoints": min_waypoints,
        "max_waypoints": max_waypoints,
        "min_altitude_m": min_altitude_m,
        "max_altitude_m": max_altitude_m,
        "min_horizontal_distance_m": (
            min_horizontal_distance_m
        ),
        "max_horizontal_distance_m": (
            max_horizontal_distance_m
        ),
        "max_segment_distance_3d_m": (
            max_segment_distance_3d_m
        ),
        "max_altitude_change_m": (
            max_altitude_change_m
        ),
        "max_climb_angle_deg": (
            max_climb_angle_deg
        ),
        "max_total_distance_m": (
            max_total_distance_m
        ),
        "duplicate_tolerance_m": (
            duplicate_tolerance_m
        ),
        "require_closed_path": (
            require_closed_path
        ),
        "closed_path_tolerance_m": (
            closed_path_tolerance_m
        ),
    }

    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
        "settings": settings,
    }


# ======================================================================
# 로컬 3D 경로 검증
# ======================================================================
def validate_local_3d_path(
    local_points: Iterable[Sequence[float]],
    min_waypoints: int = DEFAULT_MIN_WAYPOINTS,
    max_waypoints: int = DEFAULT_MAX_WAYPOINTS,
    min_altitude_m: float = DEFAULT_MIN_ALTITUDE_M,
    max_altitude_m: float = DEFAULT_MAX_ALTITUDE_M,
    min_horizontal_distance_m: float = (
        DEFAULT_MIN_HORIZONTAL_DISTANCE_M
    ),
    max_horizontal_distance_m: float = (
        DEFAULT_MAX_HORIZONTAL_DISTANCE_M
    ),
    max_segment_distance_3d_m: float = (
        DEFAULT_MAX_SEGMENT_DISTANCE_3D_M
    ),
    max_altitude_change_m: float = (
        DEFAULT_MAX_ALTITUDE_CHANGE_M
    ),
    max_climb_angle_deg: float = (
        DEFAULT_MAX_CLIMB_ANGLE_DEG
    ),
    max_total_distance_m: Optional[float] = (
        DEFAULT_MAX_TOTAL_DISTANCE_M
    ),
    duplicate_tolerance_m: float = (
        DEFAULT_DUPLICATE_TOLERANCE_M
    ),
    require_closed_path: bool = False,
    closed_path_tolerance_m: float = (
        DEFAULT_CLOSED_PATH_TOLERANCE_M
    ),
) -> Dict[str, Any]:
    """로컬 ENU 3D 경로를 검증한다."""
    _validate_settings(
        min_waypoints=min_waypoints,
        max_waypoints=max_waypoints,
        min_altitude_m=min_altitude_m,
        max_altitude_m=max_altitude_m,
        min_horizontal_distance_m=min_horizontal_distance_m,
        max_horizontal_distance_m=max_horizontal_distance_m,
        max_segment_distance_3d_m=max_segment_distance_3d_m,
        max_altitude_change_m=max_altitude_change_m,
        max_climb_angle_deg=max_climb_angle_deg,
        max_total_distance_m=max_total_distance_m,
    )

    try:
        points = normalize_local_points(
            local_points
        )

    except Path3DValidationError as exc:
        return {
            "is_valid": False,
            "errors": [str(exc)],
            "warnings": [],
            "stats": {
                "point_count": 0,
                "coordinate_type": "LOCAL",
            },
            "settings": {},
        }

    return _validate_normalized_path(
        points=points,
        coordinate_type="LOCAL",
        min_waypoints=min_waypoints,
        max_waypoints=max_waypoints,
        min_altitude_m=min_altitude_m,
        max_altitude_m=max_altitude_m,
        min_horizontal_distance_m=min_horizontal_distance_m,
        max_horizontal_distance_m=max_horizontal_distance_m,
        max_segment_distance_3d_m=max_segment_distance_3d_m,
        max_altitude_change_m=max_altitude_change_m,
        max_climb_angle_deg=max_climb_angle_deg,
        max_total_distance_m=max_total_distance_m,
        duplicate_tolerance_m=duplicate_tolerance_m,
        require_closed_path=require_closed_path,
        closed_path_tolerance_m=closed_path_tolerance_m,
    )


# ======================================================================
# 지도 3D 경로 검증
# ======================================================================
def validate_geo_alt_path(
    geo_alt_points: Iterable[Sequence[float]],
    min_waypoints: int = DEFAULT_MIN_WAYPOINTS,
    max_waypoints: int = DEFAULT_MAX_WAYPOINTS,
    min_altitude_m: float = DEFAULT_MIN_ALTITUDE_M,
    max_altitude_m: float = DEFAULT_MAX_ALTITUDE_M,
    min_horizontal_distance_m: float = (
        DEFAULT_MIN_HORIZONTAL_DISTANCE_M
    ),
    max_horizontal_distance_m: float = (
        DEFAULT_MAX_HORIZONTAL_DISTANCE_M
    ),
    max_segment_distance_3d_m: float = (
        DEFAULT_MAX_SEGMENT_DISTANCE_3D_M
    ),
    max_altitude_change_m: float = (
        DEFAULT_MAX_ALTITUDE_CHANGE_M
    ),
    max_climb_angle_deg: float = (
        DEFAULT_MAX_CLIMB_ANGLE_DEG
    ),
    max_total_distance_m: Optional[float] = (
        DEFAULT_MAX_TOTAL_DISTANCE_M
    ),
    duplicate_tolerance_m: float = (
        DEFAULT_DUPLICATE_TOLERANCE_M
    ),
    require_closed_path: bool = False,
    closed_path_tolerance_m: float = (
        DEFAULT_CLOSED_PATH_TOLERANCE_M
    ),
) -> Dict[str, Any]:
    """위도·경도·고도 기반 3D Mission 경로를 검증한다."""
    _validate_settings(
        min_waypoints=min_waypoints,
        max_waypoints=max_waypoints,
        min_altitude_m=min_altitude_m,
        max_altitude_m=max_altitude_m,
        min_horizontal_distance_m=min_horizontal_distance_m,
        max_horizontal_distance_m=max_horizontal_distance_m,
        max_segment_distance_3d_m=max_segment_distance_3d_m,
        max_altitude_change_m=max_altitude_change_m,
        max_climb_angle_deg=max_climb_angle_deg,
        max_total_distance_m=max_total_distance_m,
    )

    try:
        points = normalize_geo_alt_points(
            geo_alt_points
        )

    except Path3DValidationError as exc:
        return {
            "is_valid": False,
            "errors": [str(exc)],
            "warnings": [],
            "stats": {
                "point_count": 0,
                "coordinate_type": "GEO",
            },
            "settings": {},
        }

    return _validate_normalized_path(
        points=points,
        coordinate_type="GEO",
        min_waypoints=min_waypoints,
        max_waypoints=max_waypoints,
        min_altitude_m=min_altitude_m,
        max_altitude_m=max_altitude_m,
        min_horizontal_distance_m=min_horizontal_distance_m,
        max_horizontal_distance_m=max_horizontal_distance_m,
        max_segment_distance_3d_m=max_segment_distance_3d_m,
        max_altitude_change_m=max_altitude_change_m,
        max_climb_angle_deg=max_climb_angle_deg,
        max_total_distance_m=max_total_distance_m,
        duplicate_tolerance_m=duplicate_tolerance_m,
        require_closed_path=require_closed_path,
        closed_path_tolerance_m=closed_path_tolerance_m,
    )


# ======================================================================
# 자동 좌표 유형 검증
# ======================================================================
def validate_3d_path(
    points: Iterable[Sequence[float]],
    coordinate_type: str = "LOCAL",
    **validation_options: Any,
) -> Dict[str, Any]:
    """좌표 유형에 따라 적절한 검증 함수를 호출한다."""
    coordinate_type = str(
        coordinate_type or "LOCAL"
    ).strip().upper()

    if coordinate_type in {
        "LOCAL",
        "LOCAL_ENU",
        "ENU",
    }:
        return validate_local_3d_path(
            local_points=points,
            **validation_options,
        )

    if coordinate_type in {
        "GEO",
        "GEO_3D",
        "LAT_LON_ALT",
    }:
        return validate_geo_alt_path(
            geo_alt_points=points,
            **validation_options,
        )

    raise Path3DValidationError(
        f"지원하지 않는 coordinate_type입니다: {coordinate_type}"
    )


# ======================================================================
# 검증 실패 시 예외 발생
# ======================================================================
def ensure_valid_3d_path(
    points: Iterable[Sequence[float]],
    coordinate_type: str = "LOCAL",
    **validation_options: Any,
) -> Dict[str, Any]:
    """경로를 검증하고 오류가 있으면 예외를 발생시킨다."""
    result = validate_3d_path(
        points=points,
        coordinate_type=coordinate_type,
        **validation_options,
    )

    if not result.get("is_valid"):
        errors = result.get(
            "errors",
            [],
        )

        error_text = "\n".join(
            f"- {error}"
            for error in errors
        )

        raise Path3DValidationError(
            "3D 경로 검증에 실패했습니다.\n"
            + error_text
        )

    return result


# ======================================================================
# UI 출력용 보고서
# ======================================================================
def format_validation_report(
    result: Dict[str, Any],
) -> str:
    """검증 결과를 UI 또는 콘솔 출력용 문자열로 변환한다."""
    if not isinstance(result, dict):
        return "검증 결과 형식이 올바르지 않습니다."

    is_valid = bool(
        result.get("is_valid")
    )

    errors = result.get(
        "errors",
        [],
    )

    warnings = result.get(
        "warnings",
        [],
    )

    stats = result.get(
        "stats",
        {},
    )

    lines: List[str] = []

    lines.append(
        "3D PATH VALIDATION"
    )

    lines.append(
        "=" * 42
    )

    lines.append(
        f"Result           : "
        f"{'VALID' if is_valid else 'INVALID'}"
    )

    lines.append(
        f"Coordinate Type  : "
        f"{stats.get('coordinate_type', '-')}"
    )

    lines.append(
        f"Waypoint Count   : "
        f"{stats.get('point_count', 0)}"
    )

    lines.append(
        f"Altitude Range   : "
        f"{stats.get('min_altitude_m', 0.0):.2f}m "
        f"~ "
        f"{stats.get('max_altitude_m', 0.0):.2f}m"
    )

    lines.append(
        f"3D Distance      : "
        f"{stats.get('total_distance_3d_m', 0.0):.2f}m"
    )

    lines.append(
        f"Max Segment      : "
        f"{stats.get('maximum_segment_distance_3d_m', 0.0):.2f}m"
    )

    lines.append(
        f"Max Alt Change   : "
        f"{stats.get('maximum_altitude_change_m', 0.0):.2f}m"
    )

    lines.append(
        f"Max Climb Angle  : "
        f"{stats.get('maximum_climb_angle_deg', 0.0):.2f}°"
    )

    lines.append(
        f"Closed Path      : "
        f"{'YES' if stats.get('is_closed_path') else 'NO'}"
    )

    if errors:
        lines.append("")
        lines.append(
            f"ERRORS ({len(errors)})"
        )

        for error in errors:
            lines.append(
                f"- {error}"
            )

    if warnings:
        lines.append("")
        lines.append(
            f"WARNINGS ({len(warnings)})"
        )

        for warning in warnings:
            lines.append(
                f"- {warning}"
            )

    return "\n".join(lines)
