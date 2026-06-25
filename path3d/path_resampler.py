"""3축 투영 경로 재샘플링 모듈.

XY, XZ, YZ 평면에 그려진 경로의 점 개수를 동일하게 맞춘다.

단순히 배열의 일부 점을 선택하는 것이 아니라, 경로의 누적 길이를
기준으로 일정한 간격의 점을 다시 생성한다. 따라서 사용자가 마우스를
빠르게 또는 느리게 움직였더라도 결과 Waypoint가 특정 구간에 과도하게
몰리는 현상을 줄일 수 있다.

지원 기능:
- 연속 중복점 제거
- 열린 경로 재샘플링
- 닫힌 경로 재샘플링
- 경로 길이 계산
- XY / XZ / YZ 투영 경로 일괄 재샘플링
- 특정 축의 값만 진행도 프로파일로 추출

좌표 형식:
    XY: [(x, y), ...]
    XZ: [(x, z), ...]
    YZ: [(y, z), ...]
"""

from __future__ import annotations

import math
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


# ----------------------------------------------------------------------
# 타입 정의
# ----------------------------------------------------------------------
Point2D = Tuple[float, float]
ProjectionPathMap = Dict[str, List[Point2D]]


# ----------------------------------------------------------------------
# 기본 설정
# ----------------------------------------------------------------------
DEFAULT_TARGET_COUNT = 40
DEFAULT_DUPLICATE_TOLERANCE = 1e-9

VALID_PROJECTION_NAMES = {
    "xy",
    "xz",
    "yz",
}


class PathResampleError(ValueError):
    """경로 재샘플링 과정에서 발생하는 입력 오류."""


# ======================================================================
# 기본 좌표 변환 및 검증
# ======================================================================
def _to_float_point(point: Sequence[float]) -> Point2D:
    """입력 좌표를 float 기반 2차원 점으로 변환한다."""
    if not isinstance(point, (list, tuple)):
        raise PathResampleError(
            f"경로 점은 list 또는 tuple이어야 합니다: {point!r}"
        )

    if len(point) < 2:
        raise PathResampleError(
            f"경로 점에는 두 개의 좌표값이 필요합니다: {point!r}"
        )

    try:
        first = float(point[0])
        second = float(point[1])

    except (TypeError, ValueError) as exc:
        raise PathResampleError(
            f"경로 좌표를 숫자로 변환할 수 없습니다: {point!r}"
        ) from exc

    if not math.isfinite(first) or not math.isfinite(second):
        raise PathResampleError(
            f"경로 좌표는 유한한 숫자여야 합니다: {point!r}"
        )

    return first, second


def normalize_points(
    points: Iterable[Sequence[float]],
) -> List[Point2D]:
    """점 목록을 검증하고 float tuple 목록으로 변환한다."""
    if points is None:
        raise PathResampleError("경로 데이터가 없습니다.")

    normalized: List[Point2D] = []

    for point in points:
        normalized.append(_to_float_point(point))

    return normalized


# ======================================================================
# 거리 계산
# ======================================================================
def point_distance(
    first: Point2D,
    second: Point2D,
) -> float:
    """두 2차원 점 사이의 유클리드 거리를 반환한다."""
    dx = second[0] - first[0]
    dy = second[1] - first[1]

    return math.hypot(dx, dy)


def points_are_close(
    first: Point2D,
    second: Point2D,
    tolerance: float = DEFAULT_DUPLICATE_TOLERANCE,
) -> bool:
    """두 점이 허용 오차 이내로 동일한지 반환한다."""
    return point_distance(first, second) <= tolerance


def calculate_path_length(
    points: Iterable[Sequence[float]],
    closed: bool = False,
) -> float:
    """경로 전체 길이를 계산한다.

    Args:
        points:
            2차원 경로 점 목록.

        closed:
            True이면 마지막 점에서 첫 번째 점으로 돌아가는 구간을
            경로 길이에 포함한다.
    """
    normalized = remove_consecutive_duplicates(points)

    if len(normalized) < 2:
        return 0.0

    total_length = 0.0

    for index in range(1, len(normalized)):
        total_length += point_distance(
            normalized[index - 1],
            normalized[index],
        )

    if closed and not points_are_close(
        normalized[0],
        normalized[-1],
    ):
        total_length += point_distance(
            normalized[-1],
            normalized[0],
        )

    return total_length


# ======================================================================
# 중복점 제거
# ======================================================================
def remove_consecutive_duplicates(
    points: Iterable[Sequence[float]],
    tolerance: float = DEFAULT_DUPLICATE_TOLERANCE,
) -> List[Point2D]:
    """연속해서 나타나는 중복 좌표를 제거한다.

    경로 중간에 같은 위치를 다시 통과하는 것은 유지한다.
    바로 이전 점과 사실상 같은 점만 제거한다.
    """
    normalized = normalize_points(points)

    if not normalized:
        return []

    result = [normalized[0]]

    for point in normalized[1:]:
        if not points_are_close(
            result[-1],
            point,
            tolerance=tolerance,
        ):
            result.append(point)

    return result


def remove_duplicate_closing_point(
    points: List[Point2D],
    tolerance: float = DEFAULT_DUPLICATE_TOLERANCE,
) -> List[Point2D]:
    """닫힌 경로의 마지막 점이 첫 점과 같으면 마지막 점을 제거한다.

    내부 계산에서 경로 시작점이 두 번 포함되는 문제를 방지한다.
    """
    if len(points) < 2:
        return list(points)

    result = list(points)

    if points_are_close(
        result[0],
        result[-1],
        tolerance=tolerance,
    ):
        result.pop()

    return result


# ======================================================================
# 누적 길이 계산
# ======================================================================
def _build_working_path(
    points: Iterable[Sequence[float]],
    closed: bool,
) -> List[Point2D]:
    """재샘플링 계산에 사용할 경로를 생성한다."""
    clean_points = remove_consecutive_duplicates(points)

    if closed:
        clean_points = remove_duplicate_closing_point(
            clean_points
        )

    if len(clean_points) < 2:
        raise PathResampleError(
            "재샘플링하려면 서로 다른 점이 최소 2개 필요합니다."
        )

    working_points = list(clean_points)

    if closed:
        working_points.append(clean_points[0])

    return working_points


def _calculate_cumulative_lengths(
    points: Sequence[Point2D],
) -> List[float]:
    """각 점까지의 누적 경로 길이를 계산한다."""
    if not points:
        return []

    cumulative = [0.0]
    total = 0.0

    for index in range(1, len(points)):
        segment_length = point_distance(
            points[index - 1],
            points[index],
        )

        total += segment_length
        cumulative.append(total)

    return cumulative


# ======================================================================
# 선형 보간
# ======================================================================
def _interpolate_point(
    start: Point2D,
    end: Point2D,
    ratio: float,
) -> Point2D:
    """두 점 사이의 좌표를 선형 보간한다."""
    ratio = max(0.0, min(1.0, float(ratio)))

    first = start[0] + (end[0] - start[0]) * ratio
    second = start[1] + (end[1] - start[1]) * ratio

    return first, second


def _point_at_distance(
    points: Sequence[Point2D],
    cumulative_lengths: Sequence[float],
    target_distance: float,
) -> Point2D:
    """경로 시작점에서 지정된 누적 거리에 해당하는 점을 구한다."""
    if not points:
        raise PathResampleError("보간할 경로가 없습니다.")

    if len(points) != len(cumulative_lengths):
        raise PathResampleError(
            "경로 점과 누적 길이 데이터의 개수가 일치하지 않습니다."
        )

    if target_distance <= 0.0:
        return points[0]

    total_length = cumulative_lengths[-1]

    if target_distance >= total_length:
        return points[-1]

    for index in range(1, len(cumulative_lengths)):
        segment_end_distance = cumulative_lengths[index]

        if target_distance <= segment_end_distance:
            segment_start_distance = cumulative_lengths[index - 1]
            segment_length = (
                segment_end_distance - segment_start_distance
            )

            if segment_length <= 0.0:
                return points[index]

            ratio = (
                target_distance - segment_start_distance
            ) / segment_length

            return _interpolate_point(
                points[index - 1],
                points[index],
                ratio,
            )

    return points[-1]


# ======================================================================
# 경로 재샘플링
# ======================================================================
def resample_path(
    points: Iterable[Sequence[float]],
    target_count: int = DEFAULT_TARGET_COUNT,
    closed: bool = False,
    include_closure: bool = False,
) -> List[Point2D]:
    """경로를 누적 길이 기준으로 동일 간격 재샘플링한다.

    Args:
        points:
            원본 2차원 경로.

        target_count:
            반환할 점의 개수.

        closed:
            True이면 마지막 점과 시작점을 연결한 닫힌 경로로 처리한다.

        include_closure:
            닫힌 경로일 때 마지막 반환점을 첫 번째 점과 동일하게
            만들어 경로 폐쇄점을 명시적으로 포함할지 여부.

            False:
                반환 점 개수 전체가 서로 다른 진행 위치를 가진다.
                실제 3D Waypoint 결합에는 이 방식을 권장한다.

            True:
                마지막 점이 시작점과 같아진다.
                지도에서 폐쇄된 경로를 명확히 표시할 때 사용할 수 있다.

    Returns:
        target_count개의 재샘플링 좌표.
    """
    try:
        target_count = int(target_count)

    except (TypeError, ValueError) as exc:
        raise PathResampleError(
            f"target_count가 정수가 아닙니다: {target_count!r}"
        ) from exc

    if target_count < 2:
        raise PathResampleError(
            "target_count는 최소 2 이상이어야 합니다."
        )

    if closed and target_count < 3:
        raise PathResampleError(
            "닫힌 경로는 최소 3개의 점이 필요합니다."
        )

    working_points = _build_working_path(
        points,
        closed=closed,
    )

    cumulative_lengths = _calculate_cumulative_lengths(
        working_points
    )

    total_length = cumulative_lengths[-1]

    if total_length <= 0.0:
        raise PathResampleError(
            "경로 전체 길이가 0이므로 재샘플링할 수 없습니다."
        )

    target_distances: List[float] = []

    if closed and not include_closure:
        # 마지막 점이 첫 번째 점과 겹치지 않도록 전체 둘레를
        # target_count개의 서로 다른 위치로 나눈다.
        interval = total_length / float(target_count)

        target_distances = [
            interval * index
            for index in range(target_count)
        ]

    else:
        # 열린 경로 또는 폐쇄점 포함 방식.
        # 첫 번째 점과 마지막 점을 모두 정확히 보존한다.
        interval = total_length / float(target_count - 1)

        target_distances = [
            interval * index
            for index in range(target_count)
        ]

        target_distances[-1] = total_length

    sampled_points = [
        _point_at_distance(
            working_points,
            cumulative_lengths,
            target_distance,
        )
        for target_distance in target_distances
    ]

    if closed and include_closure:
        sampled_points[-1] = sampled_points[0]

    return sampled_points


# ======================================================================
# 투영 경로 묶음 재샘플링
# ======================================================================
def resample_projection_paths(
    projection_paths: Mapping[
        str,
        Iterable[Sequence[float]],
    ],
    target_count: int = DEFAULT_TARGET_COUNT,
    closed_flags: Optional[Mapping[str, bool]] = None,
    include_closure: bool = False,
    require_all: bool = False,
) -> ProjectionPathMap:
    """XY, XZ, YZ 투영 경로를 같은 점 개수로 재샘플링한다.

    Args:
        projection_paths:
            다음 형식의 투영 경로 데이터.

            {
                "xy": [(x, y), ...],
                "xz": [(x, z), ...],
                "yz": [(y, z), ...],
            }

        target_count:
            각 투영 경로의 최종 점 개수.

        closed_flags:
            투영별 닫힌 경로 여부.

            예:
            {
                "xy": True,
                "xz": False,
                "yz": False,
            }

        include_closure:
            닫힌 경로에서 마지막 점을 시작점과 동일하게 포함할지 여부.

        require_all:
            True이면 XY, XZ, YZ 세 경로가 모두 있어야 한다.
            False이면 존재하는 경로만 처리한다.

    Returns:
        각 경로가 target_count개의 점을 가진 dict.
    """
    if not isinstance(projection_paths, Mapping):
        raise PathResampleError(
            "projection_paths는 dict 형태여야 합니다."
        )

    normalized_input = {
        str(name).lower().strip(): points
        for name, points in projection_paths.items()
    }

    if require_all:
        missing_names = VALID_PROJECTION_NAMES.difference(
            normalized_input.keys()
        )

        if missing_names:
            missing_text = ", ".join(sorted(missing_names))

            raise PathResampleError(
                f"필수 투영 경로가 없습니다: {missing_text}"
            )

    normalized_closed_flags = {
        str(name).lower().strip(): bool(value)
        for name, value in (closed_flags or {}).items()
    }

    result: ProjectionPathMap = {}

    for projection_name in ("xy", "xz", "yz"):
        if projection_name not in normalized_input:
            continue

        projection_points = normalized_input[
            projection_name
        ]

        clean_points = remove_consecutive_duplicates(
            projection_points
        )

        if len(clean_points) < 2:
            if require_all:
                raise PathResampleError(
                    f"{projection_name.upper()} 경로의 "
                    "유효한 점이 2개 미만입니다."
                )

            continue

        result[projection_name] = resample_path(
            points=clean_points,
            target_count=target_count,
            closed=normalized_closed_flags.get(
                projection_name,
                False,
            ),
            include_closure=include_closure,
        )

    if not result:
        raise PathResampleError(
            "재샘플링할 수 있는 투영 경로가 없습니다."
        )

    return result


# ======================================================================
# 진행도에 따른 축 값 추출
# ======================================================================
def extract_axis_profile(
    points: Iterable[Sequence[float]],
    axis_index: int,
    target_count: int = DEFAULT_TARGET_COUNT,
    closed: bool = False,
    include_closure: bool = False,
) -> List[float]:
    """재샘플링된 경로에서 특정 좌표축 값만 추출한다.

    예:
        XZ 경로에서 Z값만 추출:

        z_profile = extract_axis_profile(
            xz_points,
            axis_index=1,
            target_count=40,
        )

    Args:
        axis_index:
            0이면 첫 번째 좌표,
            1이면 두 번째 좌표.
    """
    if axis_index not in (0, 1):
        raise PathResampleError(
            "axis_index는 0 또는 1이어야 합니다."
        )

    sampled = resample_path(
        points=points,
        target_count=target_count,
        closed=closed,
        include_closure=include_closure,
    )

    return [
        point[axis_index]
        for point in sampled
    ]


# ======================================================================
# 경로 진행도 생성
# ======================================================================
def create_progress_values(
    count: int,
    include_endpoint: bool = True,
) -> List[float]:
    """점 개수에 대응하는 0.0~1.0 진행도 목록을 생성한다.

    열린 경로:
        [0.0, ..., 1.0]

    닫힌 경로의 중복 끝점 제외:
        [0.0, ..., 1.0 미만]
    """
    try:
        count = int(count)

    except (TypeError, ValueError) as exc:
        raise PathResampleError(
            f"count가 정수가 아닙니다: {count!r}"
        ) from exc

    if count < 2:
        raise PathResampleError(
            "진행도 생성에는 최소 2개의 점이 필요합니다."
        )

    if include_endpoint:
        denominator = float(count - 1)

        return [
            index / denominator
            for index in range(count)
        ]

    denominator = float(count)

    return [
        index / denominator
        for index in range(count)
    ]


# ======================================================================
# 디버깅 및 통계
# ======================================================================
def summarize_path(
    points: Iterable[Sequence[float]],
    closed: bool = False,
) -> Dict[str, float]:
    """경로의 간단한 통계 정보를 반환한다."""
    clean_points = remove_consecutive_duplicates(
        points
    )

    if not clean_points:
        return {
            "point_count": 0,
            "length": 0.0,
            "min_first_axis": 0.0,
            "max_first_axis": 0.0,
            "min_second_axis": 0.0,
            "max_second_axis": 0.0,
        }

    first_axis_values = [
        point[0]
        for point in clean_points
    ]

    second_axis_values = [
        point[1]
        for point in clean_points
    ]

    return {
        "point_count": len(clean_points),
        "length": calculate_path_length(
            clean_points,
            closed=closed,
        ),
        "min_first_axis": min(first_axis_values),
        "max_first_axis": max(first_axis_values),
        "min_second_axis": min(second_axis_values),
        "max_second_axis": max(second_axis_values),
    }