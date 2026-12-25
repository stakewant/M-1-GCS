# VIMAS: 그림으로 만드는 드론 임무

지도에 그린 선이나 이미지 윤곽을 드론이 따라갈 경로로 바꾸고, **날 수 없는 경로는 보내기 전에 걸러 내는** 지상관제 프로그램(GCS)입니다. PlatCon 2026에서 제1저자로 발표한 VIMAS 논문의 구현 코드입니다.

![지도에서 만든 경로점](docs/vimas_map_route.jpg)

*지도에서 만든 경로점. 지도 데이터 © OpenStreetMap contributors*

## 네 가지 입력

| 입력 | 경로를 만드는 방법 |
|---|---|
| 지도에 그리기 | 마우스로 그린 선을 좌표로 바꿉니다 |
| 이미지 윤곽 | OpenCV로 윤곽을 찾아 실제 크기로 맞춥니다 |
| 세 방향 스케치 | 위에서 본 경로에 옆에서 본 고도를 합칩니다 |
| 3차원 모델 | OBJ, STL의 윤곽을 스케치의 밑그림으로 씁니다 |

어떤 입력이든 고칠 수 있는 경로점 목록으로 바뀝니다. 만든 경로는 바로 실행되지 않고 편집, 대기, 실행 단계를 거칩니다.

![위, 앞, 옆에서 그린 스케치로 만든 3차원 경로](docs/vimas_three_axis.jpg)

## 경로 검사 해보기

3차원 경로는 고도, 구간 거리, 고도 변화, 상승각을 검사합니다. 화면이나 드론 없이 확인할 수 있습니다.

```python
from path3d.path3d_validator import validate_local_3d_path, format_validation_report

# (동쪽 m, 북쪽 m, 고도 m)
path = [(0, 0, 30), (10, 0, 48), (50, 0, 40)]
print(format_validation_report(validate_local_3d_path(path)))
```

```text
Result           : INVALID
...
ERRORS (1)
- WP1→WP2 상승·하강 각도가 너무 큽니다: 60.9° > 35.0°
```

이 검사는 기하학적으로 무리한 경로만 거릅니다. 기체의 움직임, 날씨, 충돌 위험까지 확인하지는 않습니다.

## 프로그램 실행

Windows에서 개발했습니다.

```bash
pip install -r requirements.txt
python main.py
```

시뮬레이션까지 하려면 ArduPilot SITL의 `ArduCopter.exe`와 필요한 DLL을 `sitl/`에 넣어야 합니다. 실행 파일은 저장소에 들어 있지 않습니다.

## 코드 구조

| 폴더 | 하는 일 |
|---|---|
| `path/` | 지도와 이미지 경로 처리, 경로점 만들기와 편집 |
| `path3d/` | 세 방향 스케치 합치기, 3차원 경로 검사 |
| `services/` | 임무 상태 관리, MAVLink 통신, SITL 실행 |
| `ui/` | 지도, 편집기, 임무 화면 |
| `controller/` | 수동 조종 화면 |
| `legacy/` | 기능별로 나누기 전의 코드 |

## 검증한 것과 하지 않은 것

- ArduPilot 시뮬레이터(SITL)에서 경로 생성, 편집, 검사, 대기 과정이 이어지는지 확인했습니다.
- 실제 기체로 비행하지 않았습니다.
- 작업 시간이 줄어드는지, 쓰기 편한지는 측정하지 않았습니다.

## 논문

HyunWoo Lee, JungWoo Yun, Ukjae Ryu. *VIMAS: Visual Mission Authoring System for Ground Control Station.* PlatCon 2026.

연구 소개: https://stakewant.github.io
