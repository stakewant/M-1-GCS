"""Mission Controller.

GCS의 Mission 상태를 관리하는 서비스 계층.

역할:
- Editing Mission 관리
- Queued Mission 관리
- Active Mission 관리
- Guided Target 관리
- 2D Draw/Image Mission 생성
- 3축 기반 3D Mission 생성
- Waypoint 수정/삭제/추가/이동
- Mission 저장/불러오기
- Mission 옵션 설정
- Mission 검증
- MAVLink Mission Dry Run / Upload / Start 연결
"""

from __future__ import annotations

import time
from copy import deepcopy
from typing import Any, Dict, Optional, Sequence

from path.waypoint_builder import (
    build_waypoint_mission,
    build_3d_waypoint_mission,
)
from path.path_storage import (
    save_path_mission,
    load_path_mission,
)
from path.mission_editor import (
    normalize_mission_waypoints,
    update_waypoint,
    delete_waypoint,
    add_waypoint_after,
    move_waypoint,
)
from path.mission_validator import validate_mission
from services.mission_service import (
    dry_run_upload_mission,
    upload_mission_to_fc,
    start_uploaded_mission,
    MissionUploadResult,
)


class MissionController:
    """Editing / Queued / Active / Guided Mission 상태 관리."""

    def __init__(self, app):
        self.app = app

        # 현재 Mission 상태
        self.mission_state = "IDLE"
        self.mission_dirty = False
        self.last_saved_mission_path = None

        # Mission 데이터
        self.editing_mission: Optional[Dict[str, Any]] = None
        self.queued_mission: Optional[Dict[str, Any]] = None
        self.active_mission: Optional[Dict[str, Any]] = None
        self.guided_target: Optional[Dict[str, Any]] = None

        # Waypoint 편집 상태
        self.selected_editing_wp_index = None
        self.wp_relocate_mode = False

        # 최근 검증 및 업로드 결과
        self.last_validation_result: Optional[Dict[str, Any]] = None
        self.last_upload_result: Optional[MissionUploadResult] = None

    # ============================================================
    # 내부 상태 초기화
    # ============================================================
    def _reset_editing_result_state(self) -> None:
        """Editing Mission이 변경되었을 때 파생 상태를 초기화한다."""
        self.mission_state = "EDITING"
        self.mission_dirty = True
        self.last_saved_mission_path = None
        self.last_validation_result = None
        self.last_upload_result = None
        self.selected_editing_wp_index = None
        self.wp_relocate_mode = False

    # ============================================================
    # View Refresh
    # ============================================================
    def refresh_views(self) -> None:
        """Mission 상태 변화 후 관련 UI를 갱신한다."""

        # Editing Mission 표시
        try:
            if (
                self.editing_mission
                and hasattr(self.app, "show_editing_mission")
            ):
                self.app.show_editing_mission(self.editing_mission)

            elif hasattr(self.app, "clear_editing_mission_display"):
                self.app.clear_editing_mission_display()

        except Exception as exc:
            print("[MISSION VIEW] editing refresh error:", exc)

        # Queued Mission 표시
        try:
            if (
                self.queued_mission
                and hasattr(self.app, "show_queued_mission")
            ):
                self.app.show_queued_mission(self.queued_mission)

            elif hasattr(self.app, "clear_queued_mission_display"):
                self.app.clear_queued_mission_display()

        except Exception as exc:
            print("[MISSION VIEW] queued refresh error:", exc)

        # Active Mission 표시
        try:
            if (
                self.active_mission
                and hasattr(self.app, "show_active_mission")
            ):
                self.app.show_active_mission(self.active_mission)

            elif hasattr(self.app, "clear_active_mission_display"):
                self.app.clear_active_mission_display()

        except Exception as exc:
            print("[MISSION VIEW] active refresh error:", exc)

        # Waypoint List 창 갱신
        try:
            waypoint_window = getattr(
                self.app,
                "waypoint_list_window",
                None,
            )

            if waypoint_window and waypoint_window.winfo_exists():
                waypoint_window.refresh()

        except Exception as exc:
            print("[MISSION VIEW] waypoint window refresh error:", exc)

        # Mission Manager 창 갱신
        try:
            mission_manager = getattr(
                self.app,
                "mission_manager_window",
                None,
            )

            if mission_manager and mission_manager.winfo_exists():
                mission_manager.refresh()

        except Exception as exc:
            print("[MISSION VIEW] manager refresh error:", exc)

        # 메인 Mission Status Panel 갱신
        try:
            if hasattr(self.app, "refresh_mission_status_panel"):
                self.app.refresh_mission_status_panel()

        except Exception as exc:
            print("[MISSION VIEW] status panel refresh error:", exc)

    # ============================================================
    # 2D Mission 생성
    # ============================================================
    def create_editing_from_geo_points(
        self,
        geo_points,
        source: str = "DRAW",
        altitude: float = 20.0,
        return_mode: str = "NONE",
        image_points=None,
        meta=None,
        max_waypoints: int = 60,
    ) -> Dict[str, Any]:
        """2D geo point 목록을 Editing Mission으로 변환한다.

        지원 입력:
        - Draw Path
        - Image-to-Path
        - 일반 지도 기반 경로

        모든 Waypoint에는 동일한 altitude가 적용된다.
        """
        self.editing_mission = build_waypoint_mission(
            geo_points=geo_points,
            source=source,
            altitude=altitude,
            return_mode=return_mode,
            image_points=image_points,
            meta=meta,
            max_waypoints=max_waypoints,
        )

        self.editing_mission = normalize_mission_waypoints(
            self.editing_mission
        )

        self._reset_editing_result_state()
        self.refresh_views()

        return self.editing_mission

    # ============================================================
    # 3D Mission 생성
    # ============================================================
    def create_editing_from_3d_points(
        self,
        geo_alt_points: Sequence[Sequence[float]],
        source: str = "THREE_AXIS",
        return_mode: str = "NONE",
        meta: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
        max_waypoints: int = 60,
        projection_paths: Optional[Dict[str, Any]] = None,
        local_points: Optional[Sequence[Sequence[float]]] = None,
    ) -> Dict[str, Any]:
        """3축 경로 결과를 Editing Mission으로 변환한다.

        Args:
            geo_alt_points:
                다음 형식의 최종 3D 경로.

                [
                    (latitude, longitude, altitude),
                    ...
                ]

            source:
                THREE_AXIS 또는 MODEL_3D 등의 입력 출처.

            return_mode:
                NONE / HOME / START / LAND_END.

            meta:
                3축 결합 과정, 검증 결과 등의 추가 정보.

            name:
                Mission 이름.

            max_waypoints:
                최대 Waypoint 개수.

            projection_paths:
                XY / XZ / YZ 투영 경로.

                {
                    "xy": [...],
                    "xz": [...],
                    "yz": [...]
                }

            local_points:
                지도 좌표 변환 전 로컬 ENU 좌표.

                [
                    (east, north, up),
                    ...
                ]

        각 Waypoint는 서로 다른 altitude를 유지한다.
        """
        self.editing_mission = build_3d_waypoint_mission(
            geo_alt_points=geo_alt_points,
            source=source,
            return_mode=return_mode,
            meta=meta,
            name=name,
            max_waypoints=max_waypoints,
            projection_paths=projection_paths,
            local_points=local_points,
        )

        self.editing_mission = normalize_mission_waypoints(
            self.editing_mission
        )

        self._reset_editing_result_state()
        self.refresh_views()

        return self.editing_mission

    def create_editing_from_geo_alt_points(
        self,
        geo_alt_points: Sequence[Sequence[float]],
        source: str = "THREE_AXIS",
        return_mode: str = "NONE",
        meta: Optional[Dict[str, Any]] = None,
        name: Optional[str] = None,
        max_waypoints: int = 60,
        projection_paths: Optional[Dict[str, Any]] = None,
        local_points: Optional[Sequence[Sequence[float]]] = None,
    ) -> Dict[str, Any]:
        """create_editing_from_3d_points()의 별칭.

        UI 코드에서 geo_alt_points라는 이름을 사용하는 경우를 위해 제공한다.
        """
        return self.create_editing_from_3d_points(
            geo_alt_points=geo_alt_points,
            source=source,
            return_mode=return_mode,
            meta=meta,
            name=name,
            max_waypoints=max_waypoints,
            projection_paths=projection_paths,
            local_points=local_points,
        )

    # ============================================================
    # Mission 초기화
    # ============================================================
    def clear_editing(self) -> None:
        """Editing Mission을 초기화한다."""
        self.editing_mission = None
        self.selected_editing_wp_index = None
        self.wp_relocate_mode = False

        self.mission_dirty = False
        self.last_saved_mission_path = None
        self.last_validation_result = None
        self.last_upload_result = None

        if self.active_mission:
            self.mission_state = "ACTIVE"

        elif self.queued_mission:
            self.mission_state = "QUEUED"

        else:
            self.mission_state = "IDLE"

        self.refresh_views()

    def clear_all_missions(self) -> None:
        """Editing / Queued / Active / Guided Mission 전체 초기화."""
        self.editing_mission = None
        self.queued_mission = None
        self.active_mission = None
        self.guided_target = None

        self.selected_editing_wp_index = None
        self.wp_relocate_mode = False

        self.mission_state = "IDLE"
        self.mission_dirty = False

        self.last_saved_mission_path = None
        self.last_validation_result = None
        self.last_upload_result = None

        self.refresh_views()

    # ============================================================
    # Mission 옵션 설정
    # ============================================================
    def update_mission_options(
        self,
        altitude: Optional[float] = None,
        return_mode: Optional[str] = None,
        apply_altitude_to_all: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Editing Mission의 고도와 Return Mode를 수정한다.

        2D Mission:
            apply_altitude_to_all을 생략하면 전체 Waypoint에 적용한다.

        3D Mission:
            apply_altitude_to_all을 생략하면 기존 개별 고도를 유지한다.

        3D Mission의 고도를 전체 변경하려면 명시적으로
        apply_altitude_to_all=True를 전달해야 한다.
        """
        if not self.editing_mission:
            raise ValueError(
                "옵션을 수정할 Editing Mission이 없습니다."
            )

        mission = deepcopy(self.editing_mission)

        mission_dimension = str(
            mission.get("dimension", "2D")
        ).upper()

        if apply_altitude_to_all is None:
            apply_altitude_to_all = mission_dimension != "3D"

        if altitude is not None:
            altitude = float(altitude)

            if altitude <= 0:
                raise ValueError(
                    "기본 고도는 0보다 커야 합니다."
                )

            mission["altitude_m"] = altitude

            if apply_altitude_to_all:
                for waypoint in mission.get("waypoints", []):
                    waypoint["alt"] = altitude

                # 전체 고도를 변경했다면 3D Mission이라도
                # 고정 고도 Mission으로 처리될 수 있음을 meta에 기록한다.
                mission.setdefault("meta", {})
                mission["meta"]["altitude_overridden"] = True
                mission["meta"]["fixed_altitude"] = True

        if return_mode is not None:
            return_mode = str(return_mode).upper().strip()

            valid_modes = {
                "NONE",
                "HOME",
                "START",
                "LAND_END",
            }

            if return_mode not in valid_modes:
                raise ValueError(
                    "Return Mode는 "
                    "NONE / HOME / START / LAND_END 중 하나여야 합니다."
                )

            mission["return_mode"] = return_mode

        mission = normalize_mission_waypoints(mission)

        self.editing_mission = mission
        self.mission_state = "EDITING"
        self.mission_dirty = True

        self.last_validation_result = None
        self.last_upload_result = None

        self.refresh_views()

        return self.editing_mission

    # ============================================================
    # Waypoint 편집
    # ============================================================
    def update_waypoint(
        self,
        index: int,
        lat=None,
        lon=None,
        alt=None,
    ) -> Dict[str, Any]:
        """선택 Waypoint의 위도·경도·고도를 수정한다."""
        if not self.editing_mission:
            raise ValueError(
                "수정할 Editing Mission이 없습니다."
            )

        self.editing_mission = update_waypoint(
            self.editing_mission,
            index,
            lat=lat,
            lon=lon,
            alt=alt,
        )

        self.selected_editing_wp_index = index
        self.mission_state = "EDITING"
        self.mission_dirty = True

        self.last_validation_result = None
        self.last_upload_result = None

        self.refresh_views()

        return self.editing_mission

    def delete_waypoint(
        self,
        index: int,
    ) -> Dict[str, Any]:
        """선택 Waypoint를 삭제한다."""
        if not self.editing_mission:
            raise ValueError(
                "삭제할 Editing Mission이 없습니다."
            )

        self.editing_mission = delete_waypoint(
            self.editing_mission,
            index,
        )

        self.selected_editing_wp_index = None
        self.mission_state = "EDITING"
        self.mission_dirty = True

        self.last_validation_result = None
        self.last_upload_result = None

        self.refresh_views()

        return self.editing_mission

    def add_waypoint_after(
        self,
        index: int,
        lat: float,
        lon: float,
        alt=None,
    ) -> Dict[str, Any]:
        """선택 Waypoint 뒤에 새 Waypoint를 추가한다."""
        if not self.editing_mission:
            raise ValueError(
                "추가할 Editing Mission이 없습니다."
            )

        self.editing_mission = add_waypoint_after(
            self.editing_mission,
            index,
            lat=lat,
            lon=lon,
            alt=alt,
        )

        self.selected_editing_wp_index = index + 1
        self.mission_state = "EDITING"
        self.mission_dirty = True

        self.last_validation_result = None
        self.last_upload_result = None

        self.refresh_views()

        return self.editing_mission

    def move_waypoint(
        self,
        index: int,
        direction: int,
    ) -> Dict[str, Any]:
        """Waypoint 순서를 위 또는 아래로 이동한다."""
        if not self.editing_mission:
            raise ValueError(
                "이동할 Editing Mission이 없습니다."
            )

        self.editing_mission = move_waypoint(
            self.editing_mission,
            index,
            direction,
        )

        waypoint_count = len(
            self.editing_mission.get("waypoints", [])
        )

        next_index = index + direction
        next_index = max(1, next_index)
        next_index = min(waypoint_count, next_index)

        self.selected_editing_wp_index = next_index
        self.mission_state = "EDITING"
        self.mission_dirty = True

        self.last_validation_result = None
        self.last_upload_result = None

        self.refresh_views()

        return self.editing_mission

    # ============================================================
    # Validation
    # ============================================================
    def validate_editing(self) -> Dict[str, Any]:
        """Editing Mission을 검증한다."""
        if not self.editing_mission:
            raise ValueError(
                "검증할 Editing Mission이 없습니다."
            )

        home_position = self._get_home_position()

        self.editing_mission = normalize_mission_waypoints(
            self.editing_mission
        )

        result = validate_mission(
            self.editing_mission,
            home_position=home_position,
            strict=False,
        )

        self.last_validation_result = result
        self.refresh_views()

        return result

    def _get_home_position(self):
        """Main Window의 HOME 위도·경도를 반환한다."""
        try:
            lat = float(self.app.lat_entry.get())
            lon = float(self.app.lon_entry.get())

            return lat, lon

        except Exception:
            return None

    # ============================================================
    # 저장 / 불러오기
    # ============================================================
    def save_editing(self) -> str:
        """Editing Mission을 JSON으로 저장한다."""
        if not self.editing_mission:
            raise ValueError(
                "저장할 Editing Mission이 없습니다."
            )

        self.editing_mission = normalize_mission_waypoints(
            self.editing_mission
        )

        file_path = save_path_mission(
            self.editing_mission
        )

        self.last_saved_mission_path = file_path
        self.mission_dirty = False

        self.refresh_views()

        return file_path

    def load_editing(
        self,
        file_path: str,
    ) -> Dict[str, Any]:
        """JSON Mission을 Editing Mission으로 불러온다."""
        mission = load_path_mission(file_path)

        if not mission.get("waypoints"):
            raise ValueError(
                "waypoints가 없는 Mission 파일입니다."
            )

        self.editing_mission = normalize_mission_waypoints(
            mission
        )

        self.mission_state = "EDITING"
        self.mission_dirty = False

        self.last_saved_mission_path = file_path
        self.last_validation_result = None
        self.last_upload_result = None

        self.selected_editing_wp_index = None
        self.wp_relocate_mode = False

        self.refresh_views()

        return self.editing_mission

    # ============================================================
    # Queue / Start / Stop
    # ============================================================
    def queue_mission(self) -> Dict[str, Any]:
        """Editing Mission을 실행 대기 Mission으로 등록한다."""
        if not self.editing_mission:
            raise ValueError(
                "Queue할 Editing Mission이 없습니다."
            )

        self.editing_mission = normalize_mission_waypoints(
            self.editing_mission
        )

        validation_result = self.validate_editing()

        if not validation_result.get("is_valid"):
            errors = validation_result.get("errors", [])

            raise ValueError(
                "Mission 검증 실패:\n"
                + "\n".join(
                    f"- {error}"
                    for error in errors
                )
            )

        self.queued_mission = deepcopy(
            self.editing_mission
        )

        self.mission_state = "QUEUED"
        self.last_upload_result = None

        self.refresh_views()

        return self.queued_mission

    def start_mission(self) -> Dict[str, Any]:
        """Queued Mission을 내부 Active Mission으로 전환한다.

        실제 기체에 실행 명령을 보내는 함수가 아니라,
        UI 및 내부 상태 시뮬레이션용이다.

        실제 MAVLink Mission 실행은
        start_uploaded_mission_on_fc()를 사용한다.
        """
        if not self.queued_mission:
            raise ValueError(
                "Start할 Queued Mission이 없습니다."
            )

        validation_result = validate_mission(
            self.queued_mission,
            home_position=self._get_home_position(),
            strict=False,
        )

        if not validation_result.get("is_valid"):
            errors = validation_result.get("errors", [])

            raise ValueError(
                "Queued Mission 검증 실패:\n"
                + "\n".join(
                    f"- {error}"
                    for error in errors
                )
            )

        self.active_mission = deepcopy(
            self.queued_mission
        )

        self.mission_state = "ACTIVE"
        self.refresh_views()

        return self.active_mission

    def stop_mission(self) -> None:
        """Active Mission 상태를 중지한다."""
        self.active_mission = None

        if self.queued_mission:
            self.mission_state = "QUEUED"

        elif self.editing_mission:
            self.mission_state = "EDITING"

        else:
            self.mission_state = "IDLE"

        self.refresh_views()

    def clear_queued_mission(self) -> None:
        """Queued Mission을 초기화한다."""
        self.queued_mission = None
        self.last_upload_result = None

        if self.active_mission:
            self.mission_state = "ACTIVE"

        elif self.editing_mission:
            self.mission_state = "EDITING"

        else:
            self.mission_state = "IDLE"

        self.refresh_views()

    # ============================================================
    # MAVLink Mission Dry Run
    # ============================================================
    def dry_run_upload_editing(self) -> MissionUploadResult:
        """Editing Mission을 MAVLink Item으로 변환만 해본다."""
        if not self.editing_mission:
            raise ValueError(
                "Dry Run 할 Editing Mission이 없습니다."
            )

        self.editing_mission = normalize_mission_waypoints(
            self.editing_mission
        )

        result = dry_run_upload_mission(
            self.editing_mission,
            home_position=self._get_home_position(),
            include_takeoff=True,
        )

        self.last_upload_result = result
        self.refresh_views()

        return result

    def dry_run_upload_queued(self) -> MissionUploadResult:
        """Queued Mission을 MAVLink Item으로 변환만 해본다."""
        if not self.queued_mission:
            raise ValueError(
                "Dry Run 할 Queued Mission이 없습니다."
            )

        result = dry_run_upload_mission(
            self.queued_mission,
            home_position=self._get_home_position(),
            include_takeoff=True,
        )

        self.last_upload_result = result
        self.refresh_views()

        return result

    # ============================================================
    # MAVLink Mission Upload
    # ============================================================
    def upload_queued_to_fc(self) -> MissionUploadResult:
        """Queued Mission을 실제 FC/SITL에 업로드한다.

        - Waypoint가 지나치게 많으면 업로드를 차단한다.
        - Mission Upload 중 일반 텔레메트리 Receiver를 정지한다.
        - Waypoint 개수에 따라 Timeout을 자동 계산한다.
        """
        if not self.queued_mission:
            raise ValueError(
                "업로드할 Queued Mission이 없습니다."
            )

        drone = getattr(
            self.app,
            "drone",
            None,
        )

        if drone is None:
            raise ValueError(
                "드론 연결 객체가 없습니다. "
                "먼저 SITL/MAVLink를 연결하세요."
            )

        mav_lock = getattr(
            self.app,
            "mav_lock",
            None,
        )

        receiver = getattr(
            self.app,
            "receiver",
            None,
        )

        wp_count = len(
            self.queued_mission.get(
                "waypoints",
                [],
            )
        )

        if wp_count < 2:
            raise ValueError(
                "업로드할 Waypoint가 최소 2개 필요합니다."
            )

        if wp_count > 80:
            raise ValueError(
                f"Waypoint가 너무 많습니다: {wp_count}개\n\n"
                "현재 테스트 단계에서는 80개 이하를 권장합니다.\n"
                "3축 경로 창의 Sample Count 또는 "
                "Maximum Waypoints 값을 낮춰주세요."
            )

        # TAKEOFF 및 Return Item을 고려해 충분한 시간 확보
        upload_timeout = max(
            60.0,
            wp_count * 1.2,
        )

        result: Optional[MissionUploadResult] = None

        try:
            if receiver and hasattr(receiver, "pause"):
                receiver.pause()

                # 이미 recv_match 중인 수신 루프가 빠져나올 시간을 확보
                time.sleep(0.4)

            result = upload_mission_to_fc(
                drone=drone,
                mission=self.queued_mission,
                mav_lock=mav_lock,
                home_position=self._get_home_position(),
                include_takeoff=True,
                timeout=upload_timeout,
            )

        finally:
            if receiver and hasattr(receiver, "resume"):
                receiver.resume()

        if result is None:
            raise RuntimeError(
                "Mission Upload 결과가 생성되지 않았습니다."
            )

        self.last_upload_result = result

        if not result.success:
            self.refresh_views()
            raise ValueError(result.message)

        self.refresh_views()

        return result

    def start_uploaded_mission_on_fc(
        self,
        set_auto_mode: bool = True,
    ) -> MissionUploadResult:
        """FC에 업로드된 Mission 실행 명령을 보낸다."""
        if not self.queued_mission:
            raise ValueError(
                "실행할 Queued Mission이 없습니다."
            )

        drone = getattr(
            self.app,
            "drone",
            None,
        )

        if drone is None:
            raise ValueError(
                "드론 연결 객체가 없습니다. "
                "먼저 SITL/MAVLink를 연결하세요."
            )

        if set_auto_mode and hasattr(
            self.app,
            "set_drone_mode",
        ):
            try:
                self.app.set_drone_mode("AUTO")

            except Exception as exc:
                print(
                    "[MISSION CONTROLLER] "
                    "AUTO mode set error:",
                    exc,
                )

        mav_lock = getattr(
            self.app,
            "mav_lock",
            None,
        )

        result = start_uploaded_mission(
            drone=drone,
            mav_lock=mav_lock,
        )

        self.last_upload_result = result

        if not result.success:
            self.refresh_views()
            raise ValueError(result.message)

        self.active_mission = deepcopy(
            self.queued_mission
        )

        self.mission_state = "ACTIVE"
        self.refresh_views()

        return result

    # ============================================================
    # Guided Target
    # ============================================================
    def set_guided_target(
        self,
        lat: float,
        lon: float,
        alt=None,
    ) -> None:
        """Guided Target 상태를 설정한다."""
        self.guided_target = {
            "lat": float(lat),
            "lon": float(lon),
            "alt": (
                None
                if alt is None
                else float(alt)
            ),
        }

        self.mission_state = "GUIDED"
        self.refresh_views()

    def clear_guided_target(self) -> None:
        """Guided Target을 초기화한다."""
        self.guided_target = None

        if self.active_mission:
            self.mission_state = "ACTIVE"

        elif self.queued_mission:
            self.mission_state = "QUEUED"

        elif self.editing_mission:
            self.mission_state = "EDITING"

        else:
            self.mission_state = "IDLE"

        self.refresh_views()