"""경로 점 처리 모듈.

픽셀 점 목록에서 너무 가까운 점을 제거하여 지도 드로잉 경로의 점 수를 줄인다.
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