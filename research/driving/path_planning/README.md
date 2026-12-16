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

`--play`를 빼면 시뮬레이터에 연결하지 않고 계획 경로만 미리 확인한다. 실주행 전에 먼저 확인한다.

### 주요 옵션

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `--route {1,2,3,4}` | 필수 | 목적지 경로 |
| `--play` | 꺼짐 | 실제 게임 세션에서 주행. 없으면 미리보기 |
| `--detour` | 꺼짐 | 임시 바위 제외 구역 우회 |
| `--planner {astar,hybrid_astar}` | `astar` | 경로 계획 알고리즘 |
| `--controller` | `pure_pursuit` | 추종기. 현재 `pure_pursuit`만 지원 |
| `--target-speed` | 5.0 | 요청 속도(m/s). 커브·제동 제한으로 낮아질 수 있다 |
| `--min-turn-radius` | 8.0 | 최소 회전 반경(m). 측정 전 임시값 |
| `--strict-radius` | 꺼짐 | 최소 회전 반경보다 급한 참조 경로를 거부 |
| `--yaw-rate-gain` | 0.8 | 조향 가중치당 회전율(rad/s). 임시값 |
| `--recovery {auto,off,start,rejoin}` | `auto` | 경로 이탈 시 복귀 방식 |
| `--start X Z` | 기준 출발점 | 미리보기 출발점. `--play`에서는 현재 위치를 사용 |

복귀는 차량이 0.35 m/s 미만으로 감속한 뒤 허용 도로 격자 안에서만 계획하며 최대 3회 시도한다.
`rejoin`은 현재 투영 지점보다 4~20m 앞의 경로에 다시 합류하고, `start`는 출발점으로 돌아간다.
`auto`는 출발점 근처(진행 35m 미만, 25m 이내)에서는 `start`, 그 외에는 `rejoin`으로 동작한다.

## 벽 맵 경로 실험

Country Road와 별개인 벽 테스트 맵용 스크립트다. 앞의 두 명령은 시뮬레이터 연결 없이 실행된다.

```powershell
python .\code\plan_wall_route.py --start 35 80 --goal 60 200 --plot .\images\wall_preview.png
python .\code\compare_wall_planners.py --plot .\images\wall_planner_comparison.png
python .\code\drive_astar_route.py --map .\maps\NewMaptest_wall.map --start 35 80 --goal 60 200 --plan-only
```

- `plan_wall_route.py`는 스크린샷에서 추적한 벽 주위로 X-Z 격자 경로를 계획한다. `--clearance`로 벽과의 간격(m)을 바꾼다.
- `compare_wall_planners.py`는 빈 맵과 벽 맵에서 다익스트라와 A*의 비용·탐색 칸 수·시간을 비교한다. 이미지 좌표 기반이라 월드 좌표로 보정되어 있지 않다.
- `drive_astar_route.py`는 저장된 `.map`의 장애물을 읽어 A* 경로를 따라 주행한다. `--plan-only`를 빼면 시뮬레이터에서 주행한다.
  - `--goal X Z`를 반복하면 순서대로 방문한다. 실주행은 매 구간 현재 수신 위치에서 다시 계획하므로 `--start`를 생략해도 된다. `--plan-only`에는 `--start`가 필요하고 `--plot`으로 미리보기 PNG를 저장한다.
  - `--clearance`(기본 6m)는 주행 중 허용 여유, 계획은 여기에 2m를 더한다. `--edge-margin`(기본 4m)은 맵 가장자리 금지 폭이다. 좁은 틈을 통과시키려면 둘을 줄이되 충돌 위험이 커진다.
  - 장애물은 폭이 있는 사각형이며 `--clearance`는 사각형 외곽부터 잰다. 크기는 수직 캡처 `experiments/newmaptest1_yym/topdown.png`(약 3.0px/m, ±0.3m)에서 측정했고 실제 충돌체 크기는 아니다.
    - 벽은 local X 방향이다. `Wall*x10`은 `--wall-length`(기본 40m), `Wall*x5`는 그 절반이며 측정값은 19.6m, 두께 약 0.7m다.
    - 차량은 local Z(전방) 방향이다. `BODY_FOOTPRINTS`의 후방·전방·반폭은 `Car005` 2.5·3.8·1.5m, `Tank002` 3.8·6.0(포신 포함)·1.85m다.
    - `Human002`는 1px 미만이라 측정하지 못해 1m 정사각형을 유지한다.

맵별 실험 자료(맵 파일, 수직 캡처, 결과 이미지)는 `experiments/<맵>_<작성자>/`에 모은다. NewMaptest1은 [experiments/newmaptest1_yym](experiments/newmaptest1_yym/README.md)에 있다.

```powershell
python .\code\drive_astar_route.py --map .\experiments\newmaptest1_yym\NewMaptest1.map --start 10 10 --goal 10 290 --plan-only --plot .\experiments\newmaptest1_yym\routes_measured\goal1.png
```

### 추종 방식 비교 실험

`map_route_experiment.py`는 저장 맵의 A* 경로를 `--controller pure_pursuit`(기본) 또는 `legacy`(기존 경유지 방식)로 추종하고,
두 방식 모두 같은 형식의 로그를 `driving_logs/map_routes`에 남긴다. 실주행은 현재 차량 위치에서 계획하며 목적지는 하나다.

```powershell
python .\code\map_route_experiment.py --map .\experiments\newmaptest1_yym\NewMaptest1.map --goal 10 290 --clearance 2 --edge-margin 2 --controller legacy
python .\code\map_route_experiment.py --map .\experiments\newmaptest1_yym\NewMaptest1.map --goal 10 290 --clearance 2 --edge-margin 2 --controller pure_pursuit --target-speed 5
$logs = Get-ChildItem .\driving_logs\map_routes\*.csv | Where-Object Name -NotLike '*_reference.csv' | Sort-Object LastWriteTime -Descending | Select-Object -First 2
python .\code\analyze_tracking.py $logs.FullName --output .\driving_logs\map_routes\compare
```

- 실험 사이에는 시뮬레이터를 초기화해 같은 출발 위치로 되돌린다.
- 횡오차는 두 방식 모두 처음 계획한 A* 경로 기준이다. `legacy`는 m/s 목표 속도가 없어 속도 오차 RMS가 `null`이다.
- `slowdowns`는 1 m/s 이상에서 0.3 m/s 미만으로 떨어진 횟수(마지막 정지 포함)다. `legacy` 로그의 `replans`는 경로 이탈 후 재계획 횟수다.
- 계획 결과의 최소 코너 반경이 `--min-turn-radius`보다 작으면 경고를 출력한다. Pure Pursuit가 코너를 따라가지 못할 수 있다.

## 참조 경로 재생성

Hybrid A* 참조 CSV와 `images/country_road_hybrid_route_0N.png`는 다음 명령으로 다시 만든다.
맵, 장애물 버퍼 또는 Hybrid A* 설정을 바꾼 뒤 실행한다.

```powershell
python .\code\export_hybrid_routes.py
```

## 파일 구성

| 모듈 | 역할 |
| --- | --- |
| `path_follower.py` | 미터 단위 참조 경로, Pure Pursuit, 속도 PI 제어 |
| `hybrid_astar.py` | 최소 회전 반경을 반영한 전진 Hybrid A* |
| `drive_astar_route.py` | 격자 A* 계획과 벽 맵 주행 |
| `path_recovery.py` | 경로 이탈 시 복귀 경로 계획 |
| `route_mission.py` | 경로 4의 순차 목적지 구성 |
| `map_route_experiment.py` | 저장 맵 A* 경로의 추종 방식별 실주행과 로그 기록 |
| `drive_country_road.py` | Country Road 경로 1~4 계획 및 실행 진입점 |
| `tracking_experiment.py` | 주행 실행과 로그·참조 경로·설정 기록 |
| `simulator_movement_test.py` | 로컬 시뮬레이터 연결 서버 |
| `arrival_times.py` | 성공 도착 시간 CSV 누적 기록 |
| `analyze_tracking.py` | 주행 로그 통계와 궤적 비교 그림 |
| `benchmark_search.py`, `experiment_metrics.py`, `compare_experiments.py` | 알고리즘별 탐색 시간·주행 기록 비교 |
| `plan_wall_route.py`, `compare_wall_planners.py` | 벽 맵 경로 계획과 비교 |
| `export_hybrid_routes.py` | Hybrid A* 참조 경로·이미지 재생성 |

- `code`에는 계획·추종·통신·분석·시간 기록 모듈이 있다.
- `tests`는 독립 테스트다.
- `maps`는 원본 맵, 추출한 배치 좌표, 참조 도로 좌표와 회피 설정이다.
- `images`는 경로 1~4의 계획 경로 예시다.
- 실행 시 생성되는 `driving_logs`와 `simulation_runs`는 버전 관리에서 제외한다.
- `driving_logs/arrival_times.csv`는 성공 도착의 구간 시간과 누적 시간을 기록한다. 첫 실행 시 자동 생성된다.

## 알고리즘별 기록 비교

시뮬레이터 연결 없이 이 폴더에서 다음 명령을 실행한다.

```powershell
python .\code\compare_experiments.py --benchmark 3
Start-Process .\driving_logs\comparison\index.html
```

새 주행 로그만 반영하려면 `python .\code\compare_experiments.py`를 실행하고 브라우저를 새로 고친다.
기존 탐색 결과는 유지된다. 맵이나 알고리즘을 바꿨다면 `--benchmark 3`을 붙여 탐색 시간을 다시 측정한다.

- `search.csv`는 Country Road 1~3번의 공통 도로 시작점과 우회 격자에서 다익스트라, A*, Hybrid A* 탐색을 각각 3회 실행한 중앙값(ms)이다. 반복 횟수는 변경할 수 있다. 격자 준비와 경로 후처리는 제외한다. 두 격자 탐색은 목표를 가장 가까운 칸으로 반올림하며 Hybrid A*는 위치와 방향의 허용 오차를 사용한다.
- `runs.csv`는 `arrival_times.csv`의 성공 도착 구간과 해당 주행 로그를 연결한다. 주행 계획 시간(초)은 기존 기록기의 구간 계획 시간이며 준비와 후처리도 포함한다. 4번은 각 구간을 분리하고 명령 이후 누적 시간은 합산하지 않는다.
- `summary.csv`는 경로, 구간, 설정 속도, 알고리즘별 평균이다. 주행 상태가 `moving`인 표본으로 구간별 속도와 경로 오차를 구하고 각 구간 기록에 같은 가중치를 준다. 속도 단위는 m/s, 오차 단위는 m다. STOP 횟수는 연속된 명령을 하나로 센 값이며 물리적으로 완전히 정지한 횟수와 다를 수 있다.
- 기록이 없는 값은 평균에서 제외한다. 도착 기록이 없는 실험은 비교표에 포함하지 않는다. 다익스트라는 현재 오프라인 탐색 시간만 측정한다. 기존 로그에는 모든 실험 설정이 남지 않으므로 우회 설정과 출발 조건도 동일한지 확인한다.

## 검증

```powershell
python -B -m unittest discover -s tests
```

게임 물리에서 실제 회전율·감속도·최소 회전 반경을 측정한 상태는 아니다.
특히 경로 2~4의 급커브와 목적지 회전 공간은 실주행 검증이 필요하다.
실험 방법, 분석 명령과 제한 사항은 [TRACKING.md](TRACKING.md)를 참고한다.
