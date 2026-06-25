"""공통 설정값 모듈.

프로젝트 전체에서 사용하는 경로, 기본 좌표, 지도 서버, MAVLink 연결값을 한 곳에서 관리한다.
"""
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
SITL_DIR = BASE_DIR / "sitl"
ASSETS_DIR = BASE_DIR / "assets"

# 지도 기본 위치: 서울시청 근처
DEFAULT_LAT = 37.565575
DEFAULT_LON = 126.977987
DEFAULT_ZOOM = 18

MAP_TILE_SERVER = "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png"
MAP_MAX_ZOOM = 19

# SITL / MAVLink 설정
MAVLINK_CONNECTION_STRING = "tcp:127.0.0.1:5760"
MAVLINK_HEARTBEAT_TIMEOUT = 30
SITL_BOOT_WAIT_SEC = 20
GPS_ENABLE_DELAY_SEC = 10

# 고도 API 실패 시 기본 지형 고도
DEFAULT_ELEVATION = 30

# 화면 설정
WINDOW_TITLE = "MAVLink GCS - Modular Prototype"
WINDOW_SIZE = "1000x700"
