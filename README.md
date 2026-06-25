# MAVLink GCS Modular Prototype

기존 단일 Python 파일을 기능별로 분리한 MAVLink GCS 프로토타입입니다.

## 폴더 구조

```text
MAVLink_GCS_modular/
├── main.py                         # 프로그램 실행 진입점
├── config.py                       # 공통 설정값
├── requirements.txt                # 필요한 Python 패키지
├── services/
│   ├── elevation_service.py         # 지형 고도 API 조회
│   ├── sitl_manager.py              # ArduCopter SITL 실행/종료
│   └── mavlink_receiver.py          # MAVLink 위치 데이터 수신 스레드
├── ui/
│   ├── main_window.py               # GCS 메인 화면, 지도, 상태바
│   └── popups.py                    # 카운트다운 팝업
├── utils/
│   └── assets.py                    # 이미지 리소스 로딩
├── assets/                          # home.png, drone.png 등을 넣는 폴더
├── sitl/                            # ArduPilot SITL 실행 파일 및 DLL
└── legacy/
    └── original_single_file.py      # 원본 단일 파일 백업
```

## 실행 방법

```bash
pip install -r requirements.txt
python main.py
```

Windows 환경에서 실행하는 것을 기준으로 구성되어 있습니다. `sitl/ArduCopter.exe`가 포함되어 있어야 합니다.

## 이미지 파일

`assets/home.png`, `assets/drone.png`가 있으면 마커 이미지로 사용합니다. 파일이 없으면 텍스트 마커로 대체됩니다.

## 분리 기준

- `services/`: 외부 기능 및 백그라운드 처리
- `ui/`: Tkinter 화면 구성 및 팝업
- `utils/`: 재사용 가능한 보조 함수
- `config.py`: 프로젝트 전역 설정
