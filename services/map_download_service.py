"""지도 타일 다운로드 및 좌표 처리 서비스.

이 모듈은 UI와 분리된 순수 서비스 계층이다.

지원 기능
---------
- 대표 지도 공급자 6종 정의
- 통합 좌표 문자열 파싱
- 위도/경도 입력 검증
- 중심 좌표 + 가로/세로 크기로 다운로드 영역 생성
- 두 모서리 좌표로 직사각형 다운로드 영역 생성
- Web Mercator XYZ 타일 범위 계산
- 예상 타일 수 계산
- XYZ 타일 폴더 다운로드
- 선택 영역의 최대 줌 PNG 미리보기 생성
- 다운로드 설정과 좌표를 JSON manifest로 저장
- 취소 이벤트와 진행률 콜백 지원

좌표 입력 예시
-------------
- "37.5665, 126.9780"
- "37.5665 126.9780"
- "(37.5665 / 126.9780)"
- "37.5665N 126.9780E"
- "126.9780, 37.5665"  # 첫 값이 위도 범위를 넘으면 자동 교환

주의
----
공개 타일 서버에는 각 공급자의 사용 정책과 다운로드 제한이 존재할 수 있다.
이 서비스는 소규모 프로토타입 다운로드를 전제로 하며 기본 타일 수 제한과
요청 간격을 둔다. 실제 배포에서는 자체 타일 서버, 정식 API 또는 오프라인
패키지 공급 방식을 사용하는 것이 적절하다.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import requests
except ImportError as exc:  # pragma: no cover - 실행 환경 안내용
    raise ImportError(
        "지도 다운로드 기능에는 requests 패키지가 필요합니다. "
        "pip install requests"
    ) from exc

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover - 실행 환경 안내용
    raise ImportError(
        "지도 미리보기 생성에는 Pillow 패키지가 필요합니다. "
        "pip install Pillow"
    ) from exc


# ======================================================================
# 상수
# ======================================================================
EARTH_RADIUS_M = 6_378_137.0
WEB_MERCATOR_MAX_LAT = 85.05112878
TILE_SIZE_PX = 256

DEFAULT_DOWNLOAD_WIDTH_M = 1000.0
DEFAULT_DOWNLOAD_HEIGHT_M = 1000.0
DEFAULT_MIN_ZOOM = 15
DEFAULT_MAX_ZOOM = 15
DEFAULT_MAX_TILE_COUNT = 300
DEFAULT_REQUEST_DELAY_SEC = 0.08
DEFAULT_REQUEST_TIMEOUT_SEC = 15.0
DEFAULT_RETRY_COUNT = 2

DEFAULT_USER_AGENT = (
    "MAVLink-Mission-GCS-Prototype/1.0 "
    "(educational map tile downloader)"
)

Coordinate = Tuple[float, float]
ProgressCallback = Callable[["DownloadProgress"], None]


# ======================================================================
# 예외
# ======================================================================
class CoordinateParseError(ValueError):
    """좌표 문자열 파싱 또는 좌표 범위 오류."""


class MapDownloadError(RuntimeError):
    """지도 다운로드 계획 또는 타일 다운로드 오류."""


class DownloadCancelled(MapDownloadError):
    """사용자가 지도 다운로드를 취소한 경우."""


# ======================================================================
# 데이터 모델
# ======================================================================
@dataclass(frozen=True)
class TileProvider:
    """XYZ 지도 타일 공급자 정의."""

    key: str
    display_name: str
    url_template: str
    attribution: str
    max_zoom: int = 19
    min_zoom: int = 0
    subdomains: Tuple[str, ...] = ()
    file_extension: str = "png"

    def build_url(self, zoom: int, tile_x: int, tile_y: int) -> str:
        """타일 좌표에 대응하는 URL을 생성한다."""
        subdomain = ""

        if self.subdomains:
            index = (tile_x + tile_y + zoom) % len(self.subdomains)
            subdomain = self.subdomains[index]

        return self.url_template.format(
            z=zoom,
            x=tile_x,
            y=tile_y,
            s=subdomain,
        )


@dataclass(frozen=True)
class GeoBounds:
    """직사각형 지도 영역."""

    north: float
    south: float
    east: float
    west: float

    @property
    def center_lat(self) -> float:
        return (self.north + self.south) / 2.0

    @property
    def center_lon(self) -> float:
        return (self.east + self.west) / 2.0

    @property
    def width_m(self) -> float:
        return haversine_distance_m(
            self.center_lat,
            self.west,
            self.center_lat,
            self.east,
        )

    @property
    def height_m(self) -> float:
        return haversine_distance_m(
            self.south,
            self.center_lon,
            self.north,
            self.center_lon,
        )

    def validate(self) -> "GeoBounds":
        validate_latitude(self.north)
        validate_latitude(self.south)
        validate_longitude(self.east)
        validate_longitude(self.west)

        if self.north <= self.south:
            raise CoordinateParseError(
                "북쪽 위도는 남쪽 위도보다 커야 합니다."
            )

        # 현재 프로토타입은 날짜 변경선을 가로지르는 영역을 지원하지 않는다.
        if self.east <= self.west:
            raise CoordinateParseError(
                "동쪽 경도는 서쪽 경도보다 커야 합니다. "
                "날짜 변경선을 가로지르는 영역은 지원하지 않습니다."
            )

        return self


@dataclass(frozen=True)
class TileRange:
    """특정 줌 레벨의 XYZ 타일 범위."""

    zoom: int
    x_min: int
    x_max: int
    y_min: int
    y_max: int

    @property
    def x_count(self) -> int:
        return self.x_max - self.x_min + 1

    @property
    def y_count(self) -> int:
        return self.y_max - self.y_min + 1

    @property
    def tile_count(self) -> int:
        return self.x_count * self.y_count


@dataclass(frozen=True)
class DownloadPlan:
    """지도 다운로드 계획."""

    provider_key: str
    bounds: GeoBounds
    min_zoom: int
    max_zoom: int
    tile_ranges: Tuple[TileRange, ...]
    total_tiles: int
    output_directory: str
    package_name: str
    create_preview_image: bool = True


@dataclass(frozen=True)
class DownloadProgress:
    """UI로 전달되는 다운로드 진행 상태."""

    stage: str
    completed_tiles: int
    total_tiles: int
    zoom: Optional[int] = None
    tile_x: Optional[int] = None
    tile_y: Optional[int] = None
    message: str = ""

    @property
    def percent(self) -> float:
        if self.total_tiles <= 0:
            return 0.0
        return min(100.0, self.completed_tiles / self.total_tiles * 100.0)


@dataclass(frozen=True)
class DownloadResult:
    """지도 다운로드 완료 결과."""

    success: bool
    package_directory: str
    manifest_path: str
    preview_image_path: Optional[str]
    downloaded_tiles: int
    skipped_tiles: int
    failed_tiles: Tuple[str, ...]
    elapsed_seconds: float
    message: str


# ======================================================================
# 대표 지도 공급자 6종
# ======================================================================
TILE_PROVIDERS: Dict[str, TileProvider] = {
    "osm_standard": TileProvider(
        key="osm_standard",
        display_name="OpenStreetMap Standard",
        url_template="https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        attribution="© OpenStreetMap contributors",
        max_zoom=19,
    ),
    "osm_humanitarian": TileProvider(
        key="osm_humanitarian",
        display_name="OpenStreetMap Humanitarian",
        url_template="https://{s}.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
        attribution="© OpenStreetMap contributors, Tiles style by HOT",
        max_zoom=20,
        subdomains=("a", "b", "c"),
    ),
    "open_topo": TileProvider(
        key="open_topo",
        display_name="OpenTopoMap",
        url_template="https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png",
        attribution="Map data © OpenStreetMap contributors, SRTM | Style © OpenTopoMap",
        max_zoom=17,
        subdomains=("a", "b", "c"),
    ),
    "carto_positron": TileProvider(
        key="carto_positron",
        display_name="CARTO Positron",
        url_template="https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
        attribution="© OpenStreetMap contributors © CARTO",
        max_zoom=20,
        subdomains=("a", "b", "c", "d"),
    ),
    "carto_dark": TileProvider(
        key="carto_dark",
        display_name="CARTO Dark Matter",
        url_template="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
        attribution="© OpenStreetMap contributors © CARTO",
        max_zoom=20,
        subdomains=("a", "b", "c", "d"),
    ),
    "esri_imagery": TileProvider(
        key="esri_imagery",
        display_name="Esri World Imagery",
        url_template=(
            "https://server.arcgisonline.com/ArcGIS/rest/services/"
            "World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ),
        attribution="Tiles © Esri and imagery providers",
        max_zoom=19,
        file_extension="jpg",
    ),
}


def get_tile_provider(provider_key: str) -> TileProvider:
    """키에 해당하는 타일 공급자를 반환한다."""
    normalized = str(provider_key or "").strip().lower()

    if normalized not in TILE_PROVIDERS:
        raise MapDownloadError(
            f"지원하지 않는 지도 종류입니다: {provider_key}"
        )

    return TILE_PROVIDERS[normalized]


def get_provider_display_map() -> Dict[str, str]:
    """UI Combobox용 {표시명: provider_key} dict를 반환한다."""
    return {
        provider.display_name: provider.key
        for provider in TILE_PROVIDERS.values()
    }


# ======================================================================
# 좌표 파싱 및 검증
# ======================================================================
def validate_latitude(value: Any) -> float:
    """위도를 float로 변환하고 범위를 검사한다."""
    try:
        latitude = float(value)
    except (TypeError, ValueError) as exc:
        raise CoordinateParseError(
            f"위도를 숫자로 변환할 수 없습니다: {value!r}"
        ) from exc

    if not math.isfinite(latitude):
        raise CoordinateParseError("위도는 유한한 숫자여야 합니다.")

    if not -90.0 <= latitude <= 90.0:
        raise CoordinateParseError(
            f"위도는 -90~90 범위여야 합니다: {latitude}"
        )

    return latitude


def validate_longitude(value: Any) -> float:
    """경도를 float로 변환하고 범위를 검사한다."""
    try:
        longitude = float(value)
    except (TypeError, ValueError) as exc:
        raise CoordinateParseError(
            f"경도를 숫자로 변환할 수 없습니다: {value!r}"
        ) from exc

    if not math.isfinite(longitude):
        raise CoordinateParseError("경도는 유한한 숫자여야 합니다.")

    if not -180.0 <= longitude <= 180.0:
        raise CoordinateParseError(
            f"경도는 -180~180 범위여야 합니다: {longitude}"
        )

    return longitude


def _parse_directional_values(text: str) -> Optional[Coordinate]:
    """N/S/E/W가 포함된 좌표 문자열을 파싱한다."""
    pattern = re.compile(
        r"([-+]?\d+(?:\.\d+)?)\s*°?\s*([NSEW])",
        re.IGNORECASE,
    )

    matches = pattern.findall(text)

    if len(matches) < 2:
        return None

    latitude: Optional[float] = None
    longitude: Optional[float] = None

    for raw_value, direction in matches:
        value = float(raw_value)
        direction = direction.upper()

        if direction == "N":
            latitude = abs(value)
        elif direction == "S":
            latitude = -abs(value)
        elif direction == "E":
            longitude = abs(value)
        elif direction == "W":
            longitude = -abs(value)

    if latitude is None or longitude is None:
        return None

    return validate_latitude(latitude), validate_longitude(longitude)


def parse_coordinate_text(text: str) -> Coordinate:
    """합쳐진 좌표 문자열을 (latitude, longitude)로 분할한다.

    첫 번째 값이 위도 범위를 초과하고 두 번째 값은 위도 범위 안이면
    사용자가 경도, 위도 순서로 입력한 것으로 보고 자동 교환한다.
    """
    if text is None:
        raise CoordinateParseError("좌표 문자열이 없습니다.")

    raw_text = str(text).strip()

    if not raw_text:
        raise CoordinateParseError("좌표를 입력하세요.")

    directional = _parse_directional_values(raw_text)
    if directional is not None:
        return directional

    normalized = (
        raw_text
        .replace("(", " ")
        .replace(")", " ")
        .replace("[", " ")
        .replace("]", " ")
        .replace("{", " ")
        .replace("}", " ")
        .replace("°", " ")
    )

    numbers = re.findall(
        r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?",
        normalized,
    )

    if len(numbers) < 2:
        raise CoordinateParseError(
            "좌표에서 위도와 경도 두 숫자를 찾지 못했습니다. "
            "예: 37.5665, 126.9780"
        )

    first = float(numbers[0])
    second = float(numbers[1])

    # 일반 입력은 위도, 경도 순서다. 첫 값이 위도로 불가능한 경우만 교환한다.
    if abs(first) > 90.0 and abs(second) <= 90.0:
        latitude = second
        longitude = first
    else:
        latitude = first
        longitude = second

    return validate_latitude(latitude), validate_longitude(longitude)


def format_coordinate(latitude: float, longitude: float, precision: int = 7) -> str:
    """좌표를 통합 입력창용 문자열로 변환한다."""
    latitude = validate_latitude(latitude)
    longitude = validate_longitude(longitude)
    return f"{latitude:.{precision}f}, {longitude:.{precision}f}"


# ======================================================================
# 영역 생성
# ======================================================================
def haversine_distance_m(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """두 위도/경도 좌표의 지표면 거리(m)를 계산한다."""
    lat1 = validate_latitude(lat1)
    lat2 = validate_latitude(lat2)
    lon1 = validate_longitude(lon1)
    lon2 = validate_longitude(lon2)

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    value = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1)
        * math.cos(phi2)
        * math.sin(delta_lambda / 2.0) ** 2
    )

    central_angle = 2.0 * math.atan2(
        math.sqrt(value),
        math.sqrt(max(0.0, 1.0 - value)),
    )

    return EARTH_RADIUS_M * central_angle


def bounds_from_center(
    center_lat: float,
    center_lon: float,
    width_m: float = DEFAULT_DOWNLOAD_WIDTH_M,
    height_m: float = DEFAULT_DOWNLOAD_HEIGHT_M,
) -> GeoBounds:
    """중심 좌표와 실제 크기(m)로 직사각형 다운로드 영역을 만든다."""
    center_lat = validate_latitude(center_lat)
    center_lon = validate_longitude(center_lon)

    try:
        width_m = float(width_m)
        height_m = float(height_m)
    except (TypeError, ValueError) as exc:
        raise CoordinateParseError(
            "다운로드 영역의 가로·세로 크기는 숫자여야 합니다."
        ) from exc

    if width_m <= 0 or height_m <= 0:
        raise CoordinateParseError(
            "다운로드 영역의 가로·세로 크기는 0보다 커야 합니다."
        )

    half_width = width_m / 2.0
    half_height = height_m / 2.0

    latitude_delta = math.degrees(half_height / EARTH_RADIUS_M)

    longitude_scale = math.cos(math.radians(center_lat))
    if abs(longitude_scale) < 1e-8:
        raise CoordinateParseError(
            "극지방 부근에서는 현재 영역 계산 방식을 사용할 수 없습니다."
        )

    longitude_delta = math.degrees(
        half_width / (EARTH_RADIUS_M * longitude_scale)
    )

    bounds = GeoBounds(
        north=center_lat + latitude_delta,
        south=center_lat - latitude_delta,
        east=center_lon + longitude_delta,
        west=center_lon - longitude_delta,
    )

    return bounds.validate()


def bounds_from_corners(
    first_lat: float,
    first_lon: float,
    second_lat: float,
    second_lon: float,
) -> GeoBounds:
    """두 반대편 모서리 좌표를 직사각형 영역으로 정규화한다.

    입력 순서와 관계없이 북/남/동/서 값을 자동 결정한다.
    UI에서는 사용자 용어에 맞춰 시작좌표/종료좌표로 표시할 수 있지만,
    실제 의미는 직사각형의 두 반대편 모서리다.
    """
    first_lat = validate_latitude(first_lat)
    first_lon = validate_longitude(first_lon)
    second_lat = validate_latitude(second_lat)
    second_lon = validate_longitude(second_lon)

    if abs(first_lat - second_lat) < 1e-12:
        raise CoordinateParseError(
            "두 모서리의 위도가 같아 영역 높이가 0입니다."
        )

    if abs(first_lon - second_lon) < 1e-12:
        raise CoordinateParseError(
            "두 모서리의 경도가 같아 영역 너비가 0입니다."
        )

    bounds = GeoBounds(
        north=max(first_lat, second_lat),
        south=min(first_lat, second_lat),
        east=max(first_lon, second_lon),
        west=min(first_lon, second_lon),
    )

    return bounds.validate()


# ======================================================================
# Web Mercator / XYZ 타일 계산
# ======================================================================
def clamp_mercator_latitude(latitude: float) -> float:
    """Web Mercator 지원 위도 범위로 제한한다."""
    latitude = validate_latitude(latitude)
    return max(-WEB_MERCATOR_MAX_LAT, min(WEB_MERCATOR_MAX_LAT, latitude))


def latlon_to_tile_fraction(
    latitude: float,
    longitude: float,
    zoom: int,
) -> Tuple[float, float]:
    """위도·경도를 소수점 XYZ 타일 좌표로 변환한다."""
    latitude = clamp_mercator_latitude(latitude)
    longitude = validate_longitude(longitude)

    if zoom < 0:
        raise MapDownloadError("줌 레벨은 0 이상이어야 합니다.")

    tile_count = 2 ** int(zoom)
    x = (longitude + 180.0) / 360.0 * tile_count

    latitude_rad = math.radians(latitude)
    y = (
        1.0
        - math.asinh(math.tan(latitude_rad)) / math.pi
    ) / 2.0 * tile_count

    return x, y


def latlon_to_global_pixel(
    latitude: float,
    longitude: float,
    zoom: int,
) -> Tuple[float, float]:
    """위도·경도를 해당 줌의 전역 픽셀 좌표로 변환한다."""
    tile_x, tile_y = latlon_to_tile_fraction(latitude, longitude, zoom)
    return tile_x * TILE_SIZE_PX, tile_y * TILE_SIZE_PX


def calculate_tile_range(bounds: GeoBounds, zoom: int) -> TileRange:
    """영역을 덮는 XYZ 타일 범위를 계산한다."""
    bounds.validate()

    zoom = int(zoom)
    if zoom < 0:
        raise MapDownloadError("줌 레벨은 0 이상이어야 합니다.")

    north_west_x, north_west_y = latlon_to_tile_fraction(
        bounds.north,
        bounds.west,
        zoom,
    )
    south_east_x, south_east_y = latlon_to_tile_fraction(
        bounds.south,
        bounds.east,
        zoom,
    )

    max_index = 2 ** zoom - 1

    x_min = max(0, min(max_index, int(math.floor(north_west_x))))
    x_max = max(0, min(max_index, int(math.floor(south_east_x))))
    y_min = max(0, min(max_index, int(math.floor(north_west_y))))
    y_max = max(0, min(max_index, int(math.floor(south_east_y))))

    if x_max < x_min or y_max < y_min:
        raise MapDownloadError(
            "선택 영역의 타일 범위를 계산할 수 없습니다."
        )

    return TileRange(
        zoom=zoom,
        x_min=x_min,
        x_max=x_max,
        y_min=y_min,
        y_max=y_max,
    )


def calculate_tile_ranges(
    bounds: GeoBounds,
    min_zoom: int,
    max_zoom: int,
) -> Tuple[TileRange, ...]:
    """줌 범위 전체의 타일 범위를 반환한다."""
    min_zoom = int(min_zoom)
    max_zoom = int(max_zoom)

    if min_zoom < 0 or max_zoom < 0:
        raise MapDownloadError("줌 레벨은 0 이상이어야 합니다.")

    if min_zoom > max_zoom:
        raise MapDownloadError(
            "최소 줌 레벨은 최대 줌 레벨보다 클 수 없습니다."
        )

    return tuple(
        calculate_tile_range(bounds, zoom)
        for zoom in range(min_zoom, max_zoom + 1)
    )


def estimate_tile_count(
    bounds: GeoBounds,
    min_zoom: int,
    max_zoom: int,
) -> int:
    """선택 영역과 줌 범위의 총 타일 수를 계산한다."""
    return sum(
        tile_range.tile_count
        for tile_range in calculate_tile_ranges(
            bounds,
            min_zoom,
            max_zoom,
        )
    )


# ======================================================================
# 다운로드 계획
# ======================================================================
def _sanitize_package_name(name: str) -> str:
    """파일 시스템에 안전한 패키지 이름을 만든다."""
    normalized = str(name or "map_package").strip()
    normalized = re.sub(r"[^0-9A-Za-z가-힣._-]+", "_", normalized)
    normalized = normalized.strip("._-")
    return normalized or "map_package"


def create_download_plan(
    provider_key: str,
    bounds: GeoBounds,
    min_zoom: int,
    max_zoom: int,
    output_directory: str,
    package_name: str,
    create_preview_image: bool = True,
    max_tile_count: int = DEFAULT_MAX_TILE_COUNT,
) -> DownloadPlan:
    """검증된 지도 다운로드 계획을 생성한다."""
    provider = get_tile_provider(provider_key)
    bounds = bounds.validate()

    min_zoom = int(min_zoom)
    max_zoom = int(max_zoom)

    if min_zoom < provider.min_zoom:
        raise MapDownloadError(
            f"{provider.display_name}의 최소 줌은 {provider.min_zoom}입니다."
        )

    if max_zoom > provider.max_zoom:
        raise MapDownloadError(
            f"{provider.display_name}의 최대 줌은 {provider.max_zoom}입니다."
        )

    tile_ranges = calculate_tile_ranges(bounds, min_zoom, max_zoom)
    total_tiles = sum(item.tile_count for item in tile_ranges)

    if total_tiles <= 0:
        raise MapDownloadError("다운로드할 타일이 없습니다.")

    if max_tile_count > 0 and total_tiles > int(max_tile_count):
        raise MapDownloadError(
            f"예상 타일 수가 제한을 초과합니다: "
            f"{total_tiles}/{max_tile_count}\n"
            "영역 크기나 줌 범위를 줄여주세요."
        )

    output_root = Path(output_directory).expanduser().resolve()
    safe_name = _sanitize_package_name(package_name)

    return DownloadPlan(
        provider_key=provider.key,
        bounds=bounds,
        min_zoom=min_zoom,
        max_zoom=max_zoom,
        tile_ranges=tile_ranges,
        total_tiles=total_tiles,
        output_directory=str(output_root),
        package_name=safe_name,
        create_preview_image=bool(create_preview_image),
    )


# ======================================================================
# 파일 및 manifest
# ======================================================================
def _tile_file_path(
    package_directory: Path,
    provider: TileProvider,
    zoom: int,
    tile_x: int,
    tile_y: int,
) -> Path:
    """XYZ 형식의 로컬 타일 저장 경로를 반환한다."""
    return (
        package_directory
        / "tiles"
        / provider.key
        / str(zoom)
        / str(tile_x)
        / f"{tile_y}.{provider.file_extension}"
    )


def _write_manifest(
    plan: DownloadPlan,
    provider: TileProvider,
    package_directory: Path,
    preview_image_path: Optional[Path],
    downloaded_tiles: int,
    skipped_tiles: int,
    failed_tiles: Sequence[str],
    elapsed_seconds: float,
) -> Path:
    """다운로드 패키지 정보를 JSON으로 저장한다."""
    manifest_path = package_directory / "map_download_manifest.json"

    manifest = {
        "format_version": 1,
        "package_name": plan.package_name,
        "provider": {
            "key": provider.key,
            "display_name": provider.display_name,
            "url_template": provider.url_template,
            "attribution": provider.attribution,
            "min_zoom": provider.min_zoom,
            "max_zoom": provider.max_zoom,
        },
        "bounds": asdict(plan.bounds),
        "center": {
            "lat": plan.bounds.center_lat,
            "lon": plan.bounds.center_lon,
        },
        "size_m": {
            "width": plan.bounds.width_m,
            "height": plan.bounds.height_m,
        },
        "zoom": {
            "min": plan.min_zoom,
            "max": plan.max_zoom,
        },
        "tile_ranges": [
            asdict(tile_range)
            for tile_range in plan.tile_ranges
        ],
        "tile_summary": {
            "planned": plan.total_tiles,
            "downloaded": downloaded_tiles,
            "skipped_existing": skipped_tiles,
            "failed": len(failed_tiles),
            "failed_items": list(failed_tiles),
        },
        "paths": {
            "tile_root": str(
                Path("tiles") / provider.key
            ),
            "preview_image": (
                preview_image_path.name
                if preview_image_path is not None
                else None
            ),
        },
        "elapsed_seconds": elapsed_seconds,
        "created_at_local": time.strftime("%Y-%m-%d %H:%M:%S"),
    }

    with manifest_path.open("w", encoding="utf-8") as file:
        json.dump(manifest, file, ensure_ascii=False, indent=2)

    return manifest_path


# ======================================================================
# 타일 다운로드
# ======================================================================
def _download_single_tile(
    session: requests.Session,
    provider: TileProvider,
    zoom: int,
    tile_x: int,
    tile_y: int,
    destination: Path,
    timeout_sec: float,
    retry_count: int,
) -> None:
    """타일 한 장을 다운로드한다."""
    url = provider.build_url(zoom, tile_x, tile_y)
    destination.parent.mkdir(parents=True, exist_ok=True)

    last_error: Optional[Exception] = None

    for attempt in range(retry_count + 1):
        try:
            response = session.get(url, timeout=timeout_sec)
            response.raise_for_status()

            content_type = response.headers.get("Content-Type", "").lower()
            if "image" not in content_type and not response.content:
                raise MapDownloadError(
                    f"이미지 타일 응답이 아닙니다: {url}"
                )

            temporary = destination.with_suffix(destination.suffix + ".part")
            temporary.write_bytes(response.content)
            temporary.replace(destination)
            return

        except Exception as exc:  # requests 예외와 파일 예외를 함께 재시도
            last_error = exc

            if attempt < retry_count:
                time.sleep(0.5 * (attempt + 1))

    raise MapDownloadError(
        f"타일 다운로드 실패 z={zoom}, x={tile_x}, y={tile_y}: {last_error}"
    )


def _emit_progress(
    callback: Optional[ProgressCallback],
    progress: DownloadProgress,
) -> None:
    """진행률 콜백을 안전하게 호출한다."""
    if callback is None:
        return

    try:
        callback(progress)
    except Exception as exc:
        print("[MAP DOWNLOAD PROGRESS CALLBACK ERROR]", exc)


def _check_cancel(cancel_event: Optional[threading.Event]) -> None:
    """취소 요청이 있으면 예외를 발생시킨다."""
    if cancel_event is not None and cancel_event.is_set():
        raise DownloadCancelled("지도 다운로드가 취소되었습니다.")


def download_map_package(
    plan: DownloadPlan,
    progress_callback: Optional[ProgressCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    overwrite_existing: bool = False,
    request_delay_sec: float = DEFAULT_REQUEST_DELAY_SEC,
    request_timeout_sec: float = DEFAULT_REQUEST_TIMEOUT_SEC,
    retry_count: int = DEFAULT_RETRY_COUNT,
    user_agent: str = DEFAULT_USER_AGENT,
) -> DownloadResult:
    """다운로드 계획에 따라 지도 타일 패키지를 생성한다.

    출력 구조
    --------
    <output>/<package_name>/
        map_download_manifest.json
        preview_zXX.png
        tiles/<provider>/<z>/<x>/<y>.png
    """
    provider = get_tile_provider(plan.provider_key)
    start_time = time.time()

    output_root = Path(plan.output_directory)
    package_directory = output_root / plan.package_name

    if package_directory.exists() and overwrite_existing:
        shutil.rmtree(package_directory)

    package_directory.mkdir(parents=True, exist_ok=True)

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": str(user_agent),
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        }
    )

    completed = 0
    downloaded = 0
    skipped = 0
    failed: List[str] = []

    _emit_progress(
        progress_callback,
        DownloadProgress(
            stage="START",
            completed_tiles=0,
            total_tiles=plan.total_tiles,
            message="지도 타일 다운로드를 시작합니다.",
        ),
    )

    try:
        for tile_range in plan.tile_ranges:
            for tile_x in range(tile_range.x_min, tile_range.x_max + 1):
                for tile_y in range(tile_range.y_min, tile_range.y_max + 1):
                    _check_cancel(cancel_event)

                    destination = _tile_file_path(
                        package_directory,
                        provider,
                        tile_range.zoom,
                        tile_x,
                        tile_y,
                    )

                    if destination.exists() and destination.stat().st_size > 0:
                        skipped += 1
                        completed += 1
                    else:
                        try:
                            _download_single_tile(
                                session=session,
                                provider=provider,
                                zoom=tile_range.zoom,
                                tile_x=tile_x,
                                tile_y=tile_y,
                                destination=destination,
                                timeout_sec=request_timeout_sec,
                                retry_count=retry_count,
                            )
                            downloaded += 1
                        except Exception as exc:
                            failed.append(
                                f"z={tile_range.zoom}/x={tile_x}/y={tile_y}: {exc}"
                            )
                        finally:
                            completed += 1

                        if request_delay_sec > 0:
                            time.sleep(float(request_delay_sec))

                    _emit_progress(
                        progress_callback,
                        DownloadProgress(
                            stage="DOWNLOADING",
                            completed_tiles=completed,
                            total_tiles=plan.total_tiles,
                            zoom=tile_range.zoom,
                            tile_x=tile_x,
                            tile_y=tile_y,
                            message=(
                                f"Z{tile_range.zoom} "
                                f"{completed}/{plan.total_tiles}"
                            ),
                        ),
                    )

        _check_cancel(cancel_event)

        preview_path: Optional[Path] = None

        if plan.create_preview_image:
            _emit_progress(
                progress_callback,
                DownloadProgress(
                    stage="STITCHING",
                    completed_tiles=completed,
                    total_tiles=plan.total_tiles,
                    message="최대 줌 지도 이미지를 생성합니다.",
                ),
            )

            preview_path = create_preview_image(
                package_directory=package_directory,
                provider=provider,
                bounds=plan.bounds,
                zoom=plan.max_zoom,
            )

        elapsed = time.time() - start_time

        manifest_path = _write_manifest(
            plan=plan,
            provider=provider,
            package_directory=package_directory,
            preview_image_path=preview_path,
            downloaded_tiles=downloaded,
            skipped_tiles=skipped,
            failed_tiles=failed,
            elapsed_seconds=elapsed,
        )

        success = len(failed) == 0
        message = (
            "지도 다운로드가 완료되었습니다."
            if success
            else f"지도 다운로드가 완료되었지만 {len(failed)}개 타일이 실패했습니다."
        )

        _emit_progress(
            progress_callback,
            DownloadProgress(
                stage="COMPLETE",
                completed_tiles=completed,
                total_tiles=plan.total_tiles,
                message=message,
            ),
        )

        return DownloadResult(
            success=success,
            package_directory=str(package_directory),
            manifest_path=str(manifest_path),
            preview_image_path=(
                str(preview_path)
                if preview_path is not None
                else None
            ),
            downloaded_tiles=downloaded,
            skipped_tiles=skipped,
            failed_tiles=tuple(failed),
            elapsed_seconds=elapsed,
            message=message,
        )

    except DownloadCancelled:
        elapsed = time.time() - start_time

        _emit_progress(
            progress_callback,
            DownloadProgress(
                stage="CANCELLED",
                completed_tiles=completed,
                total_tiles=plan.total_tiles,
                message="지도 다운로드가 취소되었습니다.",
            ),
        )

        return DownloadResult(
            success=False,
            package_directory=str(package_directory),
            manifest_path="",
            preview_image_path=None,
            downloaded_tiles=downloaded,
            skipped_tiles=skipped,
            failed_tiles=tuple(failed),
            elapsed_seconds=elapsed,
            message="지도 다운로드가 취소되었습니다.",
        )

    finally:
        session.close()


# ======================================================================
# 미리보기 이미지 생성
# ======================================================================
def create_preview_image(
    package_directory: Path,
    provider: TileProvider,
    bounds: GeoBounds,
    zoom: int,
) -> Path:
    """다운로드된 최대 줌 타일을 결합해 정확한 선택 영역 PNG를 만든다."""
    tile_range = calculate_tile_range(bounds, zoom)

    mosaic_width = tile_range.x_count * TILE_SIZE_PX
    mosaic_height = tile_range.y_count * TILE_SIZE_PX

    # 너무 큰 미리보기 이미지 생성을 방지한다.
    if mosaic_width * mosaic_height > 150_000_000:
        raise MapDownloadError(
            "미리보기 이미지 크기가 너무 큽니다. 영역 또는 최대 줌을 줄여주세요."
        )

    mosaic = Image.new("RGB", (mosaic_width, mosaic_height), (30, 30, 30))

    for tile_x in range(tile_range.x_min, tile_range.x_max + 1):
        for tile_y in range(tile_range.y_min, tile_range.y_max + 1):
            tile_path = _tile_file_path(
                package_directory,
                provider,
                zoom,
                tile_x,
                tile_y,
            )

            if not tile_path.exists():
                continue

            try:
                with Image.open(tile_path) as tile_image:
                    tile_rgb = tile_image.convert("RGB")
                    paste_x = (tile_x - tile_range.x_min) * TILE_SIZE_PX
                    paste_y = (tile_y - tile_range.y_min) * TILE_SIZE_PX
                    mosaic.paste(tile_rgb, (paste_x, paste_y))
            except Exception as exc:
                print("[MAP PREVIEW TILE ERROR]", tile_path, exc)

    west_px, north_px = latlon_to_global_pixel(
        bounds.north,
        bounds.west,
        zoom,
    )
    east_px, south_px = latlon_to_global_pixel(
        bounds.south,
        bounds.east,
        zoom,
    )

    origin_x = tile_range.x_min * TILE_SIZE_PX
    origin_y = tile_range.y_min * TILE_SIZE_PX

    crop_left = int(max(0, math.floor(west_px - origin_x)))
    crop_top = int(max(0, math.floor(north_px - origin_y)))
    crop_right = int(min(mosaic_width, math.ceil(east_px - origin_x)))
    crop_bottom = int(min(mosaic_height, math.ceil(south_px - origin_y)))

    if crop_right <= crop_left or crop_bottom <= crop_top:
        raise MapDownloadError(
            "선택 영역의 미리보기 이미지 자르기 범위가 올바르지 않습니다."
        )

    cropped = mosaic.crop(
        (crop_left, crop_top, crop_right, crop_bottom)
    )

    preview_path = package_directory / f"preview_z{zoom}.png"
    cropped.save(preview_path, format="PNG")

    return preview_path


# ======================================================================
# 보조 정보
# ======================================================================
def summarize_plan(plan: DownloadPlan) -> Dict[str, Any]:
    """UI 표시용 다운로드 계획 요약을 반환한다."""
    provider = get_tile_provider(plan.provider_key)

    return {
        "provider": provider.display_name,
        "provider_key": provider.key,
        "attribution": provider.attribution,
        "center_lat": plan.bounds.center_lat,
        "center_lon": plan.bounds.center_lon,
        "north": plan.bounds.north,
        "south": plan.bounds.south,
        "east": plan.bounds.east,
        "west": plan.bounds.west,
        "width_m": plan.bounds.width_m,
        "height_m": plan.bounds.height_m,
        "min_zoom": plan.min_zoom,
        "max_zoom": plan.max_zoom,
        "total_tiles": plan.total_tiles,
        "package_directory": str(
            Path(plan.output_directory) / plan.package_name
        ),
    }
