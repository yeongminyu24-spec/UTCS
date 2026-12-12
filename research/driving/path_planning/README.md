# 가상 시뮬레이터 경로 계획 및 추종

Country Road 맵의 경로 1~4, A* 경로 계산, Pure Pursuit 추종기, 주행 분석과 도착 시간 기록을 포함한다.
가상 시뮬레이터의 이동 실험용이며 실제 장비 제어나 사격·교전 기능을 포함하지 않는다.

## 설치 및 실행

이 폴더에서 다음 명령을 실행한다.

```powershell
python -m pip install -r requirements.txt
python .\code\simulator_movement_test.py --start 35 80
```

시뮬레이터에서 `maps/Country-Road-editable-structures.map`을 불러오고 초기화 후 Tracking Mode와 Log Mode를 켠다.
별도 터미널에서 실행한다.

```powershell
python .\code\drive_country_road.py --route 1 --detour --controller pure_pursuit --target-speed 5 --play
```

`--route 2`는 동쪽, `--route 3`은 남쪽, `--route 4`는 북쪽·동쪽·남쪽의 순차 방문이다.
현재 요청 속도는 곡률과 제동 조건으로 낮아질 수 있다.
`--planner hybrid_astar`를 추가하면 최소 회전 반경을 적용한 Hybrid A*로 계획한다. 기본값은 기존 A*다.
Hybrid A* 경로 1~4 예시 이미지와 참조 CSV는 각각 `images`, `maps/Country-Road-editable-structures/hybrid_routes`에 있다.

## 파일 구성

- `code`에는 계획·추종·통신·분석·시간 기록 모듈이 있다.
- `tests`는 독립 테스트다.
- `maps`는 원본 맵, 추출한 배치 좌표, 참조 도로 좌표와 회피 설정이다.
- `images`는 경로 1~4의 계획 경로 예시다.
- 실행 시 생성되는 `driving_logs`와 `simulation_runs`는 버전 관리에서 제외한다.
- `driving_logs/arrival_times.csv`는 성공 도착의 구간 시간과 누적 시간을 기록한다. 첫 실행 시 자동 생성된다.

## 검증

```powershell
python -B -m unittest discover -s tests
```

게임 물리에서 실제 회전율·감속도·최소 회전 반경을 측정한 상태는 아니다.
특히 경로 2~4의 급커브와 목적지 회전 공간은 실주행 검증이 필요하다.
실험 방법, 분석 명령과 제한 사항은 [TRACKING.md](TRACKING.md)를 참고한다.
