"""Drone Icon Factory.

드론 마커 아이콘을 생성하는 모듈.

지원 모드:
1. ASSET
   - 기존 assets/drone.png 사용

2. LINE
   - 코드로 직접 그린 탑뷰 드론 아이콘 사용
   - 배경 투명
   - yaw 회전 지원
   - 검은색/네온 녹색 등 색상 변경 가능

이 모듈을 쓰면 이미지 파일 없이도 cockpit 스타일 드론 아이콘을 만들 수 있다.
"""

from __future__ import annotations

from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageTk


DRONE_ICON_ASSET = "ASSET"
DRONE_ICON_LINE = "LINE"


def _hex_to_rgba(hex_color: str, alpha: int = 255):
    """#RRGGBB 색상을 RGBA 튜플로 변환."""
    hex_color = hex_color.lstrip("#")

    if len(hex_color) != 6:
        return 0, 255, 153, alpha

    r = int(hex_color[0:2], 16)
    g = int(hex_color[2:4], 16)
    b = int(hex_color[4:6], 16)

    return r, g, b, alpha


def create_line_drone_image(
    size: int = 96,
    line_color: str = "#00ff99",
    line_width: int = 4,
    glow: bool = True,
) -> Image.Image:
    """탑뷰 라인 드론 이미지를 PIL Image로 생성한다.

    좌표계:
    - 이미지 중앙을 기준으로 기체를 그림
    - 위쪽이 드론의 전방
    - 배경은 투명

    반환:
    - RGBA PIL Image
    """
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    color = _hex_to_rgba(line_color, 255)
    glow_color = _hex_to_rgba(line_color, 80)

    s = size
    cx = s / 2.0
    cy = s / 2.0

    def p(x, y):
        """0~100 기준 좌표를 실제 size 좌표로 변환."""
        return int(x / 100.0 * s), int(y / 100.0 * s)

    def line(points, width=None, fill=None):
        if width is None:
            width = line_width
        if fill is None:
            fill = color

        draw.line([p(x, y) for x, y in points], fill=fill, width=width, joint="curve")

    def polygon(points, outline=None, width=None, fill=None):
        if outline is None:
            outline = color
        if width is None:
            width = line_width
        if fill is None:
            fill = (0, 0, 0, 0)

        draw.polygon([p(x, y) for x, y in points], outline=outline, fill=fill)

        # polygon outline을 두껍게 보이게 하기 위해 line으로 외곽 재처리
        closed = points + [points[0]]
        line(closed, width=width, fill=outline)

    def rectangle(x1, y1, x2, y2, width=None, outline=None):
        if outline is None:
            outline = color
        if width is None:
            width = line_width

        draw.rectangle(
            [p(x1, y1), p(x2, y2)],
            outline=outline,
            width=width,
        )

    def ellipse(x1, y1, x2, y2, width=None, outline=None):
        if outline is None:
            outline = color
        if width is None:
            width = line_width

        draw.ellipse(
            [p(x1, y1), p(x2, y2)],
            outline=outline,
            width=width,
        )

    # ------------------------------------------------------------
    # Glow Layer
    # ------------------------------------------------------------
    if glow:
        glow_width = max(line_width + 4, 6)

        # 동체 glow
        line(
            [
                (50, 3),
                (44, 8),
                (42, 25),
                (38, 58),
                (44, 82),
                (50, 90),
                (56, 82),
                (62, 58),
                (58, 25),
                (56, 8),
                (50, 3),
            ],
            width=glow_width,
            fill=glow_color,
        )

        # 날개 glow
        line([(31, 52), (10, 52), (10, 78), (31, 78)], width=glow_width, fill=glow_color)
        line([(69, 52), (90, 52), (90, 78), (69, 78)], width=glow_width, fill=glow_color)

        # 프로펠러 glow
        line([(10, 25), (10, 88)], width=glow_width, fill=glow_color)
        line([(90, 25), (90, 88)], width=glow_width, fill=glow_color)

    # ------------------------------------------------------------
    # Main Body
    # ------------------------------------------------------------
    # 중심 동체
    body = [
        (50, 3),
        (44, 8),
        (42, 25),
        (38, 58),
        (44, 82),
        (50, 90),
        (56, 82),
        (62, 58),
        (58, 25),
        (56, 8),
    ]
    polygon(body)

    # 콕핏 / 캐노피 라인
    rectangle(45, 12, 55, 28)
    rectangle(43, 30, 57, 46)
    rectangle(45, 50, 55, 62)

    # 중앙 센서 원
    ellipse(45, 65, 55, 75)

    # ------------------------------------------------------------
    # Wings
    # ------------------------------------------------------------
    # 좌측 날개
    line([(38, 58), (31, 52), (10, 52)])
    line([(38, 66), (31, 78), (10, 78)])
    line([(31, 52), (31, 78)])
    line([(18, 52), (18, 78)])

    # 우측 날개
    line([(62, 58), (69, 52), (90, 52)])
    line([(62, 66), (69, 78), (90, 78)])
    line([(69, 52), (69, 78)])
    line([(82, 52), (82, 78)])

    # ------------------------------------------------------------
    # Motors / Propeller Supports
    # ------------------------------------------------------------
    # 좌측 엔진 박스
    rectangle(31, 50, 42, 70)
    rectangle(33, 70, 39, 88)

    # 우측 엔진 박스
    rectangle(58, 50, 69, 70)
    rectangle(61, 70, 67, 88)

    # 랜딩 기어 느낌
    polygon([(33, 88), (40, 88), (39, 96), (34, 96)])
    polygon([(60, 88), (67, 88), (66, 96), (61, 96)])

    # ------------------------------------------------------------
    # Propellers
    # ------------------------------------------------------------
    # 좌측 프로펠러 타워
    line([(10, 25), (10, 88)])
    rectangle(6, 50, 14, 56)
    rectangle(7, 56, 13, 90)

    # 우측 프로펠러 타워
    line([(90, 25), (90, 88)])
    rectangle(86, 50, 94, 56)
    rectangle(87, 56, 93, 90)

    return image


def rotate_image(
    image: Image.Image,
    yaw_deg: float,
    expand: bool = True,
) -> Image.Image:
    """드론 이미지를 yaw 기준으로 회전한다.

    tkintermapview의 지도에서는 보통 위쪽이 북쪽이므로,
    yaw가 증가할수록 시계 방향으로 돌게 보정한다.
    """
    try:
        yaw = float(yaw_deg)
    except Exception:
        yaw = 0.0

    # PIL rotate는 양수가 반시계 방향이므로 음수 사용
    rotated = image.rotate(
        -yaw,
        resample=Image.Resampling.BICUBIC,
        expand=expand,
    )

    return rotated


def create_line_drone_photoimage(
    size: int = 96,
    yaw_deg: float = 0.0,
    line_color: str = "#00ff99",
    line_width: int = 4,
    glow: bool = True,
) -> ImageTk.PhotoImage:
    """라인 드론 아이콘을 Tkinter PhotoImage로 생성."""
    image = create_line_drone_image(
        size=size,
        line_color=line_color,
        line_width=line_width,
        glow=glow,
    )

    rotated = rotate_image(image, yaw_deg=yaw_deg, expand=True)

    return ImageTk.PhotoImage(rotated)


def create_png_drone_photoimage_with_removed_white_bg(
    image_path: str,
    size: Tuple[int, int] = (80, 80),
    threshold: int = 245,
    yaw_deg: float = 0.0,
) -> ImageTk.PhotoImage:
    """흰색 배경이 있는 PNG/JPG 이미지를 투명 배경으로 변환해서 PhotoImage로 만든다.

    이 함수는 사용자가 올린 그림 같은 흰 배경 라인 이미지를 쓸 때 사용 가능하다.

    threshold:
    - 255에 가까울수록 거의 흰색만 제거
    - 230~245 사이 추천
    """
    image = Image.open(image_path).convert("RGBA")
    image = image.resize(size, Image.Resampling.LANCZOS)

    pixels = image.getdata()
    new_pixels = []

    for pixel in pixels:
        r, g, b, a = pixel

        if r >= threshold and g >= threshold and b >= threshold:
            new_pixels.append((255, 255, 255, 0))
        else:
            new_pixels.append((r, g, b, a))

    image.putdata(new_pixels)

    rotated = rotate_image(image, yaw_deg=yaw_deg, expand=True)

    return ImageTk.PhotoImage(rotated)


def create_drone_icon_photoimage(
    mode: str = DRONE_ICON_LINE,
    yaw_deg: float = 0.0,
    asset_path: Optional[str] = None,
    size: int = 96,
    line_color: str = "#00ff99",
) -> ImageTk.PhotoImage:
    """드론 아이콘 PhotoImage 생성 통합 함수.

    mode:
    - LINE: 코드로 그린 투명 배경 드론
    - ASSET: 외부 이미지 파일 사용, 흰 배경 제거 시도
    """
    mode = str(mode).upper().strip()

    if mode == DRONE_ICON_ASSET and asset_path:
        return create_png_drone_photoimage_with_removed_white_bg(
            image_path=asset_path,
            size=(size, size),
            threshold=245,
            yaw_deg=yaw_deg,
        )

    return create_line_drone_photoimage(
        size=size,
        yaw_deg=yaw_deg,
        line_color=line_color,
        line_width=max(3, size // 24),
        glow=True,
    )