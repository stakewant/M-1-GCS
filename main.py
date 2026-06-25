"""MAVLink GCS 실행 파일."""
from ui.main_window import GCSMap


if __name__ == "__main__":
    app = GCSMap()
    app.mainloop()
