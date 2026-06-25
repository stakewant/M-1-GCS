"""Image point → Geo point 변환 모듈.

Image-to-Path에서 추출한 외곽선 픽셀 좌표를
현재 지도 중심 기준의 위도/경도 경로로 변환한다.
"""

import math
from typing import Iterable, List, Sequence, Tuple


GeoPoint = Tuple[float, float]
PixelPoint = Tuple[float, float]


def _simplify_pixel_points(points: List[PixelPoint], min_pixel_distance: float = 4.0) -> List[PixelPoint]:
    if not points:
        return []

    simplified = [points[0]]

    for x, y in points[1:]:
        px, py = simplified[-1]
        dx = x - px
        dy = y - py

        if (dx * dx + dy * dy) >= min_pixel_distance * min_pixel_distance:
            simplified.append((x, y))

    if simplified[-1] != points[-1]:
        simplified.append(points[-1])

    return simplified


def _limit_points_evenly(points: List[PixelPoint], max_points: int = 70) -> List[PixelPoint]:
    if not points:
        return []

    if len(points) <= max_points:
        return points

    if max_points <= 1:
        return [points[0]]

    step = (len(points) - 1) / float(max_points - 1)

    limited = []
    used = set()

    for i in range(max_points):
        idx = int(round(i * step))

        if idx < 0:
            idx = 0
        if idx >= len(points):
            idx = len(points) - 1

        if idx not in used:
            limited.append(points[idx])
            used.add(idx)

    if limited[0] != points[0]:
        limited.insert(0, points[0])

    if limited[-1] != points[-1]:
        limited.append(points[-1])

    return limited


def _close_outline_if_needed(points: List[PixelPoint]) -> List[PixelPoint]:
    """외곽선 경로가 끊겨 있으면 첫 점으로 다시 닫는다."""
    if len(points) < 3:
        return points

    first = points[0]
    last = points[-1]

    dx = first[0] - last[0]
    dy = first[1] - last[1]

    if (dx * dx + dy * dy) > 4.0:
        return points + [first]

    return points


def convert_image_points_to_geo_points(
    image_points: Iterable[Sequence[float]],
    center_lat: float,
    center_lon: float,
    width_m: float,
    max_points: int = 70,
    min_pixel_distance: float = 4.0,
    close_outline: bool = True,
) -> List[GeoPoint]:
    """이미지 외곽선 좌표를 지도 중심 기준 geo point로 변환한다.

    Args:
        image_points: 이미지에서 추출한 픽셀 좌표 목록
        center_lat: 지도 중심 위도
        center_lon: 지도 중심 경도
        width_m: 지도 위에 배치할 이미지 경로의 가로 길이(m)
        max_points: 최종 waypoint 개수 제한
        min_pixel_distance: 이미지 픽셀 기준 최소 거리
        close_outline: 외곽선을 닫힌 경로로 만들지 여부
    """

    points: List[PixelPoint] = [
        (float(point[0]), float(point[1]))
        for point in image_points
        if len(point) >= 2
    ]

    if len(points) < 2:
        return []

    if width_m <= 0:
        raise ValueError("width_m은 0보다 커야 합니다.")

    points = _simplify_pixel_points(points, min_pixel_distance=min_pixel_distance)
    points = _limit_points_evenly(points, max_points=max_points)

    if close_outline:
        points = _close_outline_if_needed(points)

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]

    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)

    pixel_w = max(max_x - min_x, 1.0)
    pixel_h = max(max_y - min_y, 1.0)

    meter_per_pixel = width_m / pixel_w

    center_x = (min_x + max_x) / 2.0
    center_y = (min_y + max_y) / 2.0

    lat_meter = 111_320.0
    lon_meter = 111_320.0 * max(0.1, math.cos(math.radians(center_lat)))

    geo_points: List[GeoPoint] = []

    for x, y in points:
        dx_m = (x - center_x) * meter_per_pixel
        dy_m = (center_y - y) * meter_per_pixel

        lat = center_lat + (dy_m / lat_meter)
        lon = center_lon + (dx_m / lon_meter)

        geo_points.append((lat, lon))

    return geo_points