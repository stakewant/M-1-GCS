"""지리 좌표 계산 유틸리티."""

import math


EARTH_RADIUS_M = 6371000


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