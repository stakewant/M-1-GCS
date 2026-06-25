"""3D Model Outline Extractor Window.

OBJ/STL 등의 3D 모델을 불러와 XY, XZ, YZ 세 방향의 실루엣 외곽선을
추출하고, ThreeAxisPathWindow에 참조 경로 또는 실제 편집 경로로 전달한다.

처리 흐름
---------
3D Model File
    -> Mesh Load
    -> Center / Scale / Rotate
    -> Orthographic Projection
    -> Triangle Rasterization
    -> External Contour Extraction
    -> Path Simplification / Resampling
    -> XY / XZ / YZ Projection Paths
    -> ThreeAxisPathWindow

지원 형식
---------
- 기본 지원: OBJ, STL
- 선택 지원: PLY, GLB, GLTF 등
  trimesh가 설치되어 있으면 추가 형식을 읽을 수 있다.

좌표 규칙
---------
- XY = Top View   = (East, North)
- XZ = Front View = (East, Up)
- YZ = Side View  = (North, Up)

주의
----
추출된 실루엣은 비행 안전성이 검증된 Mission이 아니다. 반드시 3축 경로
설계 창에서 Waypoint 수, 고도, 상승각, 지오펜스 등을 검증해야 한다.
"""

from __future__ import annotations

import math
import os
import struct
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageTk

from ui import cockpit_theme as theme

try:
    import trimesh  # type: ignore
except Exception:
    trimesh = None

try:
    from path3d.path_resampler import resample_path
except Exception:
    resample_path = None


Point2D = Tuple[float, float]
Point3D = Tuple[float, float, float]
Face3 = Tuple[int, int, int]


class ModelOutlineError(ValueError):
    """3D 모델 로드 또는 외곽선 추출 오류."""


@dataclass
class MeshData:
    """3D Mesh의 최소 데이터 구조."""

    vertices: np.ndarray
    faces: np.ndarray
    source_path: str
    loader_name: str

    @property
    def vertex_count(self) -> int:
        return int(len(self.vertices))

    @property
    def face_count(self) -> int:
        return int(len(self.faces))


@dataclass
class ProjectionResult:
    """한 투영 방향의 외곽선 추출 결과."""

    plane: str
    path_points: List[Point2D]
    raw_contour_count: int
    raw_point_count: int
    mask: np.ndarray
    preview_bgr: np.ndarray
    bounds: Tuple[float, float, float, float]


# ======================================================================
# Mesh loading
# ======================================================================
def _triangulate_polygon(indices: Sequence[int]) -> List[Face3]:
    """N-gon vertex index를 triangle fan으로 변환한다."""
    if len(indices) < 3:
        return []

    first = int(indices[0])
    result: List[Face3] = []

    for index in range(1, len(indices) - 1):
        result.append((first, int(indices[index]), int(indices[index + 1])))

    return result


def _load_obj_fallback(file_path: str) -> MeshData:
    """외부 라이브러리 없이 OBJ의 v/f 레코드를 읽는다."""
    vertices: List[Point3D] = []
    faces: List[Face3] = []

    with open(file_path, "r", encoding="utf-8", errors="ignore") as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            line = raw_line.strip()

            if not line or line.startswith("#"):
                continue

            parts = line.split()
            record_type = parts[0].lower()

            if record_type == "v" and len(parts) >= 4:
                try:
                    vertices.append(
                        (float(parts[1]), float(parts[2]), float(parts[3]))
                    )
                except ValueError as exc:
                    raise ModelOutlineError(
                        f"OBJ vertex parsing error at line {line_number}."
                    ) from exc

            elif record_type == "f" and len(parts) >= 4:
                face_indices: List[int] = []

                for token in parts[1:]:
                    vertex_token = token.split("/")[0]

                    if not vertex_token:
                        continue

                    try:
                        obj_index = int(vertex_token)
                    except ValueError as exc:
                        raise ModelOutlineError(
                            f"OBJ face parsing error at line {line_number}."
                        ) from exc

                    if obj_index > 0:
                        zero_based = obj_index - 1
                    else:
                        zero_based = len(vertices) + obj_index

                    face_indices.append(zero_based)

                faces.extend(_triangulate_polygon(face_indices))

    if len(vertices) < 3:
        raise ModelOutlineError("OBJ 파일에서 유효한 vertex를 찾지 못했습니다.")

    valid_faces = [
        face
        for face in faces
        if min(face) >= 0 and max(face) < len(vertices)
    ]

    if not valid_faces:
        raise ModelOutlineError("OBJ 파일에서 유효한 face를 찾지 못했습니다.")

    return MeshData(
        vertices=np.asarray(vertices, dtype=np.float64),
        faces=np.asarray(valid_faces, dtype=np.int32),
        source_path=file_path,
        loader_name="OBJ fallback",
    )


def _deduplicate_triangle_vertices(
    triangles: Iterable[Tuple[Point3D, Point3D, Point3D]],
) -> Tuple[np.ndarray, np.ndarray]:
    """STL triangle vertex를 deduplicate하여 indexed mesh로 변환한다."""
    vertex_map: Dict[Tuple[float, float, float], int] = {}
    vertices: List[Point3D] = []
    faces: List[Face3] = []

    def get_index(point: Point3D) -> int:
        key = (
            round(float(point[0]), 8),
            round(float(point[1]), 8),
            round(float(point[2]), 8),
        )

        if key not in vertex_map:
            vertex_map[key] = len(vertices)
            vertices.append((float(point[0]), float(point[1]), float(point[2])))

        return vertex_map[key]

    for triangle in triangles:
        face = tuple(get_index(point) for point in triangle)

        if len(set(face)) == 3:
            faces.append((face[0], face[1], face[2]))

    if len(vertices) < 3 or not faces:
        raise ModelOutlineError("STL에서 유효한 triangle을 찾지 못했습니다.")

    return (
        np.asarray(vertices, dtype=np.float64),
        np.asarray(faces, dtype=np.int32),
    )


def _load_binary_stl(file_path: str) -> MeshData:
    """Binary STL을 읽는다."""
    triangles: List[Tuple[Point3D, Point3D, Point3D]] = []

    with open(file_path, "rb") as stream:
        header = stream.read(80)
        count_bytes = stream.read(4)

        if len(header) != 80 or len(count_bytes) != 4:
            raise ModelOutlineError("Binary STL header가 올바르지 않습니다.")

        triangle_count = struct.unpack("<I", count_bytes)[0]

        for _ in range(triangle_count):
            block = stream.read(50)

            if len(block) != 50:
                raise ModelOutlineError("Binary STL triangle data가 잘렸습니다.")

            values = struct.unpack("<12fH", block)
            triangle = (
                (values[3], values[4], values[5]),
                (values[6], values[7], values[8]),
                (values[9], values[10], values[11]),
            )
            triangles.append(triangle)

    vertices, faces = _deduplicate_triangle_vertices(triangles)

    return MeshData(
        vertices=vertices,
        faces=faces,
        source_path=file_path,
        loader_name="Binary STL fallback",
    )


def _load_ascii_stl(file_path: str) -> MeshData:
    """ASCII STL을 읽는다."""
    raw_vertices: List[Point3D] = []

    with open(file_path, "r", encoding="utf-8", errors="ignore") as stream:
        for raw_line in stream:
            line = raw_line.strip()

            if not line.lower().startswith("vertex "):
                continue

            parts = line.split()

            if len(parts) < 4:
                continue

            try:
                raw_vertices.append(
                    (float(parts[1]), float(parts[2]), float(parts[3]))
                )
            except ValueError:
                continue

    triangles = [
        (raw_vertices[index], raw_vertices[index + 1], raw_vertices[index + 2])
        for index in range(0, len(raw_vertices) - 2, 3)
    ]

    vertices, faces = _deduplicate_triangle_vertices(triangles)

    return MeshData(
        vertices=vertices,
        faces=faces,
        source_path=file_path,
        loader_name="ASCII STL fallback",
    )


def _looks_like_binary_stl(file_path: str) -> bool:
    """STL 파일 크기와 triangle count를 이용해 binary 여부를 추정한다."""
    file_size = os.path.getsize(file_path)

    if file_size < 84:
        return False

    with open(file_path, "rb") as stream:
        stream.seek(80)
        count_bytes = stream.read(4)

    if len(count_bytes) != 4:
        return False

    triangle_count = struct.unpack("<I", count_bytes)[0]
    expected_size = 84 + triangle_count * 50

    return expected_size == file_size


def _load_with_trimesh(file_path: str) -> MeshData:
    """trimesh로 다양한 mesh 형식을 읽는다."""
    if trimesh is None:
        raise ModelOutlineError("trimesh가 설치되어 있지 않습니다.")

    loaded = trimesh.load(file_path, force="scene", process=False)

    if isinstance(loaded, trimesh.Scene):
        geometries = []

        for geometry in loaded.geometry.values():
            if isinstance(geometry, trimesh.Trimesh) and len(geometry.vertices) >= 3:
                geometries.append(geometry)

        if not geometries:
            raise ModelOutlineError("3D Scene에 사용할 수 있는 mesh가 없습니다.")

        mesh = trimesh.util.concatenate(geometries)
    elif isinstance(loaded, trimesh.Trimesh):
        mesh = loaded
    else:
        raise ModelOutlineError("지원하지 않는 trimesh 결과 형식입니다.")

    vertices = np.asarray(mesh.vertices, dtype=np.float64)
    faces = np.asarray(mesh.faces, dtype=np.int32)

    if len(vertices) < 3 or len(faces) < 1:
        raise ModelOutlineError("3D 모델에 유효한 vertex/face가 없습니다.")

    return MeshData(
        vertices=vertices,
        faces=faces,
        source_path=file_path,
        loader_name="trimesh",
    )


def load_mesh(file_path: str) -> MeshData:
    """파일 확장자와 설치 환경에 따라 3D Mesh를 로드한다."""
    if not file_path:
        raise ModelOutlineError("3D 모델 파일 경로가 없습니다.")

    if not os.path.isfile(file_path):
        raise ModelOutlineError(f"3D 모델 파일을 찾을 수 없습니다: {file_path}")

    extension = Path(file_path).suffix.lower()

    # OBJ/STL은 프로젝트 기본 의존성만으로 동작하도록 fallback을 우선한다.
    if extension == ".obj":
        try:
            return _load_obj_fallback(file_path)
        except Exception:
            if trimesh is not None:
                return _load_with_trimesh(file_path)
            raise

    if extension == ".stl":
        try:
            if _looks_like_binary_stl(file_path):
                return _load_binary_stl(file_path)
            return _load_ascii_stl(file_path)
        except Exception:
            if trimesh is not None:
                return _load_with_trimesh(file_path)
            raise

    if trimesh is not None:
        return _load_with_trimesh(file_path)

    raise ModelOutlineError(
        f"{extension or 'unknown'} 형식은 trimesh 설치가 필요합니다.\n"
        "기본 상태에서는 OBJ와 STL을 사용하세요."
    )


# ======================================================================
# Mesh transform
# ======================================================================
def _rotation_matrix_xyz(
    rotation_x_deg: float,
    rotation_y_deg: float,
    rotation_z_deg: float,
) -> np.ndarray:
    """X/Y/Z Euler rotation matrix를 생성한다."""
    rx = math.radians(float(rotation_x_deg))
    ry = math.radians(float(rotation_y_deg))
    rz = math.radians(float(rotation_z_deg))

    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)

    matrix_x = np.array(
        [[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]],
        dtype=np.float64,
    )
    matrix_y = np.array(
        [[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]],
        dtype=np.float64,
    )
    matrix_z = np.array(
        [[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]],
        dtype=np.float64,
    )

    return matrix_z @ matrix_y @ matrix_x


def transform_mesh_vertices(
    vertices: np.ndarray,
    model_size_m: float,
    rotation_x_deg: float = 0.0,
    rotation_y_deg: float = 0.0,
    rotation_z_deg: float = 0.0,
    center_vertical: bool = False,
    base_altitude_m: float = 10.0,
) -> np.ndarray:
    """Mesh를 중심 정렬, 회전, meter scale로 변환한다."""
    if vertices.ndim != 2 or vertices.shape[1] < 3:
        raise ModelOutlineError("vertices 배열 형식이 올바르지 않습니다.")

    model_size_m = float(model_size_m)

    if model_size_m <= 0:
        raise ModelOutlineError("MODEL SIZE(m)는 0보다 커야 합니다.")

    result = np.asarray(vertices[:, :3], dtype=np.float64).copy()

    min_values = result.min(axis=0)
    max_values = result.max(axis=0)

    center = (min_values + max_values) / 2.0
    result -= center

    matrix = _rotation_matrix_xyz(
        rotation_x_deg,
        rotation_y_deg,
        rotation_z_deg,
    )
    result = result @ matrix.T

    transformed_min = result.min(axis=0)
    transformed_max = result.max(axis=0)
    spans = transformed_max - transformed_min
    largest_span = float(np.max(spans))

    if largest_span <= 1e-12:
        raise ModelOutlineError("3D 모델 크기가 0에 가깝습니다.")

    result *= model_size_m / largest_span

    if center_vertical:
        result[:, 2] -= (result[:, 2].min() + result[:, 2].max()) / 2.0
        result[:, 2] += float(base_altitude_m)
    else:
        result[:, 2] -= result[:, 2].min()
        result[:, 2] += float(base_altitude_m)

    return result


# ======================================================================
# Projection and contour extraction
# ======================================================================
def _plane_indices(plane: str) -> Tuple[int, int]:
    normalized = str(plane).lower().strip()

    if normalized == "xy":
        return 0, 1
    if normalized == "xz":
        return 0, 2
    if normalized == "yz":
        return 1, 2

    raise ModelOutlineError(f"지원하지 않는 projection plane입니다: {plane}")


def _project_vertices(vertices: np.ndarray, plane: str) -> np.ndarray:
    first_index, second_index = _plane_indices(plane)
    return vertices[:, [first_index, second_index]].astype(np.float64)


def _projection_bounds(projected: np.ndarray) -> Tuple[float, float, float, float]:
    minimum = projected.min(axis=0)
    maximum = projected.max(axis=0)

    min_first = float(minimum[0])
    max_first = float(maximum[0])
    min_second = float(minimum[1])
    max_second = float(maximum[1])

    if abs(max_first - min_first) <= 1e-12:
        max_first = min_first + 1.0

    if abs(max_second - min_second) <= 1e-12:
        max_second = min_second + 1.0

    return min_first, max_first, min_second, max_second


def _project_to_pixels(
    projected: np.ndarray,
    bounds: Tuple[float, float, float, float],
    resolution: int,
    margin: int,
) -> np.ndarray:
    """Logical projection coordinates를 mask pixel coordinates로 변환한다."""
    min_first, max_first, min_second, max_second = bounds

    usable = max(10, resolution - margin * 2)
    first_span = max_first - min_first
    second_span = max_second - min_second

    first_normalized = (projected[:, 0] - min_first) / first_span
    second_normalized = (projected[:, 1] - min_second) / second_span

    pixel_x = margin + first_normalized * usable
    pixel_y = resolution - margin - second_normalized * usable

    return np.column_stack((pixel_x, pixel_y)).astype(np.float64)


def _pixels_to_logical(
    pixel_points: np.ndarray,
    bounds: Tuple[float, float, float, float],
    resolution: int,
    margin: int,
) -> List[Point2D]:
    """Contour mask pixel coordinates를 logical meter coordinates로 복원한다."""
    min_first, max_first, min_second, max_second = bounds
    usable = max(10, resolution - margin * 2)

    result: List[Point2D] = []

    for pixel_x, pixel_y in pixel_points:
        first_ratio = (float(pixel_x) - margin) / usable
        second_ratio = (resolution - margin - float(pixel_y)) / usable

        first = min_first + first_ratio * (max_first - min_first)
        second = min_second + second_ratio * (max_second - min_second)

        result.append((float(first), float(second)))

    return result


def _rasterize_projected_mesh(
    projected_pixels: np.ndarray,
    faces: np.ndarray,
    resolution: int,
) -> np.ndarray:
    """Projection triangle들을 binary silhouette mask로 rasterize한다."""
    mask = np.zeros((resolution, resolution), dtype=np.uint8)

    for face in faces:
        try:
            polygon = np.rint(projected_pixels[face]).astype(np.int32)
        except Exception:
            continue

        if polygon.shape != (3, 2):
            continue

        cv2.fillConvexPoly(mask, polygon, 255, lineType=cv2.LINE_AA)

    # 작은 raster gap을 줄인다.
    kernel = np.ones((3, 3), dtype=np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)

    return mask


def _resample_closed_path(points: List[Point2D], target_count: int) -> List[Point2D]:
    """폐쇄 외곽선을 target_count 이하로 길이 기반 재샘플링한다."""
    target_count = max(4, int(target_count))

    if len(points) <= target_count:
        return list(points)

    if resample_path is not None:
        try:
            return list(
                resample_path(
                    points,
                    target_count=target_count,
                    closed=True,
                    include_closure=False,
                )
            )
        except Exception:
            pass

    step = len(points) / float(target_count)
    return [points[int(index * step) % len(points)] for index in range(target_count)]


def _ensure_consistent_path_direction(points: List[Point2D]) -> List[Point2D]:
    """Contour 방향을 counter-clockwise로 통일한다."""
    if len(points) < 3:
        return points

    signed_area = 0.0

    for index in range(len(points)):
        current = points[index]
        following = points[(index + 1) % len(points)]
        signed_area += current[0] * following[1] - following[0] * current[1]

    if signed_area < 0:
        return list(reversed(points))

    return points


def _rotate_path_start_to_anchor(points: List[Point2D]) -> List[Point2D]:
    """세 투영에서 시작점이 안정적이도록 좌측 하단에 가까운 점을 시작점으로 한다."""
    if not points:
        return []

    start_index = min(
        range(len(points)),
        key=lambda index: (points[index][0], points[index][1]),
    )

    return points[start_index:] + points[:start_index]


def extract_projection_outline(
    vertices: np.ndarray,
    faces: np.ndarray,
    plane: str,
    target_points: int = 50,
    simplify_percent: float = 0.6,
    resolution: int = 700,
    margin: int = 28,
) -> ProjectionResult:
    """한 방향의 Mesh 실루엣 외곽선을 추출한다."""
    resolution = max(256, min(1600, int(resolution)))
    target_points = max(4, min(300, int(target_points)))
    simplify_percent = max(0.0, min(10.0, float(simplify_percent)))

    projected = _project_vertices(vertices, plane)
    bounds = _projection_bounds(projected)
    projected_pixels = _project_to_pixels(projected, bounds, resolution, margin)

    mask = _rasterize_projected_mesh(projected_pixels, faces, resolution)

    contours, _ = cv2.findContours(
        mask,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE,
    )

    if not contours:
        raise ModelOutlineError(f"{plane.upper()} 투영에서 외곽선을 찾지 못했습니다.")

    largest_contour = max(contours, key=cv2.contourArea)
    raw_point_count = int(len(largest_contour))

    perimeter = cv2.arcLength(largest_contour, True)
    epsilon = perimeter * (simplify_percent / 100.0)

    if epsilon > 0:
        simplified = cv2.approxPolyDP(largest_contour, epsilon, True)
    else:
        simplified = largest_contour

    contour_pixels = simplified.reshape(-1, 2).astype(np.float64)

    logical_points = _pixels_to_logical(
        contour_pixels,
        bounds,
        resolution,
        margin,
    )

    logical_points = _ensure_consistent_path_direction(logical_points)
    logical_points = _rotate_path_start_to_anchor(logical_points)
    logical_points = _resample_closed_path(logical_points, target_points)

    preview = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
    preview[:] = np.where(mask[:, :, None] > 0, (22, 60, 42), (3, 5, 4))

    cv2.drawContours(
        preview,
        [largest_contour],
        -1,
        (0, 255, 153),
        2,
        lineType=cv2.LINE_AA,
    )

    for index, point in enumerate(contour_pixels):
        if index % max(1, len(contour_pixels) // 20) == 0:
            cv2.circle(
                preview,
                (int(point[0]), int(point[1])),
                3,
                (0, 220, 255),
                -1,
                lineType=cv2.LINE_AA,
            )

    return ProjectionResult(
        plane=str(plane).lower(),
        path_points=logical_points,
        raw_contour_count=len(contours),
        raw_point_count=raw_point_count,
        mask=mask,
        preview_bgr=preview,
        bounds=bounds,
    )


# ======================================================================
# UI preview widgets
# ======================================================================
class ImagePreviewPanel(tk.Frame):
    """OpenCV/PIL 이미지를 표시하는 Cockpit preview panel."""

    def __init__(self, parent, title: str):
        super().__init__(
            parent,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )

        self.title_text = title
        self.image_bgr: Optional[np.ndarray] = None
        self.photo: Optional[ImageTk.PhotoImage] = None

        header = tk.Frame(self, bg=theme.BG_DARK, height=34)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text=title,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
        ).pack(side="left", padx=9)

        self.info_var = tk.StringVar(value="-")
        tk.Label(
            header,
            textvariable=self.info_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8),
        ).pack(side="right", padx=9)

        self.canvas = tk.Canvas(
            self,
            bg=theme.BG_DARK,
            bd=0,
            highlightthickness=0,
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _event: self.redraw())

    def clear(self) -> None:
        self.image_bgr = None
        self.photo = None
        self.info_var.set("-")
        self.redraw()

    def set_image(self, image_bgr: np.ndarray, info: str = "") -> None:
        self.image_bgr = np.asarray(image_bgr, dtype=np.uint8).copy()
        self.info_var.set(info or "-")
        self.redraw()

    def redraw(self) -> None:
        self.canvas.delete("all")

        width = max(100, self.canvas.winfo_width())
        height = max(100, self.canvas.winfo_height())

        if self.image_bgr is None:
            self.canvas.create_text(
                width / 2,
                height / 2,
                text="NO DATA",
                fill=theme.TEXT_DIM,
                font=("Consolas", 13, "bold"),
            )
            return

        rgb = cv2.cvtColor(self.image_bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        image.thumbnail((max(1, width - 16), max(1, height - 16)), Image.Resampling.LANCZOS)

        self.photo = ImageTk.PhotoImage(image)
        self.canvas.create_image(width / 2, height / 2, image=self.photo, anchor="center")


class MeshWireframeCanvas(tk.Frame):
    """간단한 isometric 3D wireframe preview."""

    def __init__(self, parent):
        super().__init__(
            parent,
            bg=theme.BG_PANEL,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )

        self.vertices: Optional[np.ndarray] = None
        self.faces: Optional[np.ndarray] = None
        self.angle_x = -20.0
        self.angle_z = 35.0
        self._drag_anchor: Optional[Tuple[int, int]] = None

        header = tk.Frame(self, bg=theme.BG_DARK, height=34)
        header.pack(fill="x")
        header.pack_propagate(False)

        tk.Label(
            header,
            text="3D MODEL PREVIEW",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
        ).pack(side="left", padx=9)

        tk.Label(
            header,
            text="L-DRAG: ROTATE",
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8),
        ).pack(side="right", padx=9)

        self.canvas = tk.Canvas(
            self,
            bg=theme.BG_DARK,
            bd=0,
            highlightthickness=0,
            cursor="fleur",
        )
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<Configure>", lambda _event: self.redraw())
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    def set_mesh(self, vertices: np.ndarray, faces: np.ndarray) -> None:
        self.vertices = np.asarray(vertices, dtype=np.float64).copy()
        self.faces = np.asarray(faces, dtype=np.int32).copy()
        self.redraw()

    def clear(self) -> None:
        self.vertices = None
        self.faces = None
        self.redraw()

    def _on_press(self, event) -> None:
        self._drag_anchor = (event.x, event.y)

    def _on_drag(self, event) -> None:
        if self._drag_anchor is None:
            return

        delta_x = event.x - self._drag_anchor[0]
        delta_y = event.y - self._drag_anchor[1]
        self.angle_z += delta_x * 0.5
        self.angle_x += delta_y * 0.5
        self._drag_anchor = (event.x, event.y)
        self.redraw()

    def _on_release(self, _event) -> None:
        self._drag_anchor = None

    def redraw(self) -> None:
        self.canvas.delete("all")

        width = max(160, self.canvas.winfo_width())
        height = max(160, self.canvas.winfo_height())

        self.canvas.create_line(20, height - 22, width - 20, height - 22, fill=theme.BORDER_DIM)
        self.canvas.create_text(
            26,
            20,
            text="ISOMETRIC WIREFRAME",
            fill=theme.TEXT_DIM,
            font=("Consolas", 8),
            anchor="w",
        )

        if self.vertices is None or self.faces is None or len(self.vertices) < 3:
            self.canvas.create_text(
                width / 2,
                height / 2,
                text="SELECT 3D MODEL",
                fill=theme.TEXT_DIM,
                font=("Consolas", 13, "bold"),
            )
            return

        matrix = _rotation_matrix_xyz(self.angle_x, 0.0, self.angle_z)
        rotated = self.vertices @ matrix.T

        projected = np.column_stack(
            (
                rotated[:, 0] - rotated[:, 1] * 0.2,
                rotated[:, 2] + rotated[:, 1] * 0.2,
            )
        )

        minimum = projected.min(axis=0)
        maximum = projected.max(axis=0)
        span = np.maximum(maximum - minimum, 1e-9)

        scale = min((width - 50) / span[0], (height - 60) / span[1])
        center = (minimum + maximum) / 2.0

        screen = np.empty_like(projected)
        screen[:, 0] = (projected[:, 0] - center[0]) * scale + width / 2
        screen[:, 1] = height / 2 - (projected[:, 1] - center[1]) * scale

        # 너무 큰 mesh는 일부 face만 그려 UI 속도를 유지한다.
        face_step = max(1, len(self.faces) // 1800)

        for face in self.faces[::face_step]:
            if min(face) < 0 or max(face) >= len(screen):
                continue

            points = [
                (float(screen[index][0]), float(screen[index][1]))
                for index in face
            ]
            points.append(points[0])

            flattened = [coordinate for point in points for coordinate in point]
            self.canvas.create_line(
                *flattened,
                fill=theme.ACCENT_DIM,
                width=1,
            )


# ======================================================================
# Main Window
# ======================================================================
class Model3DOutlineWindow(tk.Toplevel):
    """3D 모델의 3축 실루엣 외곽선 추출 창."""

    def __init__(self, parent):
        super().__init__(parent)

        self.parent = parent

        self.title("3D Model Outline Extractor")
        self.geometry("1480x900")
        self.minsize(1180, 760)
        self.configure(bg=theme.BG_MAIN)
        self.protocol("WM_DELETE_WINDOW", self.hide)

        self.file_path: Optional[str] = None
        self.mesh_data: Optional[MeshData] = None
        self.transformed_vertices: Optional[np.ndarray] = None
        self.projection_results: Dict[str, ProjectionResult] = {}
        self.projection_paths: Dict[str, List[Point2D]] = {}

        self.model_size_var = tk.StringVar(value="40")
        self.base_altitude_var = tk.StringVar(value="10")
        self.target_points_var = tk.StringVar(value="40")
        self.simplify_percent_var = tk.StringVar(value="0.6")
        self.resolution_var = tk.StringVar(value="700")
        self.rotation_x_var = tk.StringVar(value="0")
        self.rotation_y_var = tk.StringVar(value="0")
        self.rotation_z_var = tk.StringVar(value="0")
        self.center_vertical_var = tk.BooleanVar(value=False)

        self.header_badge_var = tk.StringVar(value="MODEL: NONE")
        self.status_var = tk.StringVar(value="STATUS: 3D 모델 선택 대기")
        self.file_var = tk.StringVar(value="FILE     : -")
        self.loader_var = tk.StringVar(value="LOADER   : -")
        self.vertex_var = tk.StringVar(value="VERTICES : -")
        self.face_var = tk.StringVar(value="FACES    : -")
        self.bounds_var = tk.StringVar(value="BOUNDS   : -")
        self.output_var = tk.StringVar(value="OUTLINES : -")

        self._build_ui()
        self.withdraw()

    # ============================================================
    # Window control
    # ============================================================
    def show(self) -> None:
        self.deiconify()
        self.lift()
        self.after(80, self._redraw_all)

    def hide(self) -> None:
        self.withdraw()

    def toggle(self) -> None:
        if self.winfo_viewable():
            self.hide()
        else:
            self.show()

    # ============================================================
    # UI build
    # ============================================================
    def _build_ui(self) -> None:
        self._build_header()
        self._build_body()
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
            text="3D MODEL OUTLINE EXTRACTOR",
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 20, "bold"),
            anchor="w",
        ).pack(anchor="w", pady=(8, 0))

        tk.Label(
            title_box,
            text="OBJ / STL → Orthographic Silhouette → XY / XZ / YZ Path",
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

    def _build_body(self) -> None:
        body = tk.Frame(self, bg=theme.BG_MAIN)
        body.pack(fill="both", expand=True, padx=10, pady=10)

        left = tk.Frame(
            body,
            bg=theme.BG_PANEL,
            width=310,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        left.pack(side="left", fill="y", padx=(0, 8))
        left.pack_propagate(False)

        right = tk.Frame(body, bg=theme.BG_MAIN)
        right.pack(side="left", fill="both", expand=True)

        self._build_control_panel(left)
        self._build_preview_area(right)

    def _build_control_panel(self, parent) -> None:
        self._section_title(parent, "MODEL INPUT")

        self._button(
            parent,
            "SELECT 3D MODEL",
            self.select_model,
            bg=theme.ACCENT_DIM,
            fg=theme.TEXT_MAIN,
        ).pack(fill="x", padx=10, pady=5)

        self._button(
            parent,
            "RELOAD MODEL",
            self.reload_model,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(fill="x", padx=10, pady=5)

        self._section_title(parent, "TRANSFORM")
        self._entry_row(parent, "MODEL SIZE(m)", self.model_size_var)
        self._entry_row(parent, "BASE ALT(m)", self.base_altitude_var)
        self._entry_row(parent, "ROTATE X(°)", self.rotation_x_var)
        self._entry_row(parent, "ROTATE Y(°)", self.rotation_y_var)
        self._entry_row(parent, "ROTATE Z(°)", self.rotation_z_var)

        tk.Checkbutton(
            parent,
            text="CENTER MODEL ON ALTITUDE",
            variable=self.center_vertical_var,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MAIN,
            selectcolor=theme.BG_DARK,
            activebackground=theme.BG_PANEL,
            activeforeground=theme.ACCENT,
            font=theme.FONT_SMALL,
        ).pack(anchor="w", padx=12, pady=5)

        self._section_title(parent, "OUTLINE SETTINGS")
        self._entry_row(parent, "TARGET POINTS", self.target_points_var)
        self._entry_row(parent, "SIMPLIFY(%)", self.simplify_percent_var)
        self._entry_row(parent, "RASTER SIZE", self.resolution_var)

        self._button(
            parent,
            "EXTRACT 3-AXIS OUTLINES",
            self.extract_outlines,
            bg=theme.WARNING,
            fg=theme.BG_MAIN,
        ).pack(fill="x", padx=10, pady=(9, 5))

        self._button(
            parent,
            "RESET ROTATION",
            self.reset_rotation,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(fill="x", padx=10, pady=5)

        self._section_title(parent, "MODEL INFO")

        for variable in (
            self.file_var,
            self.loader_var,
            self.vertex_var,
            self.face_var,
            self.bounds_var,
            self.output_var,
        ):
            tk.Label(
                parent,
                textvariable=variable,
                bg=theme.BG_PANEL,
                fg=theme.TEXT_MUTED,
                font=("Consolas", 8),
                anchor="w",
                justify="left",
                wraplength=280,
            ).pack(fill="x", padx=10, pady=2)

        self._section_title(parent, "FORMAT NOTE")
        format_text = (
            "OBJ / STL: built-in loader\n"
            "GLB / GLTF / PLY: trimesh optional\n\n"
            "pip install trimesh"
        )
        tk.Label(
            parent,
            text=format_text,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_DIM,
            font=("Consolas", 8),
            justify="left",
            anchor="w",
        ).pack(fill="x", padx=10, pady=3)

    def _build_preview_area(self, parent) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_columnconfigure(1, weight=1)
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        self.mesh_preview = MeshWireframeCanvas(parent)
        self.mesh_preview.grid(row=0, column=0, sticky="nsew", padx=(0, 4), pady=(0, 4))

        self.xy_preview = ImagePreviewPanel(parent, "TOP VIEW · XY OUTLINE")
        self.xy_preview.grid(row=0, column=1, sticky="nsew", padx=(4, 0), pady=(0, 4))

        self.xz_preview = ImagePreviewPanel(parent, "FRONT VIEW · XZ OUTLINE")
        self.xz_preview.grid(row=1, column=0, sticky="nsew", padx=(0, 4), pady=(4, 0))

        self.yz_preview = ImagePreviewPanel(parent, "SIDE VIEW · YZ OUTLINE")
        self.yz_preview.grid(row=1, column=1, sticky="nsew", padx=(4, 0), pady=(4, 0))

    def _build_bottom_bar(self) -> None:
        bottom = tk.Frame(
            self,
            bg=theme.BG_DARK,
            height=88,
            highlightbackground=theme.BORDER_NEON,
            highlightthickness=1,
        )
        bottom.pack(side="bottom", fill="x")
        bottom.pack_propagate(False)

        button_row = tk.Frame(bottom, bg=theme.BG_DARK)
        button_row.pack(fill="x", padx=10, pady=(7, 3))

        self._action_button(
            button_row,
            "SEND AS REFERENCE",
            lambda: self.send_to_three_axis(use_as_path=False),
            bg=theme.INFO,
            fg="white",
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "SEND & USE AS PATH",
            lambda: self.send_to_three_axis(use_as_path=True),
            bg=theme.SUCCESS,
            fg="white",
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "OPEN 3D PATH DESIGNER",
            self.open_three_axis_designer,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "CLEAR",
            self.clear_all,
            bg=theme.ERROR,
            fg="white",
        ).pack(side="left", padx=4)

        self._action_button(
            button_row,
            "CLOSE",
            self.hide,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
        ).pack(side="right", padx=4)

        tk.Label(
            bottom,
            textvariable=self.status_var,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 9),
            anchor="w",
        ).pack(side="bottom", fill="x", padx=13, pady=(0, 7))

    # ============================================================
    # UI helpers
    # ============================================================
    def _section_title(self, parent, text: str) -> None:
        frame = tk.Frame(parent, bg=theme.BG_DARK, height=30)
        frame.pack(fill="x", padx=8, pady=(10, 4))
        frame.pack_propagate(False)

        tk.Label(
            frame,
            text=text,
            bg=theme.BG_DARK,
            fg=theme.ACCENT,
            font=("Consolas", 10, "bold"),
        ).pack(side="left", padx=8)

    def _entry_row(self, parent, label: str, variable: tk.StringVar) -> None:
        row = tk.Frame(parent, bg=theme.BG_PANEL)
        row.pack(fill="x", padx=10, pady=3)

        tk.Label(
            row,
            text=label,
            bg=theme.BG_PANEL,
            fg=theme.TEXT_MUTED,
            font=("Consolas", 8, "bold"),
            width=15,
            anchor="w",
        ).pack(side="left")

        tk.Entry(
            row,
            textvariable=variable,
            bg=theme.BG_DARK,
            fg=theme.TEXT_MAIN,
            insertbackground=theme.ACCENT,
            font=("Consolas", 9),
            relief="solid",
            bd=1,
            highlightbackground=theme.BORDER_DIM,
            highlightthickness=1,
        ).pack(side="right", fill="x", expand=True)

    def _button(self, parent, text: str, command, bg: str, fg: str) -> tk.Button:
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
            padx=6,
            pady=5,
        )

    def _action_button(self, parent, text: str, command, bg: str, fg: str) -> tk.Button:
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
            padx=10,
            pady=4,
        )

    # ============================================================
    # Settings
    # ============================================================
    def _read_settings(self) -> Dict[str, Any]:
        try:
            model_size_m = float(self.model_size_var.get())
            base_altitude_m = float(self.base_altitude_var.get())
            target_points = int(self.target_points_var.get())
            simplify_percent = float(self.simplify_percent_var.get())
            resolution = int(self.resolution_var.get())
            rotation_x = float(self.rotation_x_var.get())
            rotation_y = float(self.rotation_y_var.get())
            rotation_z = float(self.rotation_z_var.get())
        except ValueError as exc:
            raise ModelOutlineError("설정값은 올바른 숫자로 입력해야 합니다.") from exc

        if model_size_m <= 0:
            raise ModelOutlineError("MODEL SIZE는 0보다 커야 합니다.")

        if base_altitude_m <= 0:
            raise ModelOutlineError("BASE ALT는 0보다 커야 합니다.")

        if target_points < 4 or target_points > 200:
            raise ModelOutlineError("TARGET POINTS는 4~200 범위여야 합니다.")

        if simplify_percent < 0 or simplify_percent > 10:
            raise ModelOutlineError("SIMPLIFY는 0~10% 범위여야 합니다.")

        if resolution < 256 or resolution > 1600:
            raise ModelOutlineError("RASTER SIZE는 256~1600 범위여야 합니다.")

        return {
            "model_size_m": model_size_m,
            "base_altitude_m": base_altitude_m,
            "target_points": target_points,
            "simplify_percent": simplify_percent,
            "resolution": resolution,
            "rotation_x": rotation_x,
            "rotation_y": rotation_y,
            "rotation_z": rotation_z,
            "center_vertical": bool(self.center_vertical_var.get()),
        }

    # ============================================================
    # Model actions
    # ============================================================
    def select_model(self) -> None:
        file_path = filedialog.askopenfilename(
            parent=self,
            title="Select 3D Model",
            filetypes=[
                ("3D Mesh", "*.obj *.stl *.ply *.glb *.gltf"),
                ("OBJ", "*.obj"),
                ("STL", "*.stl"),
                ("All Files", "*.*"),
            ],
        )

        if not file_path:
            return

        self.file_path = file_path
        self._load_selected_model()

    def reload_model(self) -> None:
        if not self.file_path:
            messagebox.showinfo("Reload Model", "먼저 3D 모델 파일을 선택하세요.")
            return

        self._load_selected_model()

    def _load_selected_model(self) -> None:
        try:
            self.status_var.set("STATUS: 3D 모델 로딩 중...")
            self.update_idletasks()

            self.mesh_data = load_mesh(str(self.file_path))
            self._apply_transform_only()

            file_name = os.path.basename(self.mesh_data.source_path)
            self.header_badge_var.set("MODEL: LOADED")
            self.file_var.set(f"FILE     : {file_name}")
            self.loader_var.set(f"LOADER   : {self.mesh_data.loader_name}")
            self.vertex_var.set(f"VERTICES : {self.mesh_data.vertex_count}")
            self.face_var.set(f"FACES    : {self.mesh_data.face_count}")

            self.projection_results.clear()
            self.projection_paths.clear()
            self.xy_preview.clear()
            self.xz_preview.clear()
            self.yz_preview.clear()
            self.output_var.set("OUTLINES : -")

            self.status_var.set("STATUS: 모델 로드 완료 — EXTRACT 3-AXIS OUTLINES를 실행하세요.")

        except Exception as exc:
            self.mesh_data = None
            self.transformed_vertices = None
            self.mesh_preview.clear()
            self.header_badge_var.set("MODEL: ERROR")
            self.status_var.set("STATUS: 3D 모델 로드 실패")
            messagebox.showerror("3D Model Load Error", str(exc))

    def _apply_transform_only(self) -> None:
        if self.mesh_data is None:
            raise ModelOutlineError("로드된 3D 모델이 없습니다.")

        settings = self._read_settings()

        self.transformed_vertices = transform_mesh_vertices(
            vertices=self.mesh_data.vertices,
            model_size_m=settings["model_size_m"],
            rotation_x_deg=settings["rotation_x"],
            rotation_y_deg=settings["rotation_y"],
            rotation_z_deg=settings["rotation_z"],
            center_vertical=settings["center_vertical"],
            base_altitude_m=settings["base_altitude_m"],
        )

        minimum = self.transformed_vertices.min(axis=0)
        maximum = self.transformed_vertices.max(axis=0)
        size = maximum - minimum

        self.bounds_var.set(
            "BOUNDS   : "
            f"X {size[0]:.1f}m / Y {size[1]:.1f}m / Z {size[2]:.1f}m"
        )

        self.mesh_preview.set_mesh(
            self.transformed_vertices,
            self.mesh_data.faces,
        )

    def reset_rotation(self) -> None:
        self.rotation_x_var.set("0")
        self.rotation_y_var.set("0")
        self.rotation_z_var.set("0")

        if self.mesh_data is not None:
            try:
                self._apply_transform_only()
                self.status_var.set("STATUS: 모델 회전값을 초기화했습니다.")
            except Exception as exc:
                messagebox.showerror("Transform Error", str(exc))

    # ============================================================
    # Outline extraction
    # ============================================================
    def extract_outlines(self) -> Optional[Dict[str, List[Point2D]]]:
        if self.mesh_data is None:
            messagebox.showinfo("3D Outline", "먼저 3D 모델을 선택하세요.")
            return None

        try:
            settings = self._read_settings()
            self.status_var.set("STATUS: 3축 투영 및 외곽선 추출 중...")
            self.update_idletasks()

            self._apply_transform_only()

            if self.transformed_vertices is None:
                raise ModelOutlineError("변환된 vertex 데이터가 없습니다.")

            results: Dict[str, ProjectionResult] = {}

            for plane in ("xy", "xz", "yz"):
                results[plane] = extract_projection_outline(
                    vertices=self.transformed_vertices,
                    faces=self.mesh_data.faces,
                    plane=plane,
                    target_points=settings["target_points"],
                    simplify_percent=settings["simplify_percent"],
                    resolution=settings["resolution"],
                )

            self.projection_results = results
            self.projection_paths = {
                plane: list(result.path_points)
                for plane, result in results.items()
            }

            self.xy_preview.set_image(
                results["xy"].preview_bgr,
                f"WP {len(results['xy'].path_points)} / RAW {results['xy'].raw_point_count}",
            )
            self.xz_preview.set_image(
                results["xz"].preview_bgr,
                f"WP {len(results['xz'].path_points)} / RAW {results['xz'].raw_point_count}",
            )
            self.yz_preview.set_image(
                results["yz"].preview_bgr,
                f"WP {len(results['yz'].path_points)} / RAW {results['yz'].raw_point_count}",
            )

            self.output_var.set(
                "OUTLINES : "
                f"XY {len(self.projection_paths['xy'])} / "
                f"XZ {len(self.projection_paths['xz'])} / "
                f"YZ {len(self.projection_paths['yz'])}"
            )
            self.header_badge_var.set("OUTLINE: READY")
            self.status_var.set(
                "STATUS: 3축 외곽선 추출 완료 — 3D Path Designer로 전달할 수 있습니다."
            )

            return self.projection_paths

        except Exception as exc:
            self.header_badge_var.set("OUTLINE: ERROR")
            self.status_var.set("STATUS: 외곽선 추출 실패")
            messagebox.showerror("3D Outline Extraction Error", str(exc))
            return None

    # ============================================================
    # Three-axis integration
    # ============================================================
    def _get_or_create_three_axis_window(self):
        window = getattr(self.parent, "three_axis_path_window", None)

        if window is not None:
            try:
                if window.winfo_exists():
                    return window
            except Exception:
                pass

        open_method = getattr(self.parent, "open_three_axis_path_window", None)

        if callable(open_method):
            open_method()
            window = getattr(self.parent, "three_axis_path_window", None)

            if window is not None:
                return window

        from ui.three_axis_path_window import ThreeAxisPathWindow

        window = ThreeAxisPathWindow(self.parent)
        setattr(self.parent, "three_axis_path_window", window)
        return window

    def open_three_axis_designer(self) -> None:
        try:
            window = self._get_or_create_three_axis_window()
            window.show()
        except Exception as exc:
            messagebox.showerror("3D Path Designer Error", str(exc))

    def send_to_three_axis(self, use_as_path: bool = False) -> None:
        if not self.projection_paths:
            if self.extract_outlines() is None:
                return

        try:
            window = self._get_or_create_three_axis_window()

            settings = self._read_settings()
            projection_data = {
                "projection_paths": {
                    "xy": list(self.projection_paths.get("xy", [])),
                    "xz": list(self.projection_paths.get("xz", [])),
                    "yz": list(self.projection_paths.get("yz", [])),
                },
                "model_file": self.file_path,
                "meta": {
                    "loader": self.mesh_data.loader_name if self.mesh_data else "-",
                    "vertex_count": self.mesh_data.vertex_count if self.mesh_data else 0,
                    "face_count": self.mesh_data.face_count if self.mesh_data else 0,
                    "model_size_m": settings["model_size_m"],
                    "base_altitude_m": settings["base_altitude_m"],
                    "rotation_x": settings["rotation_x"],
                    "rotation_y": settings["rotation_y"],
                    "rotation_z": settings["rotation_z"],
                    "target_points": settings["target_points"],
                },
            }

            window.load_projection_data(
                projection_data,
                use_as_path=bool(use_as_path),
            )
            window.show()

            action_text = "편집 경로" if use_as_path else "참조선"
            self.status_var.set(
                f"STATUS: 3축 외곽선을 3D Path Designer의 {action_text}으로 전달했습니다."
            )

        except Exception as exc:
            messagebox.showerror("Send Projection Error", str(exc))

    # ============================================================
    # Clear / redraw
    # ============================================================
    def clear_all(self) -> None:
        self.file_path = None
        self.mesh_data = None
        self.transformed_vertices = None
        self.projection_results.clear()
        self.projection_paths.clear()

        self.mesh_preview.clear()
        self.xy_preview.clear()
        self.xz_preview.clear()
        self.yz_preview.clear()

        self.header_badge_var.set("MODEL: NONE")
        self.status_var.set("STATUS: 3D 모델 선택 대기")
        self.file_var.set("FILE     : -")
        self.loader_var.set("LOADER   : -")
        self.vertex_var.set("VERTICES : -")
        self.face_var.set("FACES    : -")
        self.bounds_var.set("BOUNDS   : -")
        self.output_var.set("OUTLINES : -")

    def _redraw_all(self) -> None:
        self.mesh_preview.redraw()
        self.xy_preview.redraw()
        self.xz_preview.redraw()
        self.yz_preview.redraw()


__all__ = [
    "Model3DOutlineWindow",
    "ModelOutlineError",
    "MeshData",
    "ProjectionResult",
    "load_mesh",
    "transform_mesh_vertices",
    "extract_projection_outline",
]
