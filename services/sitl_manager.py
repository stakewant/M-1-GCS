"""ArduPilot SITL 프로세스 관리 모듈."""
import subprocess
import threading
import time
from pathlib import Path
from typing import Optional

from config import SITL_DIR
from services.elevation_service import get_elevation


class SITLManager:
    """ArduCopter SITL 실행/종료를 담당한다."""

    def __init__(self, sitl_dir: Path = SITL_DIR):
        self.proc: Optional[subprocess.Popen] = None
        self.sitl_dir = Path(sitl_dir)

    def read_output(self) -> None:
        """SITL 콘솔 출력을 터미널에 표시한다."""
        if self.proc and self.proc.stdout:
            for line in self.proc.stdout:
                print("[SITL]", line.strip())

    def start(self, lat: float, lon: float) -> bool:
        """지정한 홈 좌표에서 SITL을 실행한다."""
        if self.proc is not None:
            print("[WARN] SITL is already running.")
            return False

        exe_path = self.sitl_dir / "ArduCopter.exe"
        if not exe_path.exists():
            print(f"[SITL ERROR] ArduCopter.exe not found: {exe_path}")
            return False

        terrain = get_elevation(lat, lon)
        cmd = [
            str(exe_path),
            "-S",
            "-I0",
            "--model",
            "quad",
            "--home",
            f"{lat},{lon},{terrain},0",
        ]

        self.proc = subprocess.Popen(
            cmd,
            cwd=str(self.sitl_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        threading.Thread(target=self.read_output, daemon=True).start()
        return True

    def stop(self) -> None:
        """실행 중인 SITL 프로세스를 종료한다."""
        if not self.proc:
            return

        print("[SITL] STOP")
        try:
            self.proc.terminate()
            time.sleep(2)
            if self.proc.poll() is None:
                self.proc.kill()
        except Exception as exc:
            print("[SITL STOP ERROR]", exc)
        finally:
            self.proc = None
