"""이미지 리소스 로딩 유틸리티."""
from pathlib import Path
from typing import Optional, Tuple

from PIL import Image, ImageTk

from config import ASSETS_DIR, BASE_DIR


def load_image_icon(filename: str, size: Tuple[int, int]) -> Optional[ImageTk.PhotoImage]:
    """assets 폴더 또는 프로젝트 루트에서 이미지를 찾아 PhotoImage로 반환한다.

    이미지 파일이 없거나 로딩에 실패하면 None을 반환한다. 이 경우 호출부에서
    텍스트 마커로 대체하면 된다.
    """
    candidates = [ASSETS_DIR / filename, BASE_DIR / filename]
    for path in candidates:
        if not Path(path).exists():
            continue
        try:
            raw = Image.open(path)
            resized = raw.resize(size)
            return ImageTk.PhotoImage(resized)
        except Exception as exc:
            print(f"[IMG ERROR] {filename}: {exc}")
            return None
    return None
