"""지형 고도 조회 기능.

SITL 실행 시 홈 위치의 고도값이 필요하다. Open-Elevation API를 호출하고,
네트워크 오류가 발생하면 기본 고도를 반환한다.
"""
import requests

from config import DEFAULT_ELEVATION


def get_elevation(lat: float, lon: float) -> float:
    """특정 위도/경도의 지형 고도(해발)를 조회한다."""
    url = f"https://api.open-elevation.com/api/v1/lookup?locations={lat},{lon}"
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        data = response.json()
        return float(data["results"][0]["elevation"])
    except Exception as exc:
        print("[ELEVATION ERROR]", exc)
        return float(DEFAULT_ELEVATION)
