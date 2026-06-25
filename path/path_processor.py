"""경로 점 처리 모듈.

초기 버전에서는 픽셀 점 목록을 단순화하는 기능만 제공한다.
나중에 위도/경도 변환, 끊긴 선 자동 연결, waypoint 변환을 추가한다.
"""


def simplify_pixel_points(points, min_pixel_distance=5):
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

    return simplified