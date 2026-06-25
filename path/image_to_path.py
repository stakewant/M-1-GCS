"""Image-to-Path 변환 모듈.

이미지를 흑백화하고 외곽선을 추출하여 경로 점 목록으로 변환한다.

지원 모드:
- FULL: 전체 이미지에서 대표 외곽선 추출
- FACE: 사람 얼굴을 먼저 탐지한 뒤 얼굴 주변 영역 중심으로 외곽선 추출
"""

from dataclasses import dataclass
from typing import List, Tuple, Optional

import cv2
import numpy as np


Point = Tuple[int, int]


@dataclass
class ImagePathResult:
    """이미지 외곽선 추출 결과."""

    original_size: Tuple[int, int]
    raw_points: List[Point]
    simplified_points: List[Point]
    contour_count: int
    preview_image: np.ndarray
    edge_image: np.ndarray
    process_mode: str
    roi_box: Optional[Tuple[int, int, int, int]] = None


def load_image_bgr(file_path: str) -> np.ndarray:
    """이미지를 BGR 형식으로 로드한다."""
    image = cv2.imdecode(
        np.fromfile(file_path, dtype=np.uint8),
        cv2.IMREAD_COLOR,
    )

    if image is None:
        raise ValueError("이미지를 불러올 수 없습니다.")

    return image


def resize_for_processing(image: np.ndarray, max_size: int = 700) -> np.ndarray:
    """너무 큰 이미지를 처리하기 좋은 크기로 축소한다."""
    h, w = image.shape[:2]
    max_side = max(w, h)

    if max_side <= max_size:
        return image

    scale = max_size / max_side
    new_w = int(w * scale)
    new_h = int(h * scale)

    return cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)


def detect_face_roi(
    image_bgr: np.ndarray,
    padding_ratio: float = 0.45,
) -> Optional[Tuple[int, int, int, int]]:
    """사람 얼굴 영역을 탐지하고 padding을 포함한 ROI 박스를 반환한다."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    face_cascade = cv2.CascadeClassifier(cascade_path)

    if face_cascade.empty():
        return None

    faces = face_cascade.detectMultiScale(
        gray,
        scaleFactor=1.08,
        minNeighbors=5,
        minSize=(40, 40),
    )

    if len(faces) == 0:
        return None

    x, y, w, h = max(faces, key=lambda box: box[2] * box[3])

    img_h, img_w = image_bgr.shape[:2]

    pad_x = int(w * padding_ratio)
    pad_y_top = int(h * padding_ratio * 0.8)
    pad_y_bottom = int(h * padding_ratio * 1.1)

    x1 = max(0, x - pad_x)
    y1 = max(0, y - pad_y_top)
    x2 = min(img_w, x + w + pad_x)
    y2 = min(img_h, y + h + pad_y_bottom)

    return x1, y1, x2 - x1, y2 - y1


def crop_roi(image_bgr: np.ndarray, roi_box: Tuple[int, int, int, int]) -> np.ndarray:
    """ROI 영역을 잘라낸다."""
    x, y, w, h = roi_box
    return image_bgr[y:y + h, x:x + w].copy()


def extract_edges(image_bgr: np.ndarray) -> np.ndarray:
    """이미지를 흑백화하고 Canny edge를 추출한다."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    gray = cv2.equalizeHist(gray)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)

    median_value = np.median(blur)
    lower = int(max(20, 0.55 * median_value))
    upper = int(min(255, 1.45 * median_value))

    edges = cv2.Canny(blur, lower, upper)

    kernel = np.ones((3, 3), np.uint8)
    edges = cv2.dilate(edges, kernel, iterations=1)
    edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=1)

    return edges


def find_best_contour(
    edges: np.ndarray,
    prefer_center: bool = False,
) -> Tuple[Optional[np.ndarray], int]:
    """대표 외곽선을 찾는다."""
    contours, _ = cv2.findContours(
        edges,
        cv2.RETR_EXTERNAL,
        cv2.CHAIN_APPROX_NONE,
    )

    if not contours:
        return None, 0

    if not prefer_center:
        largest = max(contours, key=cv2.contourArea)
        return largest, len(contours)

    h, w = edges.shape[:2]
    cx = w / 2
    cy = h / 2

    scored = []

    for contour in contours:
        area = cv2.contourArea(contour)

        if area < 30:
            continue

        m = cv2.moments(contour)

        if m["m00"] == 0:
            continue

        contour_cx = m["m10"] / m["m00"]
        contour_cy = m["m01"] / m["m00"]

        dist = ((contour_cx - cx) ** 2 + (contour_cy - cy) ** 2) ** 0.5
        max_dist = ((w / 2) ** 2 + (h / 2) ** 2) ** 0.5

        center_score = 1.0 - min(1.0, dist / max_dist)
        score = area * (0.65 + 0.35 * center_score)

        scored.append((score, contour))

    if not scored:
        largest = max(contours, key=cv2.contourArea)
        return largest, len(contours)

    best = max(scored, key=lambda item: item[0])[1]
    return best, len(contours)


def contour_to_points(
    contour: np.ndarray,
    offset_x: int = 0,
    offset_y: int = 0,
) -> List[Point]:
    """OpenCV contour를 (x, y) 점 목록으로 변환한다."""
    points = []

    for item in contour:
        x, y = item[0]
        points.append((int(x + offset_x), int(y + offset_y)))

    return points


def simplify_contour(
    contour: np.ndarray,
    epsilon_ratio: float = 0.006,
    offset_x: int = 0,
    offset_y: int = 0,
) -> List[Point]:
    """외곽선을 단순화한다."""
    arc_length = cv2.arcLength(contour, closed=True)
    epsilon = epsilon_ratio * arc_length

    approx = cv2.approxPolyDP(contour, epsilon, closed=True)

    points = []

    for item in approx:
        x, y = item[0]
        points.append((int(x + offset_x), int(y + offset_y)))

    return points


def draw_preview(
    image_bgr: np.ndarray,
    raw_points: List[Point],
    simplified_points: List[Point],
    roi_box: Optional[Tuple[int, int, int, int]] = None,
) -> np.ndarray:
    """외곽선과 단순화 경로를 이미지 위에 그린다."""
    preview = image_bgr.copy()

    if roi_box:
        x, y, w, h = roi_box
        cv2.rectangle(
            preview,
            (x, y),
            (x + w, y + h),
            (255, 80, 80),
            2,
        )

    if raw_points:
        raw_np = np.array(raw_points, dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(
            preview,
            [raw_np],
            isClosed=True,
            color=(0, 180, 255),
            thickness=2,
        )

    if simplified_points:
        sim_np = np.array(simplified_points, dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(
            preview,
            [sim_np],
            isClosed=True,
            color=(0, 255, 120),
            thickness=3,
        )

        for x, y in simplified_points:
            cv2.circle(preview, (x, y), 3, (255, 0, 0), -1)

    return preview


def make_full_size_edge_preview(
    original_shape,
    edge_roi: np.ndarray,
    roi_box: Optional[Tuple[int, int, int, int]],
) -> np.ndarray:
    """ROI 기반 edge 결과를 원본 크기 캔버스에 배치한다."""
    h, w = original_shape[:2]

    if roi_box is None:
        return edge_roi

    canvas = np.zeros((h, w), dtype=np.uint8)

    x, y, rw, rh = roi_box
    canvas[y:y + rh, x:x + rw] = edge_roi

    return canvas


def analyze_image_to_path(
    file_path: str,
    max_size: int = 700,
    epsilon_ratio: float = 0.006,
    mode: str = "FULL",
) -> ImagePathResult:
    """이미지 파일에서 외곽선을 추출하여 경로로 변환한다."""
    image = load_image_bgr(file_path)
    image = resize_for_processing(image, max_size=max_size)

    h, w = image.shape[:2]

    mode = mode.upper().strip()

    roi_box = None
    process_image = image
    offset_x = 0
    offset_y = 0
    prefer_center = False

    if mode == "FACE":
        roi_box = detect_face_roi(image)

        if roi_box is None:
            raise ValueError(
                "얼굴을 찾지 못했습니다. 정면 얼굴이 잘 보이는 이미지를 사용하거나 전체 이미지 모드를 사용하세요."
            )

        offset_x, offset_y, _, _ = roi_box
        process_image = crop_roi(image, roi_box)
        prefer_center = True

    elif mode == "FULL":
        prefer_center = False

    else:
        raise ValueError(f"지원하지 않는 Image-to-Path 모드입니다: {mode}")

    edges_roi = extract_edges(process_image)
    contour, contour_count = find_best_contour(edges_roi, prefer_center=prefer_center)

    if contour is None:
        raise ValueError("외곽선을 찾지 못했습니다. 대비가 뚜렷한 이미지를 사용하세요.")

    raw_points = contour_to_points(
        contour,
        offset_x=offset_x,
        offset_y=offset_y,
    )

    simplified_points = simplify_contour(
        contour,
        epsilon_ratio=epsilon_ratio,
        offset_x=offset_x,
        offset_y=offset_y,
    )

    if len(simplified_points) < 3:
        raise ValueError("경로로 사용할 수 있는 외곽선 점이 너무 적습니다.")

    edge_image = make_full_size_edge_preview(
        image.shape,
        edges_roi,
        roi_box,
    )

    preview = draw_preview(
        image,
        raw_points,
        simplified_points,
        roi_box=roi_box,
    )

    return ImagePathResult(
        original_size=(w, h),
        raw_points=raw_points,
        simplified_points=simplified_points,
        contour_count=contour_count,
        preview_image=preview,
        edge_image=edge_image,
        process_mode=mode,
        roi_box=roi_box,
    )