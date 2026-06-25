"""Mission 검증 유틸.

Queue / Start / 실제 MAVLink Upload 전에 Mission 데이터가 정상인지 검사한다.
현재 단계에서는 내부 GCS mission 구조 검증만 수행한다.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


VALID_RETURN_MODES = {"NONE", "HOME", "START", "LAND_END"}


def haversine_m(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
) -> float:
    """두 위도/경도 사이 거리를 meter 단위로 계산한다."""
    radius = 6371000.0

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)

    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )

    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))

    return radius * c


def calculate_total_distance_m(waypoints: List[Dict[str, Any]]) -> float:
    """waypoint 전체 경로 길이를 계산한다."""
    if len(waypoints) < 2:
        return 0.0

    total = 0.0

    for index in range(len(waypoints) - 1):
        current_wp = waypoints[index]
        next_wp = waypoints[index + 1]

        total += haversine_m(
            float(current_wp["lat"]),
            float(current_wp["lon"]),
            float(next_wp["lat"]),
            float(next_wp["lon"]),
        )

    return total


def _is_valid_lat(lat: float) -> bool:
    return -90.0 <= lat <= 90.0


def _is_valid_lon(lon: float) -> bool:
    return -180.0 <= lon <= 180.0


def _append_error(errors: List[str], message: str) -> None:
    errors.append(message)


def _append_warning(warnings: List[str], message: str) -> None:
    warnings.append(message)


def validate_mission(
    mission: Optional[Dict[str, Any]],
    home_position: Optional[Tuple[float, float]] = None,
    strict: bool = False,
) -> Dict[str, Any]:
    """Mission 구조를 검증한다.

    반환 형식:
    {
        "is_valid": bool,
        "errors": [...],
        "warnings": [...],
        "summary": {...}
    }

    strict=True이면 경고성 항목 일부도 error로 처리할 수 있다.
    현재는 내부 개발 단계라 strict=False를 기본으로 둔다.
    """
    errors: List[str] = []
    warnings: List[str] = []

    if not mission:
        return {
            "is_valid": False,
            "errors": ["Mission 데이터가 없습니다."],
            "warnings": [],
            "summary": {},
        }

    waypoints = mission.get("waypoints", [])
    geo_points = mission.get("geo_points", [])

    if not isinstance(waypoints, list):
        _append_error(errors, "waypoints가 list 형식이 아닙니다.")
        waypoints = []

    if not isinstance(geo_points, list):
        _append_error(errors, "geo_points가 list 형식이 아닙니다.")
        geo_points = []

    if len(waypoints) < 2:
        _append_error(errors, "waypoint는 최소 START와 END 2개 이상 필요합니다.")

    if len(geo_points) != len(waypoints):
        _append_warning(
            warnings,
            f"geo_points 개수({len(geo_points)})와 waypoints 개수({len(waypoints)})가 다릅니다.",
        )

    return_mode = str(mission.get("return_mode", "NONE")).upper().strip()

    if return_mode not in VALID_RETURN_MODES:
        _append_error(
            errors,
            f"return_mode가 올바르지 않습니다: {return_mode}. "
            f"허용값: {', '.join(sorted(VALID_RETURN_MODES))}",
        )

    if return_mode == "HOME" and home_position is None:
        _append_warning(
            warnings,
            "Return Mode가 HOME이지만 Home Position이 검증에 전달되지 않았습니다.",
        )

    if return_mode == "LAND_END":
        _append_warning(
            warnings,
            "LAND_END는 현재 내부 상태값만 설정됩니다. 실제 MAVLink 착륙 명령은 아직 연결되지 않았습니다.",
        )

    waypoint_roles = []

    for position, waypoint in enumerate(waypoints, start=1):
        try:
            lat = float(waypoint.get("lat"))
            lon = float(waypoint.get("lon"))
            alt = float(waypoint.get("alt"))
        except Exception:
            _append_error(errors, f"WP{position}: lat/lon/alt 값이 숫자가 아닙니다.")
            continue

        if not _is_valid_lat(lat):
            _append_error(errors, f"WP{position}: latitude 범위 오류: {lat}")

        if not _is_valid_lon(lon):
            _append_error(errors, f"WP{position}: longitude 범위 오류: {lon}")

        if alt <= 0:
            _append_error(errors, f"WP{position}: altitude는 0보다 커야 합니다.")

        if alt > 120:
            _append_warning(
                warnings,
                f"WP{position}: altitude가 120m를 초과합니다. 시뮬레이션은 가능하지만 실제 비행에서는 제한 확인 필요.",
            )

        role = waypoint.get("role", "")
        waypoint_roles.append(role)

        expected_index = position
        actual_index = waypoint.get("index")

        if actual_index != expected_index:
            _append_warning(
                warnings,
                f"WP{position}: index 값이 순서와 다릅니다. actual={actual_index}, expected={expected_index}",
            )

    if waypoints:
        first_role = waypoints[0].get("role")
        last_role = waypoints[-1].get("role")

        if first_role != "START":
            _append_warning(warnings, "첫 번째 waypoint role이 START가 아닙니다.")

        if last_role != "END":
            _append_warning(warnings, "마지막 waypoint role이 END가 아닙니다.")

    total_distance_m = 0.0

    try:
        total_distance_m = calculate_total_distance_m(waypoints)
    except Exception:
        _append_warning(warnings, "총 거리 계산에 실패했습니다.")

    if total_distance_m <= 0 and len(waypoints) >= 2:
        _append_warning(warnings, "총 경로 거리가 0m입니다. waypoint 좌표가 같은지 확인하세요.")

    if total_distance_m > 5000:
        _append_warning(
            warnings,
            f"총 경로 거리가 {total_distance_m:.1f}m입니다. 테스트 범위가 너무 넓을 수 있습니다.",
        )

    altitude_values = []

    for waypoint in waypoints:
        try:
            altitude_values.append(float(waypoint.get("alt")))
        except Exception:
            pass

    min_alt = min(altitude_values) if altitude_values else None
    max_alt = max(altitude_values) if altitude_values else None

    if strict and warnings:
        errors.extend([f"[STRICT] {warning}" for warning in warnings])
        warnings = []

    summary = {
        "name": mission.get("name", "-"),
        "source": mission.get("source", "-"),
        "waypoint_count": len(waypoints),
        "geo_point_count": len(geo_points),
        "return_mode": return_mode,
        "total_distance_m": total_distance_m,
        "min_altitude_m": min_alt,
        "max_altitude_m": max_alt,
        "roles": waypoint_roles,
    }

    return {
        "is_valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "summary": summary,
    }


def format_validation_report(result: Dict[str, Any]) -> str:
    """검증 결과를 UI 표시용 문자열로 변환한다."""
    if not result:
        return "Validation result is empty."

    lines = []

    is_valid = result.get("is_valid", False)
    errors = result.get("errors", [])
    warnings = result.get("warnings", [])
    summary = result.get("summary", {})

    lines.append("MISSION VALIDATION REPORT")
    lines.append("=" * 32)
    lines.append(f"VALID: {'YES' if is_valid else 'NO'}")
    lines.append("")

    if summary:
        lines.append("[SUMMARY]")
        lines.append(f"Name       : {summary.get('name', '-')}")
        lines.append(f"Source     : {summary.get('source', '-')}")
        lines.append(f"WP Count   : {summary.get('waypoint_count', '-')}")
        lines.append(f"Geo Count  : {summary.get('geo_point_count', '-')}")
        lines.append(f"Return     : {summary.get('return_mode', '-')}")
        lines.append(f"Distance   : {summary.get('total_distance_m', 0.0):.1f} m")
        lines.append(f"Min Alt    : {summary.get('min_altitude_m', '-')}")
        lines.append(f"Max Alt    : {summary.get('max_altitude_m', '-')}")
        lines.append("")

    if errors:
        lines.append("[ERRORS]")
        for error in errors:
            lines.append(f"- {error}")
        lines.append("")

    if warnings:
        lines.append("[WARNINGS]")
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    if not errors and not warnings:
        lines.append("No errors or warnings.")

    return "\n".join(lines)