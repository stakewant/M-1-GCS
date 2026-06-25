"""Draw Path 분석 모듈.

화면에 그린 픽셀 경로를 지도 좌표로 변환하고,
총 거리 / waypoint 수 / bounds 정보를 계산한다.

수정 사항:
- 너무 촘촘한 점 제거
- 최대 waypoint 수 제한
- START / END는 보존
"""

import math


EARTH_RADIUS_M = 6371000.0


def haversine_distance_m(lat1, lon1, lat2, lon2):
    """두 위도/경도 좌표 사이의 거리(m)를 계산한다."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)

    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    )

    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    return EARTH_RADIUS_M * c


def simplify_pixel_points(points, min_pixel_distance=30):
    """너무 가까운 픽셀 점을 제거한다."""
    if not points:
        return []

    simplified = [points[0]]

    for x, y in points[1:]:
        prev_x, prev_y = simplified[-1]

        dx = x - prev_x
        dy = y - prev_y

        if (dx * dx + dy * dy) >= min_pixel_distance * min_pixel_distance:
            simplified.append((x, y))

    # 마지막 점 보존
    if simplified[-1] != points[-1]:
        simplified.append(points[-1])

    return simplified


def limit_points_evenly(points, max_points=60):
    """점 개수를 max_points 이하로 균등 샘플링한다.

    시작점과 끝점은 최대한 보존한다.
    """
    if not points:
        return []

    if max_points <= 0:
        return points

    if len(points) <= max_points:
        return points

    if max_points == 1:
        return [points[0]]

    step = (len(points) - 1) / float(max_points - 1)

    limited = []
    used_indices = set()

    for i in range(max_points):
        idx = int(round(i * step))

        if idx < 0:
            idx = 0
        if idx >= len(points):
            idx = len(points) - 1

        if idx not in used_indices:
            limited.append(points[idx])
            used_indices.add(idx)

    if limited[0] != points[0]:
        limited.insert(0, points[0])

    if limited[-1] != points[-1]:
        limited.append(points[-1])

    return limited


def canvas_points_to_geo_points(map_widget, pixel_points):
    """tkintermapview canvas 좌표를 위도/경도 좌표로 변환한다."""
    geo_points = []

    if not hasattr(map_widget, "convert_canvas_coords_to_decimal_coords"):
        raise RuntimeError(
            "tkintermapview에서 convert_canvas_coords_to_decimal_coords 메서드를 찾을 수 없습니다."
        )

    for x, y in pixel_points:
        lat, lon = map_widget.convert_canvas_coords_to_decimal_coords(x, y)
        geo_points.append((lat, lon))

    return geo_points


def calculate_total_distance_m(geo_points):
    """위도/경도 점 목록의 총 경로 거리(m)를 계산한다."""
    if len(geo_points) < 2:
        return 0.0

    total_distance = 0.0

    for i in range(1, len(geo_points)):
        lat1, lon1 = geo_points[i - 1]
        lat2, lon2 = geo_points[i]

        total_distance += haversine_distance_m(lat1, lon1, lat2, lon2)

    return total_distance


def calculate_bounds(geo_points):
    """경로의 위도/경도 범위를 계산한다."""
    if not geo_points:
        return None

    lat_values = [point[0] for point in geo_points]
    lon_values = [point[1] for point in geo_points]

    return {
        "min_lat": min(lat_values),
        "max_lat": max(lat_values),
        "min_lon": min(lon_values),
        "max_lon": max(lon_values),
    }


def analyze_draw_path(
    map_widget,
    pixel_points,
    min_pixel_distance=30,
    max_waypoints=60,
):
    """Draw Path 전체 분석.

    처리 흐름:
    원본 픽셀 점
    → 거리 기반 단순화
    → 최대 waypoint 수 제한
    → 지도 좌표 변환
    → 거리 / bounds 계산
    """

    raw_count = len(pixel_points)

    simplified_pixel_points = simplify_pixel_points(
        pixel_points,
        min_pixel_distance=min_pixel_distance,
    )

    limited_pixel_points = limit_points_evenly(
        simplified_pixel_points,
        max_points=max_waypoints,
    )

    geo_points = canvas_points_to_geo_points(
        map_widget,
        limited_pixel_points,
    )

    distance_m = calculate_total_distance_m(geo_points)
    bounds = calculate_bounds(geo_points)

    return {
        "raw_count": raw_count,
        "simplified_count": len(simplified_pixel_points),
        "limited_count": len(limited_pixel_points),
        "waypoint_count": len(geo_points),
        "distance_m": distance_m,
        "bounds": bounds,
        "pixel_points": limited_pixel_points,
        "geo_points": geo_points,
        "min_pixel_distance": min_pixel_distance,
        "max_waypoints": max_waypoints,
    }