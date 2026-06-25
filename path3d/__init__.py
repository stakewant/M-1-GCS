"""3축 투영 기반 3D Mission 경로 처리 패키지.

이 패키지는 XY, XZ, YZ 평면 경로를 하나의 연속적인
3차원 Waypoint Mission으로 변환하기 위한 기능을 제공한다.

주요 처리 흐름
--------------
1. XY / XZ / YZ 투영 경로 입력
2. 경로 재샘플링
3. 3축 투영 경로 결합
4. 로컬 ENU 좌표 생성
5. 위도·경도·고도 좌표 변환
6. 3D 경로 검증
7. 기존 MissionController로 전달

좌표 규칙
---------
- X = East
- Y = North
- Z = Up / Relative Altitude

모듈 구성
---------
path_resampler
    서로 다른 점 개수의 경로를 같은 개수로 재샘플링한다.

projection_fusion
    XY, XZ, YZ 투영 경로를 하나의 3D 경로로 결합한다.

local_to_geo
    로컬 ENU 좌표를 위도·경도·고도로 변환한다.

path3d_validator
    Waypoint 수, 고도, 거리, 상승각 등을 검증한다.
"""

# ======================================================================
# Path Resampler
# ======================================================================
from path3d.path_resampler import (
    PathResampleError,
    Point2D,
    ProjectionPathMap,
    DEFAULT_TARGET_COUNT,
    normalize_points,
    point_distance,
    points_are_close,
    calculate_path_length,
    remove_consecutive_duplicates,
    remove_duplicate_closing_point,
    resample_path,
    resample_projection_paths,
    extract_axis_profile,
    create_progress_values,
    summarize_path,
)


# ======================================================================
# Projection Fusion
# ======================================================================
from path3d.projection_fusion import (
    ProjectionFusionError,
    Point3D,
    VALID_FUSION_MODES,
    VALID_ALTITUDE_SOURCES,
    interpolate_profile_by_axis,
    build_result_projections,
    fuse_projection_paths,
    create_square_triangle_sample,
)


# ======================================================================
# Local Coordinate to Geo Coordinate
# ======================================================================
from path3d.local_to_geo import (
    LocalToGeoError,
    LocalPoint3D,
    GeoAltPoint,
    EARTH_RADIUS_M,
    METERS_PER_DEGREE_LATITUDE,
    validate_latitude,
    validate_longitude,
    normalize_longitude,
    normalize_local_point,
    normalize_local_points,
    meters_per_degree_longitude,
    calculate_local_center,
    center_local_points,
    rotate_horizontal_point,
    rotate_local_points,
    local_offset_to_geo,
    geo_to_local_offset,
    local_point_to_geo_alt,
    convert_local_points_to_geo_alt_points,
    convert_geo_alt_points_to_local_points,
    calculate_geo_bounds,
    calculate_local_path_length_3d,
    summarize_conversion,
)


# ======================================================================
# 3D Path Validator
# ======================================================================
from path3d.path3d_validator import (
    Path3DValidationError,
    calculate_local_horizontal_distance,
    calculate_local_distance_3d,
    calculate_geo_horizontal_distance,
    calculate_geo_distance_3d,
    calculate_climb_angle_deg,
    validate_local_3d_path,
    validate_geo_alt_path,
    validate_3d_path,
    ensure_valid_3d_path,
    format_validation_report,
)


# ======================================================================
# 외부 공개 목록
# ======================================================================
__all__ = [
    # --------------------------------------------------------------
    # Path Resampler
    # --------------------------------------------------------------
    "PathResampleError",
    "Point2D",
    "ProjectionPathMap",
    "DEFAULT_TARGET_COUNT",
    "normalize_points",
    "point_distance",
    "points_are_close",
    "calculate_path_length",
    "remove_consecutive_duplicates",
    "remove_duplicate_closing_point",
    "resample_path",
    "resample_projection_paths",
    "extract_axis_profile",
    "create_progress_values",
    "summarize_path",

    # --------------------------------------------------------------
    # Projection Fusion
    # --------------------------------------------------------------
    "ProjectionFusionError",
    "Point3D",
    "VALID_FUSION_MODES",
    "VALID_ALTITUDE_SOURCES",
    "interpolate_profile_by_axis",
    "build_result_projections",
    "fuse_projection_paths",
    "create_square_triangle_sample",

    # --------------------------------------------------------------
    # Local → Geo
    # --------------------------------------------------------------
    "LocalToGeoError",
    "LocalPoint3D",
    "GeoAltPoint",
    "EARTH_RADIUS_M",
    "METERS_PER_DEGREE_LATITUDE",
    "validate_latitude",
    "validate_longitude",
    "normalize_longitude",
    "normalize_local_point",
    "normalize_local_points",
    "meters_per_degree_longitude",
    "calculate_local_center",
    "center_local_points",
    "rotate_horizontal_point",
    "rotate_local_points",
    "local_offset_to_geo",
    "geo_to_local_offset",
    "local_point_to_geo_alt",
    "convert_local_points_to_geo_alt_points",
    "convert_geo_alt_points_to_local_points",
    "calculate_geo_bounds",
    "calculate_local_path_length_3d",
    "summarize_conversion",

    # --------------------------------------------------------------
    # Validator
    # --------------------------------------------------------------
    "Path3DValidationError",
    "calculate_local_horizontal_distance",
    "calculate_local_distance_3d",
    "calculate_geo_horizontal_distance",
    "calculate_geo_distance_3d",
    "calculate_climb_angle_deg",
    "validate_local_3d_path",
    "validate_geo_alt_path",
    "validate_3d_path",
    "ensure_valid_3d_path",
    "format_validation_report",
]


# ======================================================================
# 패키지 정보
# ======================================================================
PACKAGE_NAME = "path3d"
PACKAGE_VERSION = "1.0.0"

PACKAGE_DESCRIPTION = (
    "XY, XZ, YZ 투영 경로를 하나의 3D Waypoint Mission으로 "
    "결합하는 경로 처리 패키지"
)