"""Local ENU coordinate to geographic coordinate conversion utilities.

This module converts 3D path points from local ENU coordinates into
(latitude, longitude, altitude) points used by the mission builder.

Coordinate convention:
- X / east  : meters east from origin
- Y / north : meters north from origin
- Z / up    : relative altitude in meters
"""

from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


LocalPoint3D = Tuple[float, float, float]
GeoAltPoint = Tuple[float, float, float]

EARTH_RADIUS_M = 6_371_000.0
METERS_PER_DEGREE_LATITUDE = 111_320.0


class LocalToGeoError(ValueError):
    """Local ENU to geographic coordinate conversion error."""


def _to_finite_float(value: Any, field_name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise LocalToGeoError(
            f"{field_name} 값을 숫자로 변환할 수 없습니다: {value!r}"
        ) from exc

    if not math.isfinite(result):
        raise LocalToGeoError(
            f"{field_name} 값은 유한한 숫자여야 합니다: {value!r}"
        )

    return result


def validate_latitude(latitude: Any) -> float:
    """Validate and return latitude in degrees."""
    lat = _to_finite_float(latitude, "latitude")

    if not -90.0 <= lat <= 90.0:
        raise LocalToGeoError(
            f"latitude는 -90~90 범위여야 합니다: {lat}"
        )

    return lat


def validate_longitude(longitude: Any) -> float:
    """Validate and return longitude in degrees."""
    lon = _to_finite_float(longitude, "longitude")

    if not -180.0 <= lon <= 180.0:
        raise LocalToGeoError(
            f"longitude는 -180~180 범위여야 합니다: {lon}"
        )

    return lon


def normalize_longitude(longitude: Any) -> float:
    """Normalize longitude to the -180 to 180 degree range."""
    lon = _to_finite_float(longitude, "longitude")

    while lon > 180.0:
        lon -= 360.0

    while lon < -180.0:
        lon += 360.0

    return lon


def normalize_local_point(point: Sequence[float]) -> LocalPoint3D:
    """Convert a sequence into an (east, north, up) tuple."""
    if not isinstance(point, (list, tuple)):
        raise LocalToGeoError(
            f"로컬 좌표는 list 또는 tuple이어야 합니다: {point!r}"
        )

    if len(point) < 3:
        raise LocalToGeoError(
            f"로컬 좌표에는 east, north, up 값이 필요합니다: {point!r}"
        )

    east = _to_finite_float(point[0], "east")
    north = _to_finite_float(point[1], "north")
    up = _to_finite_float(point[2], "up")

    return east, north, up


def normalize_local_points(
    points: Iterable[Sequence[float]],
) -> List[LocalPoint3D]:
    """Normalize local ENU point list."""
    if points is None:
        raise LocalToGeoError("로컬 3D 경로 데이터가 없습니다.")

    return [normalize_local_point(point) for point in points]


def meters_per_degree_longitude(latitude: Any) -> float:
    """Return approximate meters per longitude degree at latitude."""
    lat = validate_latitude(latitude)
    cos_lat = math.cos(math.radians(lat))

    if abs(cos_lat) < 1.0e-9:
        raise LocalToGeoError(
            "극지방에서는 longitude 변환 계수가 0에 가까워 사용할 수 없습니다."
        )

    return METERS_PER_DEGREE_LATITUDE * cos_lat


def calculate_local_center(
    points: Iterable[Sequence[float]],
    mode: str = "BOUNDS",
) -> LocalPoint3D:
    """Calculate center point for local path alignment.

    Supported modes:
    - BOUNDS: center of local bounding box
    - MEAN: arithmetic mean of all points
    - START: first point
    - NONE: origin (0, 0, 0)
    """
    local_points = normalize_local_points(points)

    if not local_points:
        raise LocalToGeoError("중심을 계산할 로컬 점이 없습니다.")

    normalized_mode = str(mode or "BOUNDS").strip().upper()

    if normalized_mode == "NONE":
        return 0.0, 0.0, 0.0

    if normalized_mode == "START":
        return local_points[0]

    east_values = [point[0] for point in local_points]
    north_values = [point[1] for point in local_points]
    up_values = [point[2] for point in local_points]

    if normalized_mode == "MEAN":
        count = float(len(local_points))
        return (
            sum(east_values) / count,
            sum(north_values) / count,
            sum(up_values) / count,
        )

    if normalized_mode == "BOUNDS":
        return (
            (min(east_values) + max(east_values)) / 2.0,
            (min(north_values) + max(north_values)) / 2.0,
            (min(up_values) + max(up_values)) / 2.0,
        )

    raise LocalToGeoError(
        f"지원하지 않는 center_mode입니다: {mode!r}"
    )


def center_local_points(
    points: Iterable[Sequence[float]],
    mode: str = "BOUNDS",
    center_altitude: bool = False,
) -> List[LocalPoint3D]:
    """Translate local path according to selected center mode."""
    local_points = normalize_local_points(points)
    center_east, center_north, center_up = calculate_local_center(
        local_points,
        mode=mode,
    )

    if str(mode or "BOUNDS").strip().upper() == "NONE":
        return local_points

    altitude_shift = center_up if center_altitude else 0.0

    return [
        (
            east - center_east,
            north - center_north,
            up - altitude_shift,
        )
        for east, north, up in local_points
    ]


def rotate_horizontal_point(
    point: Sequence[float],
    heading_deg: float = 0.0,
) -> LocalPoint3D:
    """Rotate local horizontal EN coordinates by heading angle."""
    east, north, up = normalize_local_point(point)
    heading = _to_finite_float(heading_deg, "heading_deg")

    if abs(heading) < 1.0e-12:
        return east, north, up

    rad = math.radians(heading)
    cos_h = math.cos(rad)
    sin_h = math.sin(rad)

    rotated_east = east * cos_h - north * sin_h
    rotated_north = east * sin_h + north * cos_h

    return rotated_east, rotated_north, up


def rotate_local_points(
    points: Iterable[Sequence[float]],
    heading_deg: float = 0.0,
) -> List[LocalPoint3D]:
    """Rotate every local point around the local origin."""
    return [
        rotate_horizontal_point(point, heading_deg=heading_deg)
        for point in normalize_local_points(points)
    ]


def local_offset_to_geo(
    east_m: Any,
    north_m: Any,
    origin_lat: Any,
    origin_lon: Any,
) -> Tuple[float, float]:
    """Convert local east/north offset to latitude/longitude."""
    east = _to_finite_float(east_m, "east_m")
    north = _to_finite_float(north_m, "north_m")
    lat0 = validate_latitude(origin_lat)
    lon0 = validate_longitude(origin_lon)

    lat = lat0 + north / METERS_PER_DEGREE_LATITUDE
    lon = lon0 + east / meters_per_degree_longitude(lat0)

    lat = validate_latitude(lat)
    lon = normalize_longitude(lon)

    return lat, lon


def geo_to_local_offset(
    latitude: Any,
    longitude: Any,
    origin_lat: Any,
    origin_lon: Any,
) -> Tuple[float, float]:
    """Convert latitude/longitude to local east/north offset."""
    lat = validate_latitude(latitude)
    lon = validate_longitude(longitude)
    lat0 = validate_latitude(origin_lat)
    lon0 = validate_longitude(origin_lon)

    north = (lat - lat0) * METERS_PER_DEGREE_LATITUDE
    east = (normalize_longitude(lon - lon0)) * meters_per_degree_longitude(lat0)

    return east, north


def _clamp_altitude(
    altitude: float,
    minimum_altitude_m: Optional[float] = None,
    maximum_altitude_m: Optional[float] = None,
) -> float:
    result = _to_finite_float(altitude, "altitude")

    if minimum_altitude_m is not None:
        minimum = _to_finite_float(minimum_altitude_m, "minimum_altitude_m")
        result = max(result, minimum)

    if maximum_altitude_m is not None:
        maximum = _to_finite_float(maximum_altitude_m, "maximum_altitude_m")
        result = min(result, maximum)

    return result


def local_point_to_geo_alt(
    point: Sequence[float],
    origin_lat: Any,
    origin_lon: Any,
    heading_deg: float = 0.0,
    altitude_offset_m: float = 0.0,
    minimum_altitude_m: Optional[float] = None,
    maximum_altitude_m: Optional[float] = None,
) -> GeoAltPoint:
    """Convert one local ENU point to (lat, lon, alt)."""
    east, north, up = rotate_horizontal_point(
        point,
        heading_deg=heading_deg,
    )

    latitude, longitude = local_offset_to_geo(
        east,
        north,
        origin_lat,
        origin_lon,
    )

    altitude = _clamp_altitude(
        up + _to_finite_float(altitude_offset_m, "altitude_offset_m"),
        minimum_altitude_m=minimum_altitude_m,
        maximum_altitude_m=maximum_altitude_m,
    )

    return latitude, longitude, altitude


def convert_local_points_to_geo_alt_points(
    local_points: Iterable[Sequence[float]],
    origin_lat: Any,
    origin_lon: Any,
    center_mode: str = "BOUNDS",
    heading_deg: float = 0.0,
    altitude_offset_m: float = 0.0,
    minimum_altitude_m: Optional[float] = None,
    maximum_altitude_m: Optional[float] = None,
) -> List[GeoAltPoint]:
    """Convert local ENU path to geographic 3D path."""
    points = normalize_local_points(local_points)

    if len(points) < 2:
        raise LocalToGeoError(
            "Geo 변환을 위한 로컬 3D 점이 최소 2개 필요합니다."
        )

    centered_points = center_local_points(
        points,
        mode=center_mode,
        center_altitude=False,
    )

    return [
        local_point_to_geo_alt(
            point,
            origin_lat=origin_lat,
            origin_lon=origin_lon,
            heading_deg=heading_deg,
            altitude_offset_m=altitude_offset_m,
            minimum_altitude_m=minimum_altitude_m,
            maximum_altitude_m=maximum_altitude_m,
        )
        for point in centered_points
    ]


def convert_geo_alt_points_to_local_points(
    geo_alt_points: Iterable[Sequence[float]],
    origin_lat: Any,
    origin_lon: Any,
) -> List[LocalPoint3D]:
    """Convert geographic 3D points to local ENU points."""
    if geo_alt_points is None:
        raise LocalToGeoError("지도 3D 경로 데이터가 없습니다.")

    result: List[LocalPoint3D] = []

    for point in geo_alt_points:
        if not isinstance(point, (list, tuple)) or len(point) < 3:
            raise LocalToGeoError(
                f"지도 좌표에는 lat, lon, alt 값이 필요합니다: {point!r}"
            )

        latitude = validate_latitude(point[0])
        longitude = validate_longitude(point[1])
        altitude = _to_finite_float(point[2], "altitude")
        east, north = geo_to_local_offset(
            latitude,
            longitude,
            origin_lat,
            origin_lon,
        )
        result.append((east, north, altitude))

    return result


def calculate_geo_bounds(
    geo_alt_points: Iterable[Sequence[float]],
) -> Dict[str, float]:
    """Calculate geographic bounds and altitude range."""
    points: List[GeoAltPoint] = []

    for point in geo_alt_points:
        if not isinstance(point, (list, tuple)) or len(point) < 3:
            raise LocalToGeoError(
                f"지도 좌표에는 lat, lon, alt 값이 필요합니다: {point!r}"
            )

        points.append(
            (
                validate_latitude(point[0]),
                validate_longitude(point[1]),
                _to_finite_float(point[2], "altitude"),
            )
        )

    if not points:
        raise LocalToGeoError("bounds를 계산할 지도 점이 없습니다.")

    lat_values = [point[0] for point in points]
    lon_values = [point[1] for point in points]
    alt_values = [point[2] for point in points]

    return {
        "min_lat": min(lat_values),
        "max_lat": max(lat_values),
        "min_lon": min(lon_values),
        "max_lon": max(lon_values),
        "min_alt": min(alt_values),
        "max_alt": max(alt_values),
        "center_lat": (min(lat_values) + max(lat_values)) / 2.0,
        "center_lon": (min(lon_values) + max(lon_values)) / 2.0,
        "center_alt": (min(alt_values) + max(alt_values)) / 2.0,
    }


def calculate_local_path_length_3d(
    points: Iterable[Sequence[float]],
) -> float:
    """Calculate local 3D path length in meters."""
    local_points = normalize_local_points(points)

    if len(local_points) < 2:
        return 0.0

    total = 0.0

    for first, second in zip(local_points, local_points[1:]):
        total += math.sqrt(
            (second[0] - first[0]) ** 2
            + (second[1] - first[1]) ** 2
            + (second[2] - first[2]) ** 2
        )

    return total


def summarize_conversion(
    local_points: Iterable[Sequence[float]],
    geo_alt_points: Iterable[Sequence[float]],
) -> Dict[str, Any]:
    """Return conversion summary for diagnostics and UI display."""
    local = normalize_local_points(local_points)
    geo = list(geo_alt_points or [])

    summary: Dict[str, Any] = {
        "local_count": len(local),
        "geo_count": len(geo),
        "local_path_length_3d_m": calculate_local_path_length_3d(local),
    }

    if local:
        east_values = [point[0] for point in local]
        north_values = [point[1] for point in local]
        up_values = [point[2] for point in local]

        summary.update(
            {
                "local_min_east_m": min(east_values),
                "local_max_east_m": max(east_values),
                "local_min_north_m": min(north_values),
                "local_max_north_m": max(north_values),
                "local_min_altitude_m": min(up_values),
                "local_max_altitude_m": max(up_values),
            }
        )

    if geo:
        summary.update(calculate_geo_bounds(geo))

    return summary
