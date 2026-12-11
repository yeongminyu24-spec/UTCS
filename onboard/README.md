# 독립 모사 환경

독립적인 비무장 모사 연구용 Flask 서버다. 일반 실행에서는 기록용 라우트와 `POST /get_action`을 등록한다. 아직 구현이 필요한 핸들러는 HTTP 501을 반환한다.

`POST /get_action`은 시뮬레이터가 비무장 주행 명령을 요청하는 엔드포인트다. 향후 모델이 결정한 이동 명령을 이 요청의 응답으로 반환한다.

## 실행

저장소 루트에서 실행한다.

```powershell
python -m venv onboard/.venv
.\onboard\.venv\Scripts\python.exe -m pip install -r onboard/requirements.txt
.\onboard\.venv\Scripts\python.exe -m flask --app onboard.app run --port 5100
```

로컬 개발 주소는 `http://127.0.0.1:5100`이다.

## 지형별 온보드 PC 운영 및 좌표 변환

중앙 서버, 웹 상황도, 지형별 온보드 서버 5대를 별도 PC에서 운영할 때 온보드 PC마다 담당 `terrainIndex`를 미리 지정한다. Unity에서 **Load Map**으로 여는 `.map` 파일의 `terrainIndex`는 해당 PC의 설정과 일치해야 한다.

| 담당 지형 | Unity `terrainIndex` | 상황도 타일 | 전체 지도 오프셋 `(X, Z)` |
| --- | ---: | --- | --- |
| 강 계곡 | 0 | `DBC` | (1800, 600)m |
| 도로 분지 | 1 | `CCB` | (300, 300)m |
| 숲 구릉 | 2 | `CBC` | (600, 600)m |
| 암석 고원 | 4 | `AAD` | (300, 1800)m |
| 밝은 돌 평원 | 3 | `ABD` | (900, 1800)m |

전체 지도는 300m × 300m 타일을 8×8로 배치한 가상 좌표계를 사용한다. 원점은 전체 지도의 왼쪽 아래이고, `+X`는 오른쪽, `+Z`는 위쪽이다.

1. 세션 시작 시 온보드는 해당 PC의 지형 설정과 지정한 `.map` 파일의 `terrainIndex`를 비교한다. 두 인덱스가 다르면 오류를 표시하고 전체 좌표 전송을 시작하지 않는다.
2. `POST /info`의 `playerPos`는 시뮬레이터의 지역 좌표로 기록한다. 중앙 서버로 보낼 때는 `X = offsetX + x`, `Z = offsetZ + z`, `Y = y`로 변환하고 `session_id`와 `tile_code`도 포함한다. 예를 들어 도로 분지의 지역 좌표 `(60, 8, 27.23)`은 전체 좌표 `(360, 8, 327.23)`이 된다.
3. 실행 중 지형을 변경했다면 새 지형을 지정해 세션을 다시 시작한다. 현재 Unity API는 지형 인덱스나 실제로 불러온 파일을 온보드에 알려주지 않으므로, 실행 화면에서 담당 지형이 선택되었는지 확인한다.

PC별 설정에는 지형 인덱스를 두고, 인덱스별 타일 코드와 오프셋은 공통 매핑으로 관리한다. 위 절차는 운영 설계이며, 설정 검증과 좌표 변환 및 중앙 서버 전송은 구현 예정이다.

## 테스트

```powershell
.\onboard\.venv\Scripts\python.exe -m unittest discover -s onboard/tests -v
```
