"""Mission JSON 저장 / 불러오기 유틸."""

from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict


SAVE_DIR = "saved_paths"


def ensure_save_dir(save_dir: str = SAVE_DIR) -> str:
    """저장 폴더를 생성하고 경로를 반환한다."""
    os.makedirs(save_dir, exist_ok=True)
    return save_dir


def safe_filename(name: str) -> str:
    """파일명에 안전한 문자만 남긴다."""
    cleaned = "".join(
        char for char in str(name)
        if char.isalnum() or char in ("_", "-", ".")
    )

    if not cleaned:
        cleaned = f"mission_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    return cleaned


def save_path_mission(
    mission: Dict[str, Any],
    save_dir: str = SAVE_DIR,
) -> str:
    """mission dict를 JSON 파일로 저장한다."""
    ensure_save_dir(save_dir)

    name = mission.get("name") or f"mission_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    file_name = safe_filename(name) + ".json"
    file_path = os.path.join(save_dir, file_name)

    with open(file_path, "w", encoding="utf-8") as file:
        json.dump(mission, file, ensure_ascii=False, indent=2)

    return file_path


def load_path_mission(file_path: str) -> Dict[str, Any]:
    """mission JSON 파일을 불러온다."""
    with open(file_path, "r", encoding="utf-8") as file:
        mission = json.load(file)

    return mission