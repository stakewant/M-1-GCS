import subprocess  # 외부 프로세스(ArduCopter.exe)를 실행하기 위한 모듈
import time        # 시간 지연 및 타임스탬프 계산을 위한 모듈
import os          # 파일 경로 및 디렉토리 조작을 위한 모듈
import threading   # GUI와 별개로 통신/실행을 처리하기 위한 멀티스레딩 모듈
import tkinter as tk         # 파이썬 기본 GUI 라이브러리
import tkinter.ttk as ttk     # Tkinter의 확장 위젯 (Progressbar 등)
import tkintermapview        # 지도 위젯을 표시하기 위한 라이브러리
from pymavlink import mavutil # 드론 통신 프로토콜(MAVLink) 처리를 위한 핵심 라이브러리
import atexit      # 프로그램 종료 시 정리 작업을 예약하기 위한 모듈
import sys         # 파이썬 인터프리터 제어 및 에러 핸들링을 위한 모듈
import traceback   # 에러 발생 시 상세한 호출 스택을 확인하기 위한 모듈
import requests    # 지형 고도 API 호출을 위한 HTTP 통신 모듈
import queue       # 스레드 간 안전한 데이터 전달을 위한 큐 객체
from PIL import Image, ImageTk # 이미지 로딩 및 크기 조절을 위한 라이브러리

# =========================================================
# 1. 지형 고도 계산 (API 활용)
# =========================================================
DEFAULT_ELEVATION = 30 # API 호출 실패 시 사용할 기본 고도 값

def get_elevation(lat, lon):
    """오픈 API를 사용하여 특정 좌표의 지형 고도(해발)를 가져오는 함수"""
    url = f"https://api.open-elevation.com/api/v1/lookup?locations={lat},{lon}"
    try:
        r = requests.get(url, timeout=15) # API 요청
        r.raise_for_status() # HTTP 에러 체크
        data = r.json() # 결과 파싱
        return data["results"][0]["elevation"] # 고도 값 반환
    except Exception as e:
        print("[ELEVATION ERROR]", e)
        return DEFAULT_ELEVATION # 실패 시 기본값 반환

# =========================================================
# 2. SITL 관리 클래스 (시뮬레이터 제어)
# =========================================================
class SITLManager:
    def __init__(self):
        self.proc = None # 실행될 프로세스 객체를 저장할 변수
        current_dir = os.path.dirname(os.path.abspath(__file__))  #현재 실행 중인 파이썬 파일의 절대 경로
        self.SITL_PATH = os.path.join(current_dir, "sitl")

    def read_output(self):
        """SITL의 콘솔 출력 내용을 파이썬 터미널에 실시간으로 표시하는 함수"""
        if self.proc and self.proc.stdout:
            for line in self.proc.stdout:
                print("[SITL]", line.strip())

    def start(self, lat, lon):
        """지정된 좌표에서 SITL 시뮬레이터를 실행하는 함수"""
        if self.proc is not None:
            print("[WARN] SITL is already running.")
            return False
        
        exe_path = os.path.join(self.SITL_PATH, "ArduCopter.exe")
        terrain = get_elevation(lat, lon) # 해당 위치의 고도 계산

        # SITL 실행 명령어 구성
        cmd = [
            exe_path,
            "-S", # 시뮬레이션 모드
            "-I0", # 인스턴스 번호 0
            "--model", "quad", # 쿼드콥터 모델
            "--home", f"{lat},{lon},{terrain},0" # 홈 위치(위도, 경도, 고도, 기수방향)
        ]

        # 백그라운드에서 SITL 실행
        self.proc = subprocess.Popen(
            cmd,
            cwd=self.SITL_PATH,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True
        )

        # SITL 출력을 읽기 위한 별도 스레드 시작
        threading.Thread(target=self.read_output, daemon=True).start()
        return True

    def stop(self):
        """실행 중인 SITL 프로세스를 안전하게 종료하는 함수"""
        if self.proc:
            print("[SITL] STOP")
            try:
                self.proc.terminate() # 종료 신호 전송
                time.sleep(2)
                if self.proc.poll() is None: # 종료되지 않으면 강제 종료
                    self.proc.kill()
            except Exception as e:
                print("[SITL STOP ERROR]", e)
            self.proc = None

# =========================================================
# 3. GUI + GCS (메인 윈도우 클래스)
# =========================================================
class GCSMap(tk.Tk):
    def __init__(self):
        super().__init__() # Tkinter 부모 클래스 초기화

        self.title("STEP 1 : SITL + MAP - 개선") # 창 제목
        self.geometry("1000x700") # 창 크기

        self.sitl = SITLManager() # SITL 관리자 객체 생성
        self.drone = None # MAVLink 연결 객체

        self.drone_marker = None # 지도 위의 드론 마커
        self.home_marker = None  # 지도 위의 홈 마커

        self.running = True # 프로그램 실행 상태 플래그
        self.mav_queue = queue.Queue() # 수신된 데이터를 저장할 큐
        self.init_msg_sent = False # 초기 메시지 표시 완료 여부 플래그

        self.gps_enable_time = None # GPS 표시가 허용되는 시점 저장
        self.after_id = None #  after ID 저장 - 추가
        
        # 하단 상태바(Status Bar) 구성
        self.status_var = tk.StringVar(value="SITL 실행 대기 중...")
        self.status_bar = tk.Label(self, textvariable=self.status_var, bd=1, relief="sunken", anchor="w", font=("맑은 고딕", 12))
        self.status_bar.pack(side="bottom", fill="x")

        # 지도 위젯 설정
        self.map_widget = tkintermapview.TkinterMapView(
            self,
            width=800,
            height=600,
            corner_radius=0,
        )
        
        self.map_widget.pack(fill="both", expand=True)
        self.map_widget.set_tile_server("https://a.tile.openstreetmap.org/{z}/{x}/{y}.png", max_zoom=19)
        
        # 지도 초기 위치 설정 함수
        def init_map():
            self.map_widget.set_position(37.565575, 126.977987)
            self.map_widget.set_zoom(18)
        self.after(100, init_map)

        # 상단 입력 패널(LAT, LON, Button) 구성
        panel = tk.Frame(self)
        panel.place(relx=0.5, y=10, anchor="n")

        tk.Label(panel, text="LAT :", font=("맑은 고딕", 12, "bold"), width=5).grid(row=0, column=0)
        self.lat_entry = tk.Entry(panel, width=15)
        self.lat_entry.insert(0, "37.565575")
        self.lat_entry.grid(row=0, column=1)

        tk.Label(panel, text="LON :", font=("맑은 고딕", 12, "bold"), width=5).grid(row=0, column=2, padx=(10, 0))
        self.lon_entry = tk.Entry(panel, width=15)
        self.lon_entry.insert(0, "126.977987")
        self.lon_entry.grid(row=0, column=3)

        # SITL 시작 버튼 (노란색 배경)
        self.start_btn = tk.Button(panel, text="Start SITL", font=("맑은 고딕", 12, "bold"), 
                                   command=self.start_sitl_thread, bg="yellow", activebackground="orange")
        self.start_btn.grid(row=0, column=4, padx=(10, 0))

        # 예외 상황 및 종료 핸들러 등록
        atexit.register(self.cleanup)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        sys.excepthook = self.handle_crash

        # MAVLink 데이터 수신 스레드 시작
        self.mav_thread = threading.Thread(target=self.mavlink_loop, daemon=True)
        self.mav_thread.start()

        # GUI 업데이트 루프 시작 (after 기반)
        self.update_drone_data()

    def start_sitl_thread(self):
        """버튼 클릭 시 별도 스레드에서 SITL 시작 로직 실행"""
        threading.Thread(target=self.start_sitl, daemon=True).start()

    def start_sitl(self):
        """SITL 프로세스 실행 및 MAVLink 연결 과정 (Worker Thread)"""
        if self.sitl.proc: return 
        self.config(cursor="watch") # 마우스 커서를 대기 상태로 변경
        self.start_btn.config(state="disabled") # 버튼 비활성화
        
        self.after(0, lambda: self.status_var.set("SITL 프로세스 시작 중..."))
        
        if self.home_marker: self.home_marker.delete() # 기존 홈 마커 삭제
        
        lat = float(self.lat_entry.get())
        lon = float(self.lon_entry.get())
        
        if not self.sitl.start(lat, lon): return # SITL 실행

        self.after(0, lambda: self.status_var.set("SITL 부팅 중... (약 20초)"))
        time.sleep(10) # 1차 대기
        print("[INFO] Waiting SITL boot...")
        time.sleep(10) # 2차 대기

        self.after(0, lambda: self.status_var.set("MAVLink 연결 및 하트비트 대기 중..."))
        try:
            # SITL 내부 통신 포트(TCP 5760)로 연결
            self.drone = mavutil.mavlink_connection('tcp:127.0.0.1:5760')
            self.drone.wait_heartbeat(timeout=30) # 하트비트 수신 대기
            self.after(1000, lambda: self.status_var.set("드론 연결 성공! 홈 설정 중..."))
            print("[MAVLink] Connected")
        except Exception as e:
            self.after(0, lambda: self.status_var.set(f"연결 실패: {e}"))
            self.config(cursor="")
            self.start_btn.config(state="normal")
            return
        
        self.config(cursor="") # 커서 복구
        time.sleep(2)

        # 지도 위치 이동 및 홈 마커 생성
        self.after(10, lambda: self.status_var.set("지도 위치 이동 및 마커 생성 중..."))
        self.map_widget.set_position(lat, lon)
        
        try:
            home_raw = Image.open("home.png")
            home_res = home_raw.resize((60, 60)) 
            self.home_icon = ImageTk.PhotoImage(home_res) 
            self.home_marker = self.map_widget.set_marker(lat, lon, text="HOME", icon=self.home_icon)
        except Exception as e:
            print("[IMG ERROR]", e)
            self.home_marker = self.map_widget.set_marker(lat, lon, text="HOME")

        # 드론에게 텔레메트리 데이터 스트림 요청
        self.drone.mav.request_data_stream_send(
            self.drone.target_system, self.drone.target_component,
            mavutil.mavlink.MAV_DATA_STREAM_ALL, 10, 1
        )
        
        self.after(0, lambda: self.status_var.set("모든 시스템 준비 완료 (GPS 활성화 대기)"))
        self.gps_enable_time = time.time() + 10 # 10초 후 GPS 표시 예약   - 수정
        # 카운트다운 팝업창 띄우기
        self.after(0, lambda: CountdownProgressBarPopup(self, 10, self.gps_enable_time, "GPS 초기화..."))    # 수정

    def mavlink_loop(self):
        """MAVLink 메시지를 지속적으로 수신하여 위치 정보를 큐에 넣는 루프"""
        while self.running:  # 수정
            if not self.drone:
                time.sleep(0.1)
                continue

            try:
                msg = self.drone.recv_match(
                    type='GLOBAL_POSITION_INT',
                    blocking=True,
                    timeout=0.5
                )
                if msg is None:
                    pass
                else :
                    lat = msg.lat / 1e7
                    lon = msg.lon / 1e7
                    self.mav_queue.put((lat, lon))
                time.sleep(0.02)

            except OSError:
                print("[MAVLINK] socket closed")
                break

            except Exception as e:
                print("[MAVLINK ERROR]", e)
                break

    def update_drone_data(self):
        """큐에 쌓인 위치 정보를 지도 UI에 반영하는 루프 (Main Thread)"""
        if not self.running or not self.winfo_exists(): return

        latest = None
        while not self.mav_queue.empty(): # 가장 최근 데이터만 가져오기
            latest = self.mav_queue.get()

        if latest:
            lat, lon = latest
            # GPS 지연 시간이 지나지 않았으면 화면 갱신 생략
            if self.gps_enable_time and time.time() < self.gps_enable_time:
                self.after(100, self.update_drone_data)
                return

            # 초기화 메시지 처리 (최초 1회)
            if not self.init_msg_sent:
                self.init_msg_sent = True 
                self.after(5000, lambda: self.status_var.set("📡 실시간 데이터 수신 중"))
                
            # 드론 마커 생성 또는 위치 업데이트
            if self.drone_marker is None:
                try:
                    drone_raw = Image.open("drone.png")
                    drone_res = drone_raw.resize((50, 50)) 
                    self.drone_icon = ImageTk.PhotoImage(drone_res) 
                    self.drone_marker = self.map_widget.set_marker(lat, lon, icon=self.drone_icon)
                except Exception as e:
                    print("[IMG ERROR]", e)
                    self.drone_marker = self.map_widget.set_marker(lat, lon, text="Drone")
                self.map_widget.set_position(lat, lon) 
            else:
                try:
                    self.drone_marker.set_position(lat, lon) # 위치 갱신
                except Exception as e:
                    print("[MARKER ERROR]", e)
                    
        # 기존 after 취소를 위한 after_id 저장 - 수정
        self.after_id = self.after(50, self.update_drone_data)  # 0.05초 후 재귀 호출
        
    def cleanup(self):
        """프로그램 종료 시 SITL 프로세스를 확실히 정리"""
        print("[EXIT] cleanup SITL")
        try:
            self.sitl.stop()
        except:
            pass
    
    def on_close(self):    # 에러 메시지 해결하기 위해 수정        
        print("[INFO] closing...")
        self.running = False    # 모든 루프 중단 플래그 설정        
        try:       # 메인 GUI 클래스 자체의 after 루프 즉시 취소
            if hasattr(self, "after_id") and self.after_id:
                self.after_cancel(self.after_id)
                self.after_id = None
        except Exception as e:
            print("[after_cancel ERROR]", e)
        
        try:       # tkintermapview 내부 'after' 중지
            if self.map_widget:
                # 타일 서버를 비워 새로운 이미지 요청/업데이트 예약 차단
                self.map_widget.set_tile_server("", max_zoom=1)
                # 내부 캔버스 객체가 있다면 그려진 요소를 모두 지우기
                if hasattr(self.map_widget, "canvas") and self.map_widget.canvas:
                    self.map_widget.canvas.delete("all")
                # 등록된 모든 마커 제거
                self.map_widget.delete_all_marker()
        except Exception as e:
            print("[MAP PRE-CLEANUP ERROR]", e)
        
        # MAVLink 및 네트워크 스레드 종료 
        try:       
            if self.drone:
                self.drone.close()
                self.drone = None
        except Exception as e:
            print("[DRONE CLOSE ERROR]", e)

        try:
            if hasattr(self, "mav_thread") and self.mav_thread.is_alive():
                self.mav_thread.join(timeout=0.5)
        except Exception as e:
            print("[THREAD JOIN ERROR]", e)

        
        try:    # SITL 프로세스 종료
            self.cleanup()
        except Exception as e:
            print("[CLEANUP ERROR]", e)
        
        try:      # 파괴 프로세스 진행
            if self.map_widget:
                self.map_widget.destroy()
                self.map_widget = None
        except Exception as e:
            print("[MAP DESTROY ERROR]", e)
            
        try:
            self.destroy()
            print("[INFO] Closed successfully without errors.")
        except:
            pass
        
        os._exit(0)

    def handle_crash(self, exc_type, exc_value, exc_traceback):
        """치명적 에러(Crash) 발생 시 SITL을 끄고 안전하게 종료"""
        print("[FATAL ERROR]")
        traceback.print_exception(exc_type, exc_value, exc_traceback)
        self.cleanup()
        sys.exit(1)

# =========================================================
# 4. 카운트다운 팝업 클래스 (Progress Bar 포함)
# =========================================================
class CountdownProgressBarPopup(tk.Toplevel):
    def __init__(self, parent, seconds, target_time, title_text="대기 중..."):
        super().__init__(parent)
        self.parent = parent
        self.target_time = target_time
        self.title(title_text)        
        # 팝업창 위치를 메인 창 중앙으로 계산
        width, height = 300, 60
        parent_x, parent_y = parent.winfo_rootx(), parent.winfo_rooty()
        pos_x = parent_x + (parent.winfo_width() // 2) - (width // 2)
        pos_y = parent_y + (parent.winfo_height() // 2) - (height * 4)
        
        self.geometry(f"{width}x{height}+{pos_x}+{pos_y}")
        self.resizable(False, False)
        self.attributes('-topmost', True) # 항상 위
        self.progress = ttk.Progressbar(self, orient="horizontal", length=250, mode="determinate")
        self.progress.pack(pady=(10, 2))
        self.progress["maximum"] = seconds        
        self.time_label = tk.Label(self, text=f"{seconds}초", font=("맑은 고딕", 10, "bold"))
        self.time_label.pack(pady=(0, 5))        
        self.update_countdown()
    
    def update_countdown(self):
        """0.1초마다 남은 시간을 체크하여 UI와 메인 상태바를 동기화"""
        now = time.time()
        remaining_float = self.target_time - now
        remaining_int = int(max(0, remaining_float))
        
        if remaining_float > 0:
            self.progress["value"] = self.progress["maximum"] - remaining_float
            self.time_label.config(text=f"{remaining_int}초 후 완료", fg="blue")
            if remaining_float < 5: # 5초 미만부터 메인 상태바에 표시 - 수정
                self.parent.status_var.set(f"시스템 안정화 대기 중... ({remaining_int}초 남음)")
            self.after(100, self.update_countdown)
        else:
            self.parent.status_var.set("준비 완료!!")
            self.destroy() # 시간 종료 시 팝업 닫기

# =========================================================
# 5. 실행부
# =========================================================
if __name__ == "__main__":
    app = GCSMap()
    app.mainloop()
    
    
    
    