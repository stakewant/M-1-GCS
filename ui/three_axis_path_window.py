"""Three Axis Path Designer Window.

XY, XZ, YZ 투영 경로를 하나의 연속적인 3차원 Waypoint Mission으로
결합하는 Cockpit UI 팝업이다.

기능:
- XY(상단), XZ(정면), YZ(측면) 평면 직접 드로잉
- 상단 네모 + 측면 세모 샘플 생성
- 서로 다른 투영 경로를 하나의 Local ENU 3D 경로로 결합
- 결합 결과의 XY/XZ/YZ 재투영 표시
- 간단한 회전형 3D 미리보기
- 3D 경로 검증
- 지도 중심 기준 위도/경도/고도 변환
- 기존 MissionController의 Editing Mission으로 전달
- 향후 3D 모델 외곽선을 참조선으로 수신

좌표 규칙:
- X = East
- Y = North
- Z = Relative Altitude
"""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ui import cockpit_theme as theme
from path3d import (
    ProjectionFusionError,
    LocalToGeoError,
    Path3DValidationError,
    create_square_triangle_sample,
    fuse_projection_paths,
    convert_local_points_to_geo_alt_points,
    validate_local_3d_path,
    validate_geo_alt_path,
    format_validation_report,
)


Point2D = Tuple[float, float]
Point3D = Tuple[float, float, float]


class ProjectionDrawCanvas(tk.Frame):
    """XY/XZ/YZ 경로 입력용 Canvas 위젯."""

    def __init__(
        self,
        parent,
        plane: str,
        title: str,
        horizontal_span_m: float = 40.0,
        min_altitude_m: float = 10.0,
        max_altitude_m: float = 30.0,
    ):
        super().__init__(
            parent,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )

        self.plane = str(plane).upper().strip()
        self.title_text = title

        if self.plane not in {"XY", "XZ", "YZ"}:
            raise ValueError(f"지원하지 않는 투영 평면입니다: {plane}")

        self.horizontal_span_m = float(horizontal_span_m)
        self.min_altitude_m = float(min_altitude_m)
        self.max_altitude_m = float(max_altitude_m)

        self.margin = 34
        self.min_draw_pixel_distance = 3.0

        self.pixel_path: List[Tuple[float, float]] = []
        self.logical_path: List[Point2D] = []
        self.reference_path: List[Point2D] = []
        self.result_overlay: List[Point2D] = []

        self._drawing = False

        self._build_ui()

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=theme.BG_DARK, height=36)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text=self.title_text,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 11, "bold"),
            anchor="w",
        ).pack(side="left", padx=10)

        self.point_badge_var = tk.StringVar(value="PTS: 0")

        tk.Label(
            header,
            textvariable=self.point_badge_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 8, "bold"),
            padx=7,
            pady=2,
        ).pack(side="right", padx=8)

        self.canvas = tk.Canvas(
            self,
            bg=theme.BG_DARK,
            bd=0,
            highlightthickness=0,
            cursor="crosshair",
        )
        self.canvas.pack(fill="both", expand=True)

        footer = tk.Frame(self, bg=theme.BG_PANEL, height=28)
        footer.pack(side="bottom", fill="x")
        footer.pack_propagate(False)

        self.coordinate_var = tk.StringVar(value="-")

        tk.Label(
            footer,
            textvariable=self.coordinate_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8),
            anchor="w",
        ).pack(side="left", padx=8)

        tk.Label(
            footer,
            text="L-DRAG: DRAW  |  R-CLICK: UNDO",
            bg=theme.BG_PANEL,
            fg=theme.TEXT_DIM,
            font=("Consolas", 7),
            anchor="e",
        ).pack(side="right", padx=8)

        self.canvas.bind("<Configure>", self._on_resize)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Button-3>", self._on_right_click)
        self.canvas.bind("<Motion>", self._on_motion)

    # ============================================================
    # Scale / Data
    # ============================================================
    def set_scale(
        self,
        horizontal_span_m: float,
        min_altitude_m: float,
        max_altitude_m: float,
    ) -> None:
        self.horizontal_span_m = max(1.0, float(horizontal_span_m))
        self.min_altitude_m = float(min_altitude_m)
        self.max_altitude_m = max(
            self.min_altitude_m + 1.0,
            float(max_altitude_m),
        )
        self.redraw()

    def clear_path(self) -> None:
        self.pixel_path.clear()
        self.logical_path.clear()
        self.point_badge_var.set("PTS: 0")
        self.redraw()

    def clear_reference(self) -> None:
        self.reference_path.clear()
        self.redraw()

    def clear_result_overlay(self) -> None:
        self.result_overlay.clear()
        self.redraw()

    def get_logical_path(self) -> List[Point2D]:
        if self.pixel_path:
            self.logical_path = [
                self._canvas_to_logical(x, y)
                for x, y in self.pixel_path
            ]

        return list(self.logical_path)

    def set_logical_path(
        self,
        points: Iterable[Sequence[float]],
    ) -> None:
        self.logical_path = [
            (float(point[0]), float(point[1]))
            for point in points
            if len(point) >= 2
        ]
        self.pixel_path = [
            self._logical_to_canvas(point[0], point[1])
            for point in self.logical_path
        ]
        self.point_badge_var.set(f"PTS: {len(self.logical_path)}")
        self.redraw()

    def set_reference_path(
        self,
        points: Iterable[Sequence[float]],
    ) -> None:
        self.reference_path = [
            (float(point[0]), float(point[1]))
            for point in points
            if len(point) >= 2
        ]
        self.redraw()

    def use_reference_as_path(self) -> bool:
        if len(self.reference_path) < 2:
            return False

        self.set_logical_path(self.reference_path)
        return True

    def set_result_overlay(
        self,
        points: Iterable[Sequence[float]],
    ) -> None:
        self.result_overlay = [
            (float(point[0]), float(point[1]))
            for point in points
            if len(point) >= 2
        ]
        self.redraw()

    # ============================================================
    # Coordinate Mapping
    # ============================================================
    def _plot_bounds(self) -> Tuple[float, float, float, float]:
        width = max(self.canvas.winfo_width(), 200)
        height = max(self.canvas.winfo_height(), 160)

        left = float(self.margin)
        top = float(self.margin)
        right = float(max(self.margin + 1, width - self.margin))
        bottom = float(max(self.margin + 1, height - self.margin))

        return left, top, right, bottom

    def _canvas_to_logical(
        self,
        canvas_x: float,
        canvas_y: float,
    ) -> Point2D:
        left, top, right, bottom = self._plot_bounds()

        normalized_x = (canvas_x - left) / max(1.0, right - left)
        normalized_y = (canvas_y - top) / max(1.0, bottom - top)

        normalized_x = max(0.0, min(1.0, normalized_x))
        normalized_y = max(0.0, min(1.0, normalized_y))

        horizontal_value = (
            normalized_x * self.horizontal_span_m
            - self.horizontal_span_m / 2.0
        )

        if self.plane == "XY":
            vertical_value = (
                (1.0 - normalized_y) * self.horizontal_span_m
                - self.horizontal_span_m / 2.0
            )
        else:
            vertical_value = (
                self.min_altitude_m
                + (1.0 - normalized_y)
                * (self.max_altitude_m - self.min_altitude_m)
            )

        return float(horizontal_value), float(vertical_value)

    def _logical_to_canvas(
        self,
        first_value: float,
        second_value: float,
    ) -> Tuple[float, float]:
        left, top, right, bottom = self._plot_bounds()

        normalized_x = (
            float(first_value) + self.horizontal_span_m / 2.0
        ) / self.horizontal_span_m

        if self.plane == "XY":
            normalized_y = 1.0 - (
                float(second_value) + self.horizontal_span_m / 2.0
            ) / self.horizontal_span_m
        else:
            altitude_span = max(
                1.0,
                self.max_altitude_m - self.min_altitude_m,
            )
            normalized_y = 1.0 - (
                float(second_value) - self.min_altitude_m
            ) / altitude_span

        canvas_x = left + normalized_x * (right - left)
        canvas_y = top + normalized_y * (bottom - top)

        return canvas_x, canvas_y

    def _inside_plot(self, x: float, y: float) -> bool:
        left, top, right, bottom = self._plot_bounds()
        return left <= x <= right and top <= y <= bottom

    # ============================================================
    # Drawing Events
    # ============================================================
    def _on_press(self, event) -> None:
        if not self._inside_plot(event.x, event.y):
            return

        self._drawing = True
        self.pixel_path = [(float(event.x), float(event.y))]
        self.logical_path = []
        self.redraw()

    def _on_drag(self, event) -> None:
        if not self._drawing:
            return

        if not self._inside_plot(event.x, event.y):
            return

        point = (float(event.x), float(event.y))

        if self.pixel_path:
            previous = self.pixel_path[-1]
            distance = math.hypot(
                point[0] - previous[0],
                point[1] - previous[1],
            )

            if distance < self.min_draw_pixel_distance:
                return

        self.pixel_path.append(point)
        self.point_badge_var.set(f"PTS: {len(self.pixel_path)}")
        self.redraw()

    def _on_release(self, _event=None) -> None:
        self._drawing = False
        self.logical_path = [
            self._canvas_to_logical(x, y)
            for x, y in self.pixel_path
        ]
        self.point_badge_var.set(f"PTS: {len(self.logical_path)}")
        self.redraw()

    def _on_right_click(self, _event=None) -> None:
        if self.pixel_path:
            remove_count = max(1, len(self.pixel_path) // 12)
            del self.pixel_path[-remove_count:]

            self.logical_path = [
                self._canvas_to_logical(x, y)
                for x, y in self.pixel_path
            ]

            self.point_badge_var.set(
                f"PTS: {len(self.pixel_path)}"
            )
            self.redraw()

    def _on_motion(self, event) -> None:
        if not self._inside_plot(event.x, event.y):
            self.coordinate_var.set("-")
            return

        first, second = self._canvas_to_logical(
            event.x,
            event.y,
        )

        if self.plane == "XY":
            text = f"X(E): {first:7.2f}m  Y(N): {second:7.2f}m"
        elif self.plane == "XZ":
            text = f"X(E): {first:7.2f}m  Z: {second:7.2f}m"
        else:
            text = f"Y(N): {first:7.2f}m  Z: {second:7.2f}m"

        self.coordinate_var.set(text)

    def _on_resize(self, _event=None) -> None:
        if self.logical_path and not self._drawing:
            self.pixel_path = [
                self._logical_to_canvas(point[0], point[1])
                for point in self.logical_path
            ]

        self.redraw()

    # ============================================================
    # Rendering
    # ============================================================
    def redraw(self) -> None:
        self.canvas.delete("all")
        self._draw_grid()
        self._draw_reference_path()
        self._draw_result_overlay()
        self._draw_user_path()

    def _draw_grid(self) -> None:
        left, top, right, bottom = self._plot_bounds()

        self.canvas.create_rectangle(
            left,
            top,
            right,
            bottom,
            outline=theme.BORDER_DIM,
            width=1,
        )

        divisions = 8

        for index in range(1, divisions):
            ratio = index / divisions
            x = left + ratio * (right - left)
            y = top + ratio * (bottom - top)

            self.canvas.create_line(
                x,
                top,
                x,
                bottom,
                fill="#12352a",
                width=1,
            )
            self.canvas.create_line(
                left,
                y,
                right,
                y,
                fill="#12352a",
                width=1,
            )

        zero_x, zero_y = self._logical_to_canvas(
            0.0,
            0.0 if self.plane == "XY" else self.min_altitude_m,
        )

        self.canvas.create_line(
            zero_x,
            top,
            zero_x,
            bottom,
            fill=theme.BORDER_DIM,
            width=2,
        )

        if self.plane == "XY":
            _, horizontal_zero_y = self._logical_to_canvas(0.0, 0.0)
        else:
            horizontal_zero_y = bottom

        self.canvas.create_line(
            left,
            horizontal_zero_y,
            right,
            horizontal_zero_y,
            fill=theme.BORDER_DIM,
            width=2,
        )

        half_span = self.horizontal_span_m / 2.0

        self.canvas.create_text(
            left,
            bottom + 15,
            text=f"{-half_span:.0f}",
            fill=theme.TEXT_DIM,
            font=("Consolas", 7),
            anchor="w",
        )
        self.canvas.create_text(
            right,
            bottom + 15,
            text=f"{half_span:.0f}",
            fill=theme.TEXT_DIM,
            font=("Consolas", 7),
            anchor="e",
        )

        if self.plane == "XY":
            top_label = f"{half_span:.0f}m"
            bottom_label = f"{-half_span:.0f}m"
            vertical_axis_name = "Y / NORTH"
        else:
            top_label = f"{self.max_altitude_m:.0f}m"
            bottom_label = f"{self.min_altitude_m:.0f}m"
            vertical_axis_name = "Z / ALT"

        self.canvas.create_text(
            left - 5,
            top,
            text=top_label,
            fill=theme.TEXT_DIM,
            font=("Consolas", 7),
            anchor="e",
        )
        self.canvas.create_text(
            left - 5,
            bottom,
            text=bottom_label,
            fill=theme.TEXT_DIM,
            font=("Consolas", 7),
            anchor="e",
        )

        horizontal_axis_name = (
            "X / EAST"
            if self.plane in {"XY", "XZ"}
            else "Y / NORTH"
        )

        self.canvas.create_text(
            (left + right) / 2.0,
            bottom + 15,
            text=horizontal_axis_name,
            fill=theme.TEXT_MUTED,
            font=("Consolas", 7, "bold"),
            anchor="center",
        )
        self.canvas.create_text(
            8,
            (top + bottom) / 2.0,
            text=vertical_axis_name,
            fill=theme.TEXT_MUTED,
            font=("Consolas", 7, "bold"),
            angle=90,
            anchor="center",
        )

    def _draw_polyline(
        self,
        logical_points: Sequence[Point2D],
        color: str,
        width: int,
        dash: Optional[Tuple[int, int]] = None,
        point_color: Optional[str] = None,
    ) -> None:
        if len(logical_points) < 2:
            return

        canvas_points: List[float] = []

        for first, second in logical_points:
            x, y = self._logical_to_canvas(first, second)
            canvas_points.extend([x, y])

        self.canvas.create_line(
            *canvas_points,
            fill=color,
            width=width,
            dash=dash,
            smooth=False,
        )

        if point_color:
            marker_step = max(1, len(logical_points) // 14)

            for index in range(0, len(logical_points), marker_step):
                x, y = self._logical_to_canvas(
                    logical_points[index][0],
                    logical_points[index][1],
                )
                self.canvas.create_oval(
                    x - 2,
                    y - 2,
                    x + 2,
                    y + 2,
                    fill=point_color,
                    outline=point_color,
                )

    def _draw_reference_path(self) -> None:
        self._draw_polyline(
            self.reference_path,
            color=theme.TEXT_DIM,
            width=2,
            dash=(5, 4),
        )

    def _draw_result_overlay(self) -> None:
        self._draw_polyline(
            self.result_overlay,
            color=theme.WARNING,
            width=2,
            dash=(3, 3),
        )

    def _draw_user_path(self) -> None:
        if self.pixel_path and self._drawing:
            logical_points = [
                self._canvas_to_logical(x, y)
                for x, y in self.pixel_path
            ]
        else:
            logical_points = self.get_logical_path()

        self._draw_polyline(
            logical_points,
            color=theme.ACCENT,
            width=3,
            point_color=theme.ACCENT,
        )


class Path3DPreviewCanvas(tk.Frame):
    """간단한 등각 투영 방식의 3D 경로 미리보기."""

    def __init__(self, parent):
        super().__init__(
            parent,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )

        self.local_points: List[Point3D] = []
        self.azimuth_deg = 45.0
        self.elevation_deg = 28.0

        self._drag_start: Optional[Tuple[int, int]] = None
        self._drag_azimuth = self.azimuth_deg
        self._drag_elevation = self.elevation_deg

        self._build_ui()

    def _build_ui(self) -> None:
        header = tk.Frame(self, bg=theme.BG_DARK, height=36)
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="3D PATH PREVIEW",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 11, "bold"),
        ).pack(side="left", padx=10)

        self.view_var = tk.StringVar(value="AZ 45° / EL 28°")

        tk.Label(
            header,
            textvariable=self.view_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8),
        ).pack(side="right", padx=10)

        self.canvas = tk.Canvas(
            self,
            bg=theme.BG_DARK,
            bd=0,
            highlightthickness=0,
            cursor="fleur",
        )
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<Configure>", lambda _e: self.redraw())
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<Double-Button-1>", self.reset_view)

    def set_points(
        self,
        points: Iterable[Sequence[float]],
    ) -> None:
        self.local_points = [
            (float(point[0]), float(point[1]), float(point[2]))
            for point in points
            if len(point) >= 3
        ]
        self.redraw()

    def clear(self) -> None:
        self.local_points.clear()
        self.redraw()

    def reset_view(self, _event=None) -> None:
        self.azimuth_deg = 45.0
        self.elevation_deg = 28.0
        self.redraw()

    def _on_press(self, event) -> None:
        self._drag_start = (event.x, event.y)
        self._drag_azimuth = self.azimuth_deg
        self._drag_elevation = self.elevation_deg

    def _on_drag(self, event) -> None:
        if self._drag_start is None:
            return

        dx = event.x - self._drag_start[0]
        dy = event.y - self._drag_start[1]

        self.azimuth_deg = self._drag_azimuth + dx * 0.45
        self.elevation_deg = max(
            -80.0,
            min(80.0, self._drag_elevation - dy * 0.35),
        )
        self.redraw()

    def _project_point(
        self,
        point: Point3D,
    ) -> Tuple[float, float]:
        x, y, z = point

        azimuth = math.radians(self.azimuth_deg)
        elevation = math.radians(self.elevation_deg)

        x_rotated = x * math.cos(azimuth) - y * math.sin(azimuth)
        y_rotated = x * math.sin(azimuth) + y * math.cos(azimuth)

        screen_x = x_rotated
        screen_y = (
            y_rotated * math.sin(elevation)
            - z * math.cos(elevation)
        )

        return screen_x, screen_y

    def _fit_points(
        self,
        projected: Sequence[Tuple[float, float]],
        padding: float = 38.0,
    ) -> List[Tuple[float, float]]:
        width = max(200.0, float(self.canvas.winfo_width()))
        height = max(160.0, float(self.canvas.winfo_height()))

        if not projected:
            return []

        xs = [point[0] for point in projected]
        ys = [point[1] for point in projected]

        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        span_x = max(1.0, max_x - min_x)
        span_y = max(1.0, max_y - min_y)

        scale = min(
            max(1.0, width - padding * 2.0) / span_x,
            max(1.0, height - padding * 2.0) / span_y,
        )

        center_x = (min_x + max_x) / 2.0
        center_y = (min_y + max_y) / 2.0

        return [
            (
                width / 2.0 + (x - center_x) * scale,
                height / 2.0 + (y - center_y) * scale,
            )
            for x, y in projected
        ]

    def _draw_axes(self) -> None:
        if not self.local_points:
            return

        horizontal_extent = max(
            10.0,
            max(
                max(abs(point[0]), abs(point[1]))
                for point in self.local_points
            ),
        )
        altitude_extent = max(
            10.0,
            max(point[2] for point in self.local_points),
        )

        axis_points = [
            (0.0, 0.0, 0.0),
            (horizontal_extent, 0.0, 0.0),
            (0.0, horizontal_extent, 0.0),
            (0.0, 0.0, altitude_extent),
        ]

        combined = list(self.local_points) + axis_points
        projected = [self._project_point(point) for point in combined]
        fitted = self._fit_points(projected)

        path_count = len(self.local_points)
        origin = fitted[path_count]
        axis_x = fitted[path_count + 1]
        axis_y = fitted[path_count + 2]
        axis_z = fitted[path_count + 3]

        for endpoint, color, label in (
            (axis_x, theme.ERROR, "X/E"),
            (axis_y, theme.INFO, "Y/N"),
            (axis_z, theme.WARNING, "Z"),
        ):
            self.canvas.create_line(
                origin[0],
                origin[1],
                endpoint[0],
                endpoint[1],
                fill=color,
                width=2,
                arrow="last",
            )
            self.canvas.create_text(
                endpoint[0],
                endpoint[1],
                text=label,
                fill=color,
                font=("Consolas", 8, "bold"),
                anchor="sw",
            )

    def redraw(self) -> None:
        self.canvas.delete("all")

        self.view_var.set(
            f"AZ {self.azimuth_deg:.0f}° / EL {self.elevation_deg:.0f}°"
        )

        width = max(200, self.canvas.winfo_width())
        height = max(160, self.canvas.winfo_height())

        for index in range(1, 10):
            x = width * index / 10.0
            y = height * index / 10.0
            self.canvas.create_line(
                x,
                0,
                x,
                height,
                fill="#0d261e",
            )
            self.canvas.create_line(
                0,
                y,
                width,
                y,
                fill="#0d261e",
            )

        if len(self.local_points) < 2:
            self.canvas.create_text(
                width / 2,
                height / 2,
                text="FUSE 3D PATH TO PREVIEW",
                fill=theme.TEXT_DIM,
                font=("Consolas", 12, "bold"),
            )
            return

        self._draw_axes()

        projected = [
            self._project_point(point)
            for point in self.local_points
        ]
        fitted = self._fit_points(projected)

        line_points: List[float] = []
        for x, y in fitted:
            line_points.extend([x, y])

        self.canvas.create_line(
            *line_points,
            fill=theme.ACCENT,
            width=3,
            smooth=False,
        )

        marker_step = max(1, len(fitted) // 20)

        for index in range(0, len(fitted), marker_step):
            x, y = fitted[index]
            self.canvas.create_oval(
                x - 3,
                y - 3,
                x + 3,
                y + 3,
                fill=theme.WARNING,
                outline=theme.WARNING,
            )

        start_x, start_y = fitted[0]
        end_x, end_y = fitted[-1]

        self.canvas.create_oval(
            start_x - 6,
            start_y - 6,
            start_x + 6,
            start_y + 6,
            fill=theme.SUCCESS,
            outline="white",
        )
        self.canvas.create_text(
            start_x + 8,
            start_y,
            text="START",
            fill=theme.SUCCESS,
            font=("Consolas", 8, "bold"),
            anchor="w",
        )

        self.canvas.create_oval(
            end_x - 6,
            end_y - 6,
            end_x + 6,
            end_y + 6,
            fill=theme.ERROR,
            outline="white",
        )
        self.canvas.create_text(
            end_x + 8,
            end_y,
            text="END",
            fill=theme.ERROR,
            font=("Consolas", 8, "bold"),
            anchor="w",
        )


class ThreeAxisPathWindow(tk.Toplevel):
    """XY/XZ/YZ 기반 통합 3D Mission 설계 창."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("Three Axis 3D Path Designer")
        self.geometry("1480x900")
        self.minsize(1180, 760)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.fusion_result: Optional[Dict[str, Any]] = None
        self.local_validation_result: Optional[Dict[str, Any]] = None
        self.geo_validation_result: Optional[Dict[str, Any]] = None
        self.geo_alt_points: List[Tuple[float, float, float]] = []
        self.model_projection_data: Dict[str, List[Point2D]] = {}

        self.span_var = tk.StringVar(value="40")
        self.min_alt_var = tk.StringVar(value="10")
        self.max_alt_var = tk.StringVar(value="30")
        self.waypoint_count_var = tk.StringVar(value="40")
        self.heading_var = tk.StringVar(value="0")
        self.fusion_mode_var = tk.StringVar(value="SHARED_AXIS")
        self.altitude_source_var = tk.StringVar(value="XZ")
        self.return_mode_var = tk.StringVar(value="NONE")
        self.center_mode_var = tk.StringVar(value="BOUNDS")
        self.xy_closed_var = tk.BooleanVar(value=True)

        self.header_badge_var = tk.StringVar(value="3D PATH: EMPTY")
        self.status_var = tk.StringVar(
            value="STATUS: XY 수평 경로와 XZ 또는 YZ 고도 경로를 입력하세요."
        )
        self.origin_var = tk.StringVar(value="ORIGIN: MAP CENTER")

        self._build_ui()
        self.withdraw()

    # ============================================================
    # Window Control
    # ============================================================
    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.after(80, self._redraw_all)
        self._update_origin_label()

    def hide(self) -> None:
        self.withdraw()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    # ============================================================
    # UI Build
    # ============================================================
    def _build_ui(self) -> None:
        self._build_header()
        self._build_settings_bar()
        self._build_projection_area()
        self._build_preview_area()
        self._build_bottom_bar()

    def _build_header(self) -> None:
        header = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=66,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        header.pack(side="top", fill="x")
        header.pack_propagate(False)

        title_box = tk.Frame(header, bg=theme.BG_DARK)
        title_box.pack(side="left", fill="y", padx=14)

        tk.Label(
            title_box,
            text="THREE AXIS 3D PATH DESIGNER",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 20, "bold"),
            anchor="w",
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(
            title_box,
            text="XY Horizontal Path + XZ/YZ Altitude Profile → Integrated 3D Mission",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(anchor="w")

        tk.Label(
            header,
            textvariable=self.header_badge_var,
            bg=theme.ACCENT_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
            padx=10,
            pady=4,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        ).pack(side="right", padx=12)

    def _build_settings_bar(self) -> None:
        bar = tk.Frame(
            self,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        )
        bar.pack(side="top", fill="x", padx=10, pady=(10, 5))

        self._setting_entry(bar, "SPAN(m)", self.span_var, width=7)
        self._setting_entry(bar, "MIN ALT", self.min_alt_var, width=7)
        self._setting_entry(bar, "MAX ALT", self.max_alt_var, width=7)
        self._setting_entry(bar, "WPs", self.waypoint_count_var, width=6)
        self._setting_entry(bar, "HEADING", self.heading_var, width=7)

        self._setting_option(
            bar,
            "FUSION",
            self.fusion_mode_var,
            ("SHARED_AXIS", "PROGRESS"),
            width=13,
        )
        self._setting_option(
            bar,
            "ALT SOURCE",
            self.altitude_source_var,
            ("XZ", "YZ", "AVERAGE", "WEIGHTED", "MAX", "MIN"),
            width=10,
        )
        self._setting_option(
            bar,
            "RETURN",
            self.return_mode_var,
            ("NONE", "HOME", "START", "LAND_END"),
            width=10,
        )
        self._setting_option(
            bar,
            "CENTER",
            self.center_mode_var,
            ("BOUNDS", "START", "MEAN", "NONE"),
            width=9,
        )

        tk.Checkbutton(
            bar,
            text="XY CLOSED",
            variable=self.xy_closed_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            selectcolor=theme.BG_DARK,
            activebackground=theme.BG_PANEL,
            activeforeground=theme.ACCENT,
            font=theme.FONT_SMALL,
        ).pack(side="left", padx=8, pady=8)

        self._small_button(
            bar,
            "APPLY SCALE",
            self.apply_scale_settings,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(side="right", padx=8, pady=7)

    def _build_projection_area(self) -> None:
        area = tk.Frame(self, bg=theme.BG_MAIN)
        area.pack(fill="both", expand=True, padx=10, pady=5)

        for column in range(3):
            area.grid_columnconfigure(column, weight=1, uniform="projection")
        area.grid_rowconfigure(0, weight=1)

        span = float(self.span_var.get())
        min_alt = float(self.min_alt_var.get())
        max_alt = float(self.max_alt_var.get())

        self.xy_canvas = ProjectionDrawCanvas(
            area,
            plane="XY",
            title="TOP VIEW · XY · HORIZONTAL PATH",
            horizontal_span_m=span,
            min_altitude_m=min_alt,
            max_altitude_m=max_alt,
        )
        self.xy_canvas.grid(
            row=0,
            column=0,
            sticky="nsew",
            padx=(0, 5),
        )

        self.xz_canvas = ProjectionDrawCanvas(
            area,
            plane="XZ",
            title="FRONT VIEW · XZ · ALTITUDE PROFILE",
            horizontal_span_m=span,
            min_altitude_m=min_alt,
            max_altitude_m=max_alt,
        )
        self.xz_canvas.grid(
            row=0,
            column=1,
            sticky="nsew",
            padx=5,
        )

        self.yz_canvas = ProjectionDrawCanvas(
            area,
            plane="YZ",
            title="SIDE VIEW · YZ · ALTITUDE PROFILE",
            horizontal_span_m=span,
            min_altitude_m=min_alt,
            max_altitude_m=max_alt,
        )
        self.yz_canvas.grid(
            row=0,
            column=2,
            sticky="nsew",
            padx=(5, 0),
        )

    def _build_preview_area(self) -> None:
        preview_area = tk.Frame(self, bg=theme.BG_MAIN, height=290)
        preview_area.pack(fill="x", padx=10, pady=5)
        preview_area.pack_propagate(False)

        self.preview_canvas = Path3DPreviewCanvas(preview_area)
        self.preview_canvas.pack(side="left", fill="both", expand=True)

        diagnostics_panel = tk.Frame(
            preview_area,
            bg=theme.BG_PANEL,
            width=390,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        diagnostics_panel.pack(side="right", fill="y", padx=(8, 0))
        diagnostics_panel.pack_propagate(False)

        header = tk.Frame(diagnostics_panel, bg=theme.BG_DARK, height=36)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="PATH DIAGNOSTICS",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 11, "bold"),
        ).pack(side="left", padx=10)

        self.diagnostics_text = tk.Text(
            diagnostics_panel,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            selectbackground=theme.ACCENT_DARK,
            font=("Consolas", 9),
            relief="flat",
            bd=0,
            wrap="word",
            state="disabled",
        )
        self.diagnostics_text.pack(
            fill="both",
            expand=True,
            padx=8,
            pady=8,
        )

        self._set_diagnostics_text(
            "No fused path.\n\n"
            "1. Draw XY horizontal path.\n"
            "2. Draw XZ or YZ altitude profile.\n"
            "3. Press FUSE 3D PATH."
        )

    def _build_bottom_bar(self) -> None:
        bottom = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=86,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        bottom.pack(side="bottom", fill="x")
        bottom.pack_propagate(False)

        button_row = tk.Frame(bottom, bg=theme.BG_DARK)
        button_row.pack(side="top", fill="x", padx=10, pady=(7, 3))

        self._action_button(
            button_row,
            "LOAD SAMPLE",
            self.load_square_triangle_sample,
            bg=theme.PURPLE,
            fg="white",
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "USE MODEL OUTLINE",
            self.use_model_outline_as_path,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "CLEAR ALL",
            self.clear_all,
            bg=theme.ERROR,
            fg="white",
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "FUSE 3D PATH",
            self.fuse_3d_path,
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "VALIDATE",
            self.validate_current_path,
            bg=theme.INFO,
            fg="white",
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "APPLY TO MISSION",
            self.apply_to_mission,
            bg=theme.SUCCESS,
            fg="white",
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "MISSION CONTROL",
            self.open_mission_control,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "CLOSE",
            self.hide,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
        ).pack(side="right", padx=4)

        status_row = tk.Frame(bottom, bg=theme.BG_DARK)
        status_row.pack(side="bottom", fill="x", padx=12, pady=(0, 7))

        tk.Label(
            status_row,
            textvariable=self.status_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        tk.Label(
            status_row,
            textvariable=self.origin_var,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 9, "bold"),
            anchor="e",
        ).pack(side="right")

    # ============================================================
    # Widget Helpers
    # ============================================================
    def _setting_entry(
        self,
        parent,
        label: str,
        variable: tk.StringVar,
        width: int,
    ) -> None:
        box = tk.Frame(parent, bg=theme.BG_PANEL)
        box.pack(side="left", padx=5, pady=5)

        tk.Label(
            box,
            text=label,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8, "bold"),
        ).pack(anchor="w")

        tk.Entry(
            box,
            textvariable=variable,
            width=width,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
            font=("Consolas", 9),
        ).pack(anchor="w")

    def _setting_option(
        self,
        parent,
        label: str,
        variable: tk.StringVar,
        values: Sequence[str],
        width: int,
    ) -> None:
        box = tk.Frame(parent, bg=theme.BG_PANEL)
        box.pack(side="left", padx=5, pady=5)

        tk.Label(
            box,
            text=label,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8, "bold"),
        ).pack(anchor="w")

        menu = tk.OptionMenu(box, variable, *values)
        menu.config(
            width=width,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
            font=("Consolas", 8, "bold"),
        )
        menu["menu"].config(
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
        )
        menu.pack(anchor="w")

    def _small_button(
        self,
        parent,
        text: str,
        command,
        bg: str,
        fg: str,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            cursor="hand2",
        )

    def _action_button(
        self,
        parent,
        text: str,
        command,
        bg: str,
        fg: str,
    ) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=theme.ACCENT_DARK,
            activeforeground=theme.TEXT_MAIN,
            font=theme.FONT_BUTTON_SMALL,
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
            padx=9,
            pady=4,
            cursor="hand2",
        )

    # ============================================================
    # Settings
    # ============================================================
    def _read_settings(self) -> Dict[str, Any]:
        try:
            span_m = float(self.span_var.get())
            min_altitude_m = float(self.min_alt_var.get())
            max_altitude_m = float(self.max_alt_var.get())
            waypoint_count = int(self.waypoint_count_var.get())
            heading_deg = float(self.heading_var.get())
        except ValueError as exc:
            raise ValueError(
                "SPAN, ALT, WPs, HEADING 값은 숫자여야 합니다."
            ) from exc

        if span_m <= 0:
            raise ValueError("SPAN(m)은 0보다 커야 합니다.")

        if min_altitude_m <= 0:
            raise ValueError("MIN ALT는 0보다 커야 합니다.")

        if max_altitude_m <= min_altitude_m:
            raise ValueError("MAX ALT는 MIN ALT보다 커야 합니다.")

        if not 4 <= waypoint_count <= 80:
            raise ValueError("WPs는 4~80 범위로 설정하세요.")

        return {
            "span_m": span_m,
            "min_altitude_m": min_altitude_m,
            "max_altitude_m": max_altitude_m,
            "waypoint_count": waypoint_count,
            "heading_deg": heading_deg,
            "fusion_mode": self.fusion_mode_var.get().upper(),
            "altitude_source": self.altitude_source_var.get().upper(),
            "return_mode": self.return_mode_var.get().upper(),
            "center_mode": self.center_mode_var.get().upper(),
            "xy_closed": bool(self.xy_closed_var.get()),
        }

    def apply_scale_settings(self) -> None:
        try:
            settings = self._read_settings()

            for canvas in (
                self.xy_canvas,
                self.xz_canvas,
                self.yz_canvas,
            ):
                canvas.set_scale(
                    horizontal_span_m=settings["span_m"],
                    min_altitude_m=settings["min_altitude_m"],
                    max_altitude_m=settings["max_altitude_m"],
                )

            self._clear_fused_result()
            self.status_var.set(
                "STATUS: 좌표 축척이 적용되었습니다. 기존 입력은 새 축척으로 다시 표시됩니다."
            )

        except Exception as exc:
            messagebox.showerror("Scale Setting Error", str(exc))

    # ============================================================
    # Input / Sample / Model Outline
    # ============================================================
    def load_square_triangle_sample(self) -> None:
        try:
            settings = self._read_settings()

            sample = create_square_triangle_sample(
                size_m=settings["span_m"] * 0.8,
                minimum_altitude_m=settings["min_altitude_m"],
                maximum_altitude_m=settings["max_altitude_m"],
            )

            self.xy_canvas.set_logical_path(sample["xy"])
            self.xz_canvas.set_logical_path(sample["xz"])
            self.yz_canvas.clear_path()

            self.altitude_source_var.set("XZ")
            self.fusion_mode_var.set("SHARED_AXIS")
            self.xy_closed_var.set(True)

            self._clear_fused_result()
            self.status_var.set(
                "STATUS: 샘플 로드 완료 — 위에서는 네모, 측면에서는 세모가 되도록 설정했습니다."
            )

        except Exception as exc:
            messagebox.showerror("Sample Load Error", str(exc))

    def load_projection_data(
        self,
        projection_data: Mapping[str, Any],
        use_as_path: bool = False,
    ) -> None:
        """3D 모델 외곽선 창의 XY/XZ/YZ 결과를 수신한다.

        projection_data는 다음 두 형태를 모두 지원한다.

        {
            "xy": [...],
            "xz": [...],
            "yz": [...],
        }

        또는

        {
            "projection_paths": {
                "xy": [...],
                "xz": [...],
                "yz": [...],
            }
        }
        """
        raw_paths = projection_data.get(
            "projection_paths",
            projection_data,
        )

        normalized: Dict[str, List[Point2D]] = {}

        for name in ("xy", "xz", "yz"):
            points = raw_paths.get(name, [])
            normalized[name] = [
                (float(point[0]), float(point[1]))
                for point in points
                if len(point) >= 2
            ]

        self.model_projection_data = normalized

        self.xy_canvas.set_reference_path(normalized["xy"])
        self.xz_canvas.set_reference_path(normalized["xz"])
        self.yz_canvas.set_reference_path(normalized["yz"])

        if use_as_path:
            self.use_model_outline_as_path()

        self.header_badge_var.set("3D MODEL: LOADED")
        self.status_var.set(
            "STATUS: 3D 모델 외곽선을 회색 참조선으로 불러왔습니다."
        )
        self.show()

    def use_model_outline_as_path(self) -> None:
        used_count = 0

        for canvas in (
            self.xy_canvas,
            self.xz_canvas,
            self.yz_canvas,
        ):
            if canvas.use_reference_as_path():
                used_count += 1

        if used_count == 0:
            messagebox.showinfo(
                "Model Outline",
                "불러온 3D 모델 외곽선이 없습니다.",
            )
            return

        self._clear_fused_result()
        self.status_var.set(
            f"STATUS: {used_count}개 투영 외곽선을 편집 경로로 복사했습니다."
        )

    def _collect_projection_paths(self) -> Dict[str, List[Point2D]]:
        projection_paths: Dict[str, List[Point2D]] = {}

        xy_points = self.xy_canvas.get_logical_path()
        xz_points = self.xz_canvas.get_logical_path()
        yz_points = self.yz_canvas.get_logical_path()

        if len(xy_points) >= 2:
            projection_paths["xy"] = xy_points

        if len(xz_points) >= 2:
            projection_paths["xz"] = xz_points

        if len(yz_points) >= 2:
            projection_paths["yz"] = yz_points

        if "xy" not in projection_paths:
            raise ValueError(
                "XY 상단 경로가 필요합니다. 위에서 본 수평 이동 경로를 그려주세요."
            )

        if "xz" not in projection_paths and "yz" not in projection_paths:
            raise ValueError(
                "XZ 또는 YZ 고도 경로가 필요합니다. 측면에서 본 고도 변화를 그려주세요."
            )

        return projection_paths

    # ============================================================
    # Fusion / Preview
    # ============================================================
    def fuse_3d_path(self) -> Optional[Dict[str, Any]]:
        try:
            settings = self._read_settings()
            projection_paths = self._collect_projection_paths()

            altitude_source = settings["altitude_source"]

            if altitude_source == "XZ" and "xz" not in projection_paths:
                altitude_source = "YZ"
            elif altitude_source == "YZ" and "yz" not in projection_paths:
                altitude_source = "XZ"
            elif altitude_source in {"AVERAGE", "WEIGHTED", "MAX", "MIN"}:
                if not (
                    "xz" in projection_paths
                    and "yz" in projection_paths
                ):
                    altitude_source = (
                        "XZ"
                        if "xz" in projection_paths
                        else "YZ"
                    )

            self.fusion_result = fuse_projection_paths(
                projection_paths=projection_paths,
                target_count=settings["waypoint_count"],
                fusion_mode=settings["fusion_mode"],
                altitude_source=altitude_source,
                base_altitude=settings["min_altitude_m"],
                minimum_altitude=settings["min_altitude_m"],
                xy_closed=settings["xy_closed"],
                xz_closed=False,
                yz_closed=False,
                include_xy_closure=False,
                auto_scale_shared_axes=True,
            )

            local_points = self.fusion_result["local_points"]
            result_projections = self.fusion_result["result_projections"]

            self.preview_canvas.set_points(local_points)
            self.xy_canvas.set_result_overlay(result_projections.get("xy", []))
            self.xz_canvas.set_result_overlay(result_projections.get("xz", []))
            self.yz_canvas.set_result_overlay(result_projections.get("yz", []))

            diagnostics = self.fusion_result.get("diagnostics", {})

            self._set_diagnostics_text(
                self._format_fusion_diagnostics(diagnostics)
            )

            self.local_validation_result = None
            self.geo_validation_result = None
            self.geo_alt_points = []

            self.header_badge_var.set(
                f"3D PATH: {len(local_points)} WPs"
            )
            self.status_var.set(
                "STATUS: 3축 경로를 하나의 연속적인 3D 경로로 결합했습니다."
            )

            return self.fusion_result

        except (
            ValueError,
            ProjectionFusionError,
            Path3DValidationError,
        ) as exc:
            self.header_badge_var.set("3D PATH: ERROR")
            self.status_var.set(f"STATUS: 결합 실패 — {exc}")
            messagebox.showerror("3D Path Fusion Error", str(exc))
            return None

        except Exception as exc:
            self.header_badge_var.set("3D PATH: ERROR")
            self.status_var.set(f"STATUS: 예기치 않은 오류 — {exc}")
            messagebox.showerror("3D Path Fusion Error", str(exc))
            return None

    def _format_fusion_diagnostics(
        self,
        diagnostics: Mapping[str, Any],
    ) -> str:
        return (
            "3D FUSION RESULT\n"
            "=" * 34
            + "\n"
            f"Mode             : {diagnostics.get('fusion_mode', '-')}\n"
            f"Altitude Source  : {diagnostics.get('altitude_source', '-')}\n"
            f"Waypoint Count   : {diagnostics.get('point_count', 0)}\n"
            f"East Range       : {diagnostics.get('min_east_m', 0.0):.2f} ~ "
            f"{diagnostics.get('max_east_m', 0.0):.2f}m\n"
            f"North Range      : {diagnostics.get('min_north_m', 0.0):.2f} ~ "
            f"{diagnostics.get('max_north_m', 0.0):.2f}m\n"
            f"Altitude Range   : {diagnostics.get('min_altitude_m', 0.0):.2f} ~ "
            f"{diagnostics.get('max_altitude_m', 0.0):.2f}m\n"
            f"3D Distance      : {diagnostics.get('total_3d_distance_m', 0.0):.2f}m\n"
            f"Max Segment      : {diagnostics.get('maximum_segment_distance_m', 0.0):.2f}m\n"
            f"Max Alt Change   : {diagnostics.get('maximum_altitude_change_m', 0.0):.2f}m\n"
            "\nYellow dashed line is the fused result."
        )

    # ============================================================
    # Validation
    # ============================================================
    def validate_current_path(self) -> Optional[Dict[str, Any]]:
        if not self.fusion_result:
            if self.fuse_3d_path() is None:
                return None

        try:
            settings = self._read_settings()
            local_points = self.fusion_result["local_points"]

            self.local_validation_result = validate_local_3d_path(
                local_points=local_points,
                max_waypoints=80,
                min_altitude_m=settings["min_altitude_m"],
                max_altitude_m=settings["max_altitude_m"],
                max_altitude_change_m=max(
                    20.0,
                    settings["max_altitude_m"]
                    - settings["min_altitude_m"],
                ),
                max_climb_angle_deg=60.0,
                require_closed_path=False,
            )

            report = format_validation_report(
                self.local_validation_result
            )
            self._set_diagnostics_text(report)

            if self.local_validation_result.get("is_valid"):
                self.header_badge_var.set("3D PATH: VALID")
                self.status_var.set(
                    "STATUS: Local ENU 3D 경로 검증을 통과했습니다."
                )
                messagebox.showinfo(
                    "3D Path Validation",
                    report,
                )
            else:
                self.header_badge_var.set("3D PATH: INVALID")
                self.status_var.set(
                    "STATUS: 3D 경로 검증 오류를 확인하세요."
                )
                messagebox.showwarning(
                    "3D Path Validation",
                    report,
                )

            return self.local_validation_result

        except Exception as exc:
            messagebox.showerror("3D Path Validation Error", str(exc))
            return None

    # ============================================================
    # Mission Apply
    # ============================================================
    def _get_map_origin(self) -> Tuple[float, float]:
        map_widget = getattr(self.parent, "map_widget", None)

        if map_widget is not None and hasattr(map_widget, "get_position"):
            try:
                latitude, longitude = map_widget.get_position()
                return float(latitude), float(longitude)
            except Exception:
                pass

        try:
            latitude = float(self.parent.lat_entry.get())
            longitude = float(self.parent.lon_entry.get())
            return latitude, longitude
        except Exception as exc:
            raise ValueError(
                "지도 중심 좌표 또는 HOME 좌표를 가져올 수 없습니다."
            ) from exc

    def apply_to_mission(self) -> None:
        if not self.fusion_result:
            if self.fuse_3d_path() is None:
                return

        try:
            settings = self._read_settings()
            local_points = self.fusion_result["local_points"]

            self.local_validation_result = validate_local_3d_path(
                local_points=local_points,
                max_waypoints=80,
                min_altitude_m=settings["min_altitude_m"],
                max_altitude_m=settings["max_altitude_m"],
                max_altitude_change_m=max(
                    20.0,
                    settings["max_altitude_m"]
                    - settings["min_altitude_m"],
                ),
                max_climb_angle_deg=60.0,
                require_closed_path=False,
            )

            if not self.local_validation_result.get("is_valid"):
                report = format_validation_report(
                    self.local_validation_result
                )
                self._set_diagnostics_text(report)

                proceed = messagebox.askyesno(
                    "3D Path Validation",
                    "3D 경로에 검증 오류가 있습니다.\n\n"
                    f"{report}\n\n"
                    "그래도 Mission으로 생성하시겠습니까?",
                )

                if not proceed:
                    return

            origin_lat, origin_lon = self._get_map_origin()

            self.geo_alt_points = convert_local_points_to_geo_alt_points(
                local_points=local_points,
                origin_lat=origin_lat,
                origin_lon=origin_lon,
                center_mode=settings["center_mode"],
                heading_deg=settings["heading_deg"],
                altitude_offset_m=0.0,
                minimum_altitude_m=settings["min_altitude_m"],
                maximum_altitude_m=settings["max_altitude_m"],
            )

            self.geo_validation_result = validate_geo_alt_path(
                geo_alt_points=self.geo_alt_points,
                max_waypoints=80,
                min_altitude_m=settings["min_altitude_m"],
                max_altitude_m=settings["max_altitude_m"],
                max_altitude_change_m=max(
                    20.0,
                    settings["max_altitude_m"]
                    - settings["min_altitude_m"],
                ),
                max_climb_angle_deg=60.0,
                require_closed_path=False,
            )

            mission_controller = getattr(
                self.parent,
                "mission_controller",
                None,
            )

            if mission_controller is None:
                raise RuntimeError(
                    "parent.mission_controller를 찾을 수 없습니다."
                )

            if not hasattr(
                mission_controller,
                "create_editing_from_3d_points",
            ):
                raise RuntimeError(
                    "MissionController에 create_editing_from_3d_points()가 없습니다. "
                    "앞에서 수정한 mission_controller.py를 적용하세요."
                )

            projection_paths = self._collect_projection_paths()

            mission_meta = {
                "source_window": "ThreeAxisPathWindow",
                "fusion_settings": dict(
                    self.fusion_result.get("settings", {})
                ),
                "fusion_diagnostics": dict(
                    self.fusion_result.get("diagnostics", {})
                ),
                "local_validation": self.local_validation_result,
                "geo_validation": self.geo_validation_result,
                "origin_lat": origin_lat,
                "origin_lon": origin_lon,
                "heading_deg": settings["heading_deg"],
                "center_mode": settings["center_mode"],
                "model_outline_used": bool(
                    self.model_projection_data
                ),
            }

            mission = mission_controller.create_editing_from_3d_points(
                geo_alt_points=self.geo_alt_points,
                source="THREE_AXIS",
                return_mode=settings["return_mode"],
                meta=mission_meta,
                max_waypoints=settings["waypoint_count"],
                projection_paths=projection_paths,
                local_points=local_points,
            )

            if hasattr(self.parent, "focus_map_to_geo_points"):
                try:
                    self.parent.focus_map_to_geo_points(
                        [
                            (point[0], point[1])
                            for point in self.geo_alt_points
                        ]
                    )
                except Exception as exc:
                    print("[3D PATH] map focus error:", exc)

            self.header_badge_var.set(
                f"MISSION: {len(mission.get('waypoints', []))} WPs"
            )
            self.status_var.set(
                "STATUS: 통합 3D 경로를 Editing Mission으로 전달했습니다."
            )

            messagebox.showinfo(
                "3D Mission Created",
                "3축 통합 Mission 생성 완료\n\n"
                f"Waypoints : {len(mission.get('waypoints', []))}\n"
                f"Altitude  : {mission.get('min_altitude_m', 0.0):.1f}m "
                f"~ {mission.get('max_altitude_m', 0.0):.1f}m\n"
                f"Origin    : {origin_lat:.6f}, {origin_lon:.6f}\n"
                f"Return    : {settings['return_mode']}",
            )

        except (
            ValueError,
            ProjectionFusionError,
            LocalToGeoError,
            Path3DValidationError,
            RuntimeError,
        ) as exc:
            self.header_badge_var.set("MISSION: ERROR")
            self.status_var.set(f"STATUS: Mission 생성 실패 — {exc}")
            messagebox.showerror("3D Mission Create Error", str(exc))

        except Exception as exc:
            self.header_badge_var.set("MISSION: ERROR")
            self.status_var.set(f"STATUS: 예기치 않은 오류 — {exc}")
            messagebox.showerror("3D Mission Create Error", str(exc))

    # ============================================================
    # Control / Clear / Refresh
    # ============================================================
    def clear_all(self) -> None:
        for canvas in (
            self.xy_canvas,
            self.xz_canvas,
            self.yz_canvas,
        ):
            canvas.clear_path()
            canvas.clear_result_overlay()

        self.preview_canvas.clear()
        self.fusion_result = None
        self.local_validation_result = None
        self.geo_validation_result = None
        self.geo_alt_points = []

        self.header_badge_var.set("3D PATH: EMPTY")
        self.status_var.set(
            "STATUS: 경로 입력이 초기화되었습니다. 모델 외곽선 참조선은 유지됩니다."
        )
        self._set_diagnostics_text("No fused path.")

    def _clear_fused_result(self) -> None:
        self.fusion_result = None
        self.local_validation_result = None
        self.geo_validation_result = None
        self.geo_alt_points = []

        self.preview_canvas.clear()

        for canvas in (
            self.xy_canvas,
            self.xz_canvas,
            self.yz_canvas,
        ):
            canvas.clear_result_overlay()

        self.header_badge_var.set("3D PATH: EDITING")
        self._set_diagnostics_text("Input changed. Fuse the 3D path again.")

    def _redraw_all(self) -> None:
        for canvas in (
            self.xy_canvas,
            self.xz_canvas,
            self.yz_canvas,
        ):
            canvas.redraw()

        self.preview_canvas.redraw()

    def _set_diagnostics_text(self, text: str) -> None:
        self.diagnostics_text.config(state="normal")
        self.diagnostics_text.delete("1.0", "end")
        self.diagnostics_text.insert("1.0", str(text))
        self.diagnostics_text.config(state="disabled")

    def _update_origin_label(self) -> None:
        try:
            latitude, longitude = self._get_map_origin()
            self.origin_var.set(
                f"ORIGIN: {latitude:.6f}, {longitude:.6f}"
            )
        except Exception:
            self.origin_var.set("ORIGIN: MAP CENTER")

    def open_mission_control(self) -> None:
        if hasattr(self.parent, "open_mission_manager_window"):
            self.parent.open_mission_manager_window()
            return

        if hasattr(self.parent, "open_mission_manager"):
            self.parent.open_mission_manager()
            return

        if hasattr(self.parent, "open_mission_control"):
            self.parent.open_mission_control()
            return

        mission_manager = getattr(
            self.parent,
            "mission_manager_window",
            None,
        )

        if mission_manager is not None:
            if hasattr(mission_manager, "show"):
                mission_manager.show()
            elif hasattr(mission_manager, "deiconify"):
                mission_manager.deiconify()
            return

        messagebox.showinfo(
            "Mission Control",
            "Mission Manager 열기 함수를 찾을 수 없습니다.",
        )
