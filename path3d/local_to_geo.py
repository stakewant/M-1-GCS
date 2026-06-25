"""3축 투영 경로 결합 모듈.

XY, XZ, YZ 평면 경로를 하나의 연속적인 3D 경로로 결합한다.

좌표 의미:
    XY = (east, north)
    XZ = (east, up)
    YZ = (north, up)

최종 결과:
    [
        (east, north, up),
        ...
    ]

중요:
    각 축 경로를 순차적으로 실행하는 것이 아니다.

    잘못된 방식:
        XY 네모 비행
        → XZ 세모 비행

    올바른 방식:
        동일한 비행 진행 시점 또는 공통 축을 기준으로
        X, Y, Z를 동시에 계산해 하나의 3D Waypoint를 생성한다.

지원 결합 방식:
1. SHARED_AXIS
   - XY 경로를 기준 수평 경로로 사용
   - XZ 경로를 z=f(x) 고도 프로파일로 사용
   - YZ 경로를 z=f(y) 고도 프로파일로 사용
   - 상단 네모 + 측면 세모 같은 형태에 적합

2. PROGRESS
   - XY, XZ, YZ 경로를 동일한 점 개수로 재샘플링
   - 같은 index를 동일한 비행 진행 시점으로 취급
   - 복잡한 시간 기반 고도 변화에 적합
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from path3d.path_resampler import (
    PathResampleError,
    remove_consecutive_duplicates,
    resample_path,
)


# ----------------------------------------------------------------------
# 타입 정의
# ----------------------------------------------------------------------
Point2D = Tuple[float, float]
Point3D = Tuple[float, float, float]


# ----------------------------------------------------------------------
# 기본 설정
# ----------------------------------------------------------------------
DEFAULT_TARGET_COUNT = 40
DEFAULT_BASE_ALTITUDE = 10.0
DEFAULT_MINIMUM_ALTITUDE = 1.0

VALID_FUSION_MODES = {
    "SHARED_AXIS",
    "PROGRESS",
}

VALID_ALTITUDE_SOURCES = {
    "XZ",
    "YZ",
    "AVERAGE",
    "WEIGHTED",
    "MAX",
    "MIN",
}


class ProjectionFusionError(ValueError):
    """투영 경로 결합 과정에서 발생하는 오류."""


# ======================================================================
# 기본 검증
# ======================================================================
def _normalize_mode(value: str) -> str:
    """결합 모드를 정규화한다."""
    mode = str(value or "SHARED_AXIS").strip().upper()

    if mode not in VALID_FUSION_MODES:
        raise ProjectionFusionError(
            "fusion_mode는 SHARED_AXIS 또는 PROGRESS여야 합니다."
        )

    return mode


def _normalize_altitude_source(value: str) -> str:
    """고도 결합 방식을 정규화한다."""
    source = str(value or "XZ").strip().upper()

    if source not in VALID_ALTITUDE_SOURCES:
        raise ProjectionFusionError(
            "altitude_source는 "
            "XZ / YZ / AVERAGE / WEIGHTED / MAX / MIN 중 하나여야 합니다."
        )

    return source


def _to_float(value: Any, field_name: str) -> float:
    """값을 유한한 float로 변환한다."""
    try:
        result = float(value)

    except (TypeError, ValueError) as exc:
        raise ProjectionFusionError(
            f"{field_name} 값을 숫자로 변환할 수 없습니다: {value!r}"
        ) from exc

    if not math.isfinite(result):
        raise ProjectionFusionError(
            f"{field_name} 값은 유한한 숫자여야 합니다: {value!r}"
        )

    return result


def _normalize_projection_name(name: str) -> str:
    """투영 이름을 xy/xz/yz 형태로 정규화한다."""
    normalized = str(name).strip().lower()

    if normalized not in {"xy", "xz", "yz"}:
        raise ProjectionFusionError(
            f"지원하지 않는 투영 이름입니다: {name}"
        )

    return normalized


def _normalize_projection_paths(
    projection_paths: Mapping[
        str,
        Iterable[Sequence[float]],
    ],
) -> Dict[str, List[Point2D]]:
    """투영 경로 dict를 검증하고 정규화한다."""
    if not isinstance(projection_paths, Mapping):
        raise ProjectionFusionError(
            "projection_paths는 dict 형식이어야 합니다."
        )

    normalized: Dict[str, List[Point2D]] = {}

    for name, points in projection_paths.items():
        projection_name = _normalize_projection_name(name)

        try:
            clean_points = remove_consecutive_duplicates(points)

        except PathResampleError as exc:
            raise ProjectionFusionError(
                f"{projection_name.upper()} 경로 오류: {exc}"
            ) from exc

        if len(clean_points) >= 2:
            normalized[projection_name] = clean_points

    if "xy" not in normalized:
        raise ProjectionFusionError(
            "3D 경로를 만들려면 XY 기준 경로가 필요합니다."
        )

    return normalized


# ======================================================================
# 값 범위 및 축 변환
# ======================================================================
def _axis_range(
    points: Sequence[Point2D],
    axis_index: int,
) -> Tuple[float, float]:
    """경로 특정 축의 최솟값과 최댓값을 반환한다."""
    if not points:
        raise ProjectionFusionError(
            "축 범위를 계산할 경로가 없습니다."
        )

    values = [
        float(point[axis_index])
        for point in points
    ]

    return min(values), max(values)


def _map_value_between_ranges(
    value: float,
    source_min: float,
    source_max: float,
    target_min: float,
    target_max: float,
) -> float:
    """한 범위의 값을 다른 범위로 선형 변환한다."""
    source_span = source_max - source_min

    if abs(source_span) <= 1e-12:
        return (target_min + target_max) / 2.0

    ratio = (value - source_min) / source_span

    return target_min + ratio * (target_max - target_min)


def _clamp(
    value: float,
    minimum: float,
    maximum: float,
) -> float:
    """값을 지정 범위로 제한한다."""
    return max(minimum, min(maximum, value))


# ======================================================================
# 프로파일 보간
# ======================================================================
def _segment_contains_axis_value(
    start_value: float,
    end_value: float,
    query_value: float,
    tolerance: float = 1e-9,
) -> bool:
    """선분 축 범위 안에 query 값이 포함되는지 검사한다."""
    minimum = min(start_value, end_value) - tolerance
    maximum = max(start_value, end_value) + tolerance

    return minimum <= query_value <= maximum


def _interpolate_profile_candidates(
    profile_points: Sequence[Point2D],
    query_axis_value: float,
) -> List[float]:
    """프로파일에서 축 query에 대응하는 두 번째 좌표 후보를 찾는다.

    XZ 경로:
        첫 번째 값 = X
        두 번째 값 = Z

    YZ 경로:
        첫 번째 값 = Y
        두 번째 값 = Z

    외곽선처럼 동일한 X 또는 Y 위치에 여러 Z값이 존재할 수 있으므로
    하나 이상의 후보값을 반환한다.
    """
    candidates: List[float] = []

    for index in range(1, len(profile_points)):
        start_axis, start_height = profile_points[index - 1]
        end_axis, end_height = profile_points[index]

        if not _segment_contains_axis_value(
            start_axis,
            end_axis,
            query_axis_value,
        ):
            continue

        axis_delta = end_axis - start_axis

        if abs(axis_delta) <= 1e-12:
            # 수직 선분이면 두 끝점의 중간 고도를 후보로 사용
            candidates.append(
                (start_height + end_height) / 2.0
            )
            continue

        ratio = (
            query_axis_value - start_axis
        ) / axis_delta

        ratio = _clamp(ratio, 0.0, 1.0)

        height = (
            start_height
            + (end_height - start_height) * ratio
        )

        candidates.append(height)

    return candidates


def interpolate_profile_by_axis(
    profile_points: Iterable[Sequence[float]],
    query_axis_value: float,
    previous_height: Optional[float] = None,
    candidate_mode: str = "NEAREST_PREVIOUS",
) -> float:
    """XZ 또는 YZ 프로파일에서 고도를 구한다.

    Args:
        profile_points:
            [(axis, height), ...] 형식.

        query_axis_value:
            고도를 구할 X 또는 Y 값.

        previous_height:
            동일 축에 여러 높이 후보가 있을 때 이전 고도와 가장 가까운
            후보를 선택하기 위한 값.

        candidate_mode:
            NEAREST_PREVIOUS:
                이전 고도와 가장 가까운 후보 사용.

            AVERAGE:
                모든 후보의 평균 사용.

            MAX:
                가장 높은 후보 사용.

            MIN:
                가장 낮은 후보 사용.
    """
    clean_points = remove_consecutive_duplicates(
        profile_points
    )

    if len(clean_points) < 2:
        raise ProjectionFusionError(
            "고도 프로파일에는 최소 2개의 점이 필요합니다."
        )

    mode = str(
        candidate_mode or "NEAREST_PREVIOUS"
    ).strip().upper()

    valid_modes = {
        "NEAREST_PREVIOUS",
        "AVERAGE",
        "MAX",
        "MIN",
    }

    if mode not in valid_modes:
        raise ProjectionFusionError(
            "candidate_mode는 "
            "NEAREST_PREVIOUS / AVERAGE / MAX / MIN 중 하나여야 합니다."
        )

    axis_min, axis_max = _axis_range(
        clean_points,
        axis_index=0,
    )

    clamped_query = _clamp(
        query_axis_value,
        axis_min,
        axis_max,
    )

    candidates = _interpolate_profile_candidates(
        clean_points,
        clamped_query,
    )

    if not candidates:
        # 구간을 못 찾은 경우 가장 가까운 프로파일 점 사용
        nearest_point = min(
            clean_points,
            key=lambda point: abs(
                point[0] - clamped_query
            ),
        )

        return float(nearest_point[1])

    if len(candidates) == 1:
        return float(candidates[0])

    if mode == "AVERAGE":
        return sum(candidates) / len(candidates)

    if mode == "MAX":
        return max(candidates)

    if mode == "MIN":
        return min(candidates)

    if previous_height is None:
        return sum(candidates) / len(candidates)

    return min(
        candidates,
        key=lambda value: abs(
            value - previous_height
        ),
    )


# ======================================================================
# 고도 결합
# ======================================================================
def _combine_altitudes(
    xz_altitude: Optional[float],
    yz_altitude: Optional[float],
    altitude_source: str,
    xz_weight: float,
    fallback_altitude: float,
) -> float:
    """XZ 및 YZ에서 계산한 고도를 최종 고도로 결합한다."""
    source = _normalize_altitude_source(
        altitude_source
    )

    available = [
        value
        for value in (xz_altitude, yz_altitude)
        if value is not None
    ]

    if not available:
        return fallback_altitude

    if source == "XZ":
        if xz_altitude is not None:
            return xz_altitude

        return available[0]

    if source == "YZ":
        if yz_altitude is not None:
            return yz_altitude

        return available[0]

    if source == "AVERAGE":
        return sum(available) / len(available)

    if source == "MAX":
        return max(available)

    if source == "MIN":
        return min(available)

    # WEIGHTED
    if xz_altitude is None:
        return float(yz_altitude)

    if yz_altitude is None:
        return float(xz_altitude)

    weight = _clamp(
        float(xz_weight),
        0.0,
        1.0,
    )

    return (
        xz_altitude * weight
        + yz_altitude * (1.0 - weight)
    )


# ======================================================================
# SHARED_AXIS 방식
# ======================================================================
def _fuse_shared_axis(
    paths: Dict[str, List[Point2D]],
    target_count: int,
    xy_closed: bool,
    include_xy_closure: bool,
    altitude_source: str,
    xz_weight: float,
    base_altitude: float,
    minimum_altitude: float,
    auto_scale_shared_axes: bool,
    altitude_offset: float,
    candidate_mode: str,
) -> Dict[str, Any]:
    """공통 축 기반으로 투영 경로를 결합한다.

    XY의 X값을 XZ의 X축에 대응시키고,
    XY의 Y값을 YZ의 Y축에 대응시켜 Z를 계산한다.

    예:
        XY = 네모
        XZ = 세모

        최종 비행:
        - 위에서 보면 네모
        - 옆에서 보면 X 위치에 따라 세모 고도 변화
    """
    xy_points = resample_path(
        paths["xy"],
        target_count=target_count,
        closed=xy_closed,
        include_closure=include_xy_closure,
    )

    xz_points = paths.get("xz")
    yz_points = paths.get("yz")

    if xz_points is None and yz_points is None:
        raise ProjectionFusionError(
            "SHARED_AXIS 방식에서는 XZ 또는 YZ 고도 경로가 필요합니다."
        )

    xy_x_min, xy_x_max = _axis_range(
        xy_points,
        axis_index=0,
    )

    xy_y_min, xy_y_max = _axis_range(
        xy_points,
        axis_index=1,
    )

    if xz_points:
        xz_x_min, xz_x_max = _axis_range(
            xz_points,
            axis_index=0,
        )
    else:
        xz_x_min = xz_x_max = 0.0

    if yz_points:
        yz_y_min, yz_y_max = _axis_range(
            yz_points,
            axis_index=0,
        )
    else:
        yz_y_min = yz_y_max = 0.0

    local_points: List[Point3D] = []

    previous_xz_height: Optional[float] = None
    previous_yz_height: Optional[float] = None

    xz_heights: List[Optional[float]] = []
    yz_heights: List[Optional[float]] = []

    for east, north in xy_points:
        xz_altitude: Optional[float] = None
        yz_altitude: Optional[float] = None

        if xz_points:
            query_x = east

            if auto_scale_shared_axes:
                query_x = _map_value_between_ranges(
                    value=east,
                    source_min=xy_x_min,
                    source_max=xy_x_max,
                    target_min=xz_x_min,
                    target_max=xz_x_max,
                )

            xz_altitude = interpolate_profile_by_axis(
                profile_points=xz_points,
                query_axis_value=query_x,
                previous_height=previous_xz_height,
                candidate_mode=candidate_mode,
            )

            previous_xz_height = xz_altitude

        if yz_points:
            query_y = north

            if auto_scale_shared_axes:
                query_y = _map_value_between_ranges(
                    value=north,
                    source_min=xy_y_min,
                    source_max=xy_y_max,
                    target_min=yz_y_min,
                    target_max=yz_y_max,
                )

            yz_altitude = interpolate_profile_by_axis(
                profile_points=yz_points,
                query_axis_value=query_y,
                previous_height=previous_yz_height,
                candidate_mode=candidate_mode,
            )

            previous_yz_height = yz_altitude

        combined_altitude = _combine_altitudes(
            xz_altitude=xz_altitude,
            yz_altitude=yz_altitude,
            altitude_source=altitude_source,
            xz_weight=xz_weight,
            fallback_altitude=base_altitude,
        )

        combined_altitude += altitude_offset

        combined_altitude = max(
            minimum_altitude,
            combined_altitude,
        )

        local_points.append(
            (
                float(east),
                float(north),
                float(combined_altitude),
            )
        )

        xz_heights.append(xz_altitude)
        yz_heights.append(yz_altitude)

    return {
        "local_points": local_points,
        "resampled_paths": {
            "xy": xy_points,
            "xz": list(xz_points or []),
            "yz": list(yz_points or []),
        },
        "altitude_profiles": {
            "xz": xz_heights,
            "yz": yz_heights,
        },
    }


# ======================================================================
# PROGRESS 방식
# ======================================================================
def _fuse_progress(
    paths: Dict[str, List[Point2D]],
    target_count: int,
    xy_closed: bool,
    xz_closed: bool,
    yz_closed: bool,
    include_xy_closure: bool,
    altitude_source: str,
    xz_weight: float,
    base_altitude: float,
    minimum_altitude: float,
    altitude_offset: float,
) -> Dict[str, Any]:
    """경로 진행도 기준으로 XY/XZ/YZ를 결합한다.

    모든 경로를 같은 개수로 재샘플링한 후,
    같은 index를 같은 비행 시점으로 본다.

    최종 X, Y는 XY 경로를 사용하고,
    Z는 XZ 또는 YZ 경로의 두 번째 좌표를 사용한다.
    """
    xy_points = resample_path(
        paths["xy"],
        target_count=target_count,
        closed=xy_closed,
        include_closure=include_xy_closure,
    )

    xz_points: Optional[List[Point2D]] = None
    yz_points: Optional[List[Point2D]] = None

    if "xz" in paths:
        xz_points = resample_path(
            paths["xz"],
            target_count=target_count,
            closed=xz_closed,
            include_closure=False,
        )

    if "yz" in paths:
        yz_points = resample_path(
            paths["yz"],
            target_count=target_count,
            closed=yz_closed,
            include_closure=False,
        )

    if xz_points is None and yz_points is None:
        raise ProjectionFusionError(
            "PROGRESS 방식에서는 XZ 또는 YZ 고도 경로가 필요합니다."
        )

    local_points: List[Point3D] = []
    xz_heights: List[Optional[float]] = []
    yz_heights: List[Optional[float]] = []

    for index, (east, north) in enumerate(xy_points):
        xz_altitude = (
            float(xz_points[index][1])
            if xz_points is not None
            else None
        )

        yz_altitude = (
            float(yz_points[index][1])
            if yz_points is not None
            else None
        )

        combined_altitude = _combine_altitudes(
            xz_altitude=xz_altitude,
            yz_altitude=yz_altitude,
            altitude_source=altitude_source,
            xz_weight=xz_weight,
            fallback_altitude=base_altitude,
        )

        combined_altitude += altitude_offset

        combined_altitude = max(
            minimum_altitude,
            combined_altitude,
        )

        local_points.append(
            (
                float(east),
                float(north),
                float(combined_altitude),
            )
        )

        xz_heights.append(xz_altitude)
        yz_heights.append(yz_altitude)

    return {
        "local_points": local_points,
        "resampled_paths": {
            "xy": xy_points,
            "xz": list(xz_points or []),
            "yz": list(yz_points or []),
        },
        "altitude_profiles": {
            "xz": xz_heights,
            "yz": yz_heights,
        },
    }


# ======================================================================
# 결과 분석
# ======================================================================
def _calculate_3d_distance(
    first: Point3D,
    second: Point3D,
) -> float:
    """두 로컬 3D 좌표 사이의 거리를 계산한다."""
    dx = second[0] - first[0]
    dy = second[1] - first[1]
    dz = second[2] - first[2]

    return math.sqrt(
        dx * dx
        + dy * dy
        + dz * dz
    )


def _build_diagnostics(
    local_points: Sequence[Point3D],
    fusion_mode: str,
    altitude_source: str,
) -> Dict[str, Any]:
    """결합 결과의 통계 정보를 생성한다."""
    if not local_points:
        return {
            "point_count": 0,
            "fusion_mode": fusion_mode,
            "altitude_source": altitude_source,
        }

    east_values = [
        point[0]
        for point in local_points
    ]

    north_values = [
        point[1]
        for point in local_points
    ]

    altitude_values = [
        point[2]
        for point in local_points
    ]

    total_distance = 0.0
    maximum_segment_distance = 0.0
    maximum_altitude_change = 0.0

    for index in range(1, len(local_points)):
        segment_distance = _calculate_3d_distance(
            local_points[index - 1],
            local_points[index],
        )

        altitude_change = abs(
            local_points[index][2]
            - local_points[index - 1][2]
        )

        total_distance += segment_distance

        maximum_segment_distance = max(
            maximum_segment_distance,
            segment_distance,
        )

        maximum_altitude_change = max(
            maximum_altitude_change,
            altitude_change,
        )

    return {
        "point_count": len(local_points),
        "fusion_mode": fusion_mode,
        "altitude_source": altitude_source,

        "min_east_m": min(east_values),
        "max_east_m": max(east_values),

        "min_north_m": min(north_values),
        "max_north_m": max(north_values),

        "min_altitude_m": min(altitude_values),
        "max_altitude_m": max(altitude_values),
        "average_altitude_m": (
            sum(altitude_values)
            / len(altitude_values)
        ),

        "total_3d_distance_m": total_distance,
        "maximum_segment_distance_m": maximum_segment_distance,
        "maximum_altitude_change_m": maximum_altitude_change,
    }


def build_result_projections(
    local_points: Iterable[Sequence[float]],
) -> Dict[str, List[Point2D]]:
    """최종 3D 경로를 다시 XY/XZ/YZ 평면으로 투영한다.

    3D Preview 창에서 실제 결합 결과가 각 방향에서
    어떻게 보이는지 확인할 때 사용한다.
    """
    xy: List[Point2D] = []
    xz: List[Point2D] = []
    yz: List[Point2D] = []

    for point in local_points:
        if len(point) < 3:
            continue

        east = float(point[0])
        north = float(point[1])
        altitude = float(point[2])

        xy.append((east, north))
        xz.append((east, altitude))
        yz.append((north, altitude))

    return {
        "xy": xy,
        "xz": xz,
        "yz": yz,
    }


# ======================================================================
# 공개 결합 함수
# ======================================================================
def fuse_projection_paths(
    projection_paths: Mapping[
        str,
        Iterable[Sequence[float]],
    ],
    target_count: int = DEFAULT_TARGET_COUNT,
    fusion_mode: str = "SHARED_AXIS",
    altitude_source: str = "XZ",
    xz_weight: float = 0.5,
    base_altitude: float = DEFAULT_BASE_ALTITUDE,
    minimum_altitude: float = DEFAULT_MINIMUM_ALTITUDE,
    altitude_offset: float = 0.0,
    xy_closed: bool = True,
    xz_closed: bool = False,
    yz_closed: bool = False,
    include_xy_closure: bool = False,
    auto_scale_shared_axes: bool = True,
    candidate_mode: str = "NEAREST_PREVIOUS",
) -> Dict[str, Any]:
    """XY/XZ/YZ 경로를 하나의 3D 경로로 결합한다.

    Args:
        projection_paths:
            {
                "xy": [(east, north), ...],
                "xz": [(east, altitude), ...],
                "yz": [(north, altitude), ...],
            }

        target_count:
            생성할 3D Waypoint 개수.

        fusion_mode:
            SHARED_AXIS:
                XY의 X/Y 위치에 대응하는 XZ/YZ 고도를 계산한다.

            PROGRESS:
                같은 index를 같은 비행 진행 시점으로 간주한다.

        altitude_source:
            XZ:
                XZ 고도를 우선 사용한다.

            YZ:
                YZ 고도를 우선 사용한다.

            AVERAGE:
                XZ와 YZ 고도의 평균을 사용한다.

            WEIGHTED:
                xz_weight에 따라 가중 평균한다.

            MAX:
                더 높은 고도를 사용한다.

            MIN:
                더 낮은 고도를 사용한다.

        xz_weight:
            WEIGHTED 방식에서 XZ 고도 비율.
            0.0~1.0 범위.

        base_altitude:
            고도 경로가 없을 때 사용할 기본값.

        minimum_altitude:
            결과 Waypoint에 허용할 최소 고도.

        altitude_offset:
            계산된 모든 고도에 추가할 값.

        xy_closed:
            상단 XY 경로가 닫힌 경로인지 여부.

        include_xy_closure:
            마지막 Waypoint를 시작점과 동일하게 만들지 여부.

        auto_scale_shared_axes:
            SHARED_AXIS 방식에서 XY의 X/Y 범위를
            XZ/YZ의 공통 축 범위로 자동 대응할지 여부.

        candidate_mode:
            프로파일에서 동일한 축 위치에 여러 고도가 존재할 때
            어떤 후보를 선택할지 지정한다.

    Returns:
        {
            "local_points": [(east, north, up), ...],
            "projection_paths": 원본 정규화 경로,
            "resampled_paths": 결합에 사용한 경로,
            "result_projections": 최종 3D 경로의 XY/XZ/YZ 투영,
            "altitude_profiles": XZ/YZ 고도 목록,
            "diagnostics": 통계 정보,
            "settings": 결합 설정
        }
    """
    try:
        target_count = int(target_count)

    except (TypeError, ValueError) as exc:
        raise ProjectionFusionError(
            f"target_count가 정수가 아닙니다: {target_count!r}"
        ) from exc

    if target_count < 2:
        raise ProjectionFusionError(
            "target_count는 최소 2 이상이어야 합니다."
        )

    if target_count > 200:
        raise ProjectionFusionError(
            "target_count는 200 이하로 설정해야 합니다."
        )

    mode = _normalize_mode(fusion_mode)

    normalized_altitude_source = _normalize_altitude_source(
        altitude_source
    )

    base_altitude = _to_float(
        base_altitude,
        "base_altitude",
    )

    minimum_altitude = _to_float(
        minimum_altitude,
        "minimum_altitude",
    )

    altitude_offset = _to_float(
        altitude_offset,
        "altitude_offset",
    )

    xz_weight = _to_float(
        xz_weight,
        "xz_weight",
    )

    if minimum_altitude <= 0:
        raise ProjectionFusionError(
            "minimum_altitude는 0보다 커야 합니다."
        )

    paths = _normalize_projection_paths(
        projection_paths
    )

    if mode == "SHARED_AXIS":
        fusion_result = _fuse_shared_axis(
            paths=paths,
            target_count=target_count,
            xy_closed=xy_closed,
            include_xy_closure=include_xy_closure,
            altitude_source=normalized_altitude_source,
            xz_weight=xz_weight,
            base_altitude=base_altitude,
            minimum_altitude=minimum_altitude,
            auto_scale_shared_axes=auto_scale_shared_axes,
            altitude_offset=altitude_offset,
            candidate_mode=candidate_mode,
        )

    else:
        fusion_result = _fuse_progress(
            paths=paths,
            target_count=target_count,
            xy_closed=xy_closed,
            xz_closed=xz_closed,
            yz_closed=yz_closed,
            include_xy_closure=include_xy_closure,
            altitude_source=normalized_altitude_source,
            xz_weight=xz_weight,
            base_altitude=base_altitude,
            minimum_altitude=minimum_altitude,
            altitude_offset=altitude_offset,
        )

    local_points = fusion_result["local_points"]

    diagnostics = _build_diagnostics(
        local_points=local_points,
        fusion_mode=mode,
        altitude_source=normalized_altitude_source,
    )

    result_projections = build_result_projections(
        local_points
    )

    return {
        "local_points": local_points,

        "projection_paths": {
            name: list(points)
            for name, points in paths.items()
        },

        "resampled_paths": fusion_result[
            "resampled_paths"
        ],

        "result_projections": result_projections,

        "altitude_profiles": fusion_result[
            "altitude_profiles"
        ],

        "diagnostics": diagnostics,

        "settings": {
            "target_count": target_count,
            "fusion_mode": mode,
            "altitude_source": normalized_altitude_source,
            "xz_weight": xz_weight,
            "base_altitude": base_altitude,
            "minimum_altitude": minimum_altitude,
            "altitude_offset": altitude_offset,
            "xy_closed": bool(xy_closed),
            "xz_closed": bool(xz_closed),
            "yz_closed": bool(yz_closed),
            "include_xy_closure": bool(
                include_xy_closure
            ),
            "auto_scale_shared_axes": bool(
                auto_scale_shared_axes
            ),
            "candidate_mode": str(
                candidate_mode
            ).upper(),
        },
    }


# ======================================================================
# 샘플 경로
# ======================================================================
def create_square_triangle_sample(
    size_m: float = 40.0,
    minimum_altitude_m: float = 10.0,
    maximum_altitude_m: float = 30.0,
) -> Dict[str, List[Point2D]]:
    """테스트용 상단 네모 + 측면 세모 경로를 생성한다.

    XY:
        상단에서 보이는 네모.

    XZ:
        측면에서 보이는 세모 형태의 고도 프로파일.

    YZ:
        기본적으로 생성하지 않는다.
    """
    size_m = _to_float(
        size_m,
        "size_m",
    )

    minimum_altitude_m = _to_float(
        minimum_altitude_m,
        "minimum_altitude_m",
    )

    maximum_altitude_m = _to_float(
        maximum_altitude_m,
        "maximum_altitude_m",
    )

    if size_m <= 0:
        raise ProjectionFusionError(
            "size_m은 0보다 커야 합니다."
        )

    if minimum_altitude_m <= 0:
        raise ProjectionFusionError(
            "minimum_altitude_m은 0보다 커야 합니다."
        )

    if maximum_altitude_m <= minimum_altitude_m:
        raise ProjectionFusionError(
            "maximum_altitude_m은 minimum_altitude_m보다 커야 합니다."
        )

    half_size = size_m / 2.0

    xy = [
        (-half_size, -half_size),
        (half_size, -half_size),
        (half_size, half_size),
        (-half_size, half_size),
    ]

    xz = [
        (-half_size, minimum_altitude_m),
        (0.0, maximum_altitude_m),
        (half_size, minimum_altitude_m),
    ]

    return {
        "xy": xy,
        "xz": xz,
    }