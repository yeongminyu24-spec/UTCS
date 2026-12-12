# 가상 시뮬레이터 경로 추종 실험

Pure Pursuit를 먼저 검증한다. 기존 경유지 방식은 `--controller legacy`로 선택할 수 있다.
Stanley 및 MPC는 아직 구현하지 않았다.

## 구조

- `path_follower.py`는 X,Z 미터 좌표의 경로 투영, 1m 간격 참조점, 속도 비례 전방 주시점, Pure Pursuit 곡률, 속도 PI 제어를 담당한다.
- 차량 위치는 중심점으로 가정하고, 방향은 +Z 기준 시계 방향이다. 위치 변화량으로 m/s를 계산한다.
- 가상 궤도차량의 조향은 곡률에서 회전율을 구하고 A/D 가중치로 변환한다. 자동차의 전륜 조향각으로 취급하지 않는다.
- 새 추종기의 출력은 최종 0~1 가중치다. 기존 `action()`의 두 배 변환은 어댑터에서 상쇄한다.
- 목표 속도는 커브의 횡가속도 및 목적지 제동 제한으로 낮아질 수 있다. 10m/s 요청은 항상 10m/s로 달린다는 의미가 아니다.

## 실행

작업 폴더는 `research/driving/path_planning`이다.

터미널 1에서 서버를 시작한다.

```powershell
python .\code\simulator_movement_test.py --start 35 80
```

Country Road 맵에서 Restart 후 Tracking Mode와 Log Mode를 켠다.
터미널 2에서 첫 실험을 시작한다.

```powershell
python .\code\drive_country_road.py --route 1 --detour --controller pure_pursuit --target-speed 5 --play
```

초기화해 같은 출발 위치로 되돌린 뒤 두 번째 실험을 실행한다.

```powershell
python .\code\drive_country_road.py --route 1 --detour --controller pure_pursuit --target-speed 10 --play
```

`driving_logs`에는 매 실험의 CSV, 1m 참조 경로 CSV, 설정 JSON이 생성된다.
최신 두 속도 실험의 비교 그림과 통계를 만들 수 있다.

```powershell
$fiveLog = Get-ChildItem .\driving_logs\pursuit_5mps_*.csv | Where-Object Name -NotLike '*_reference.csv' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
$tenLog = Get-ChildItem .\driving_logs\pursuit_10mps_*.csv | Where-Object Name -NotLike '*_reference.csv' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python .\code\analyze_tracking.py $fiveLog.FullName $tenLog.FullName --output .\images\tracking_5_vs_10
```

횡오차 RMS·95백분위·최대값, 속도 오차 RMS, 평균·최고 속도, 도착 및 충돌 보고 여부를 확인한다.
충돌 보고가 없다는 결과만으로 무충돌을 입증할 수는 없다. 속도 평균은 시동·감속·정지 구간을 포함한 관측 샘플 평균이다.
관측 로그는 서버 상태를 약 0.2초마다 조회하므로 모든 물리 프레임의 기록은 아니다.

## 보정과 LPP 경계

경로 4는 북쪽 → 동쪽 → 남쪽 목적지를 순서대로 방문한다. 북쪽에서 서쪽 교차로,
동쪽에서 중앙 교차로까지는 도로를 되짚어 이동한다. 각 단계에 별도 참조 경로와 로그를 생성한다.
도착 후 새로운 위치 로그로 저속 상태를 연속 확인하고 다음 단계를 시작한다.
충돌, 정체, 수동 정지 또는 통신 중단 시 미션을 중단한다. 게임 초기화 없이 세 단계를 실행한다.

```powershell
python .\code\drive_country_road.py --route 4 --detour --controller pure_pursuit --target-speed 5 --play
```

로그 파일명에 `mission4_stage1`, `mission4_stage2`, `mission4_stage3`가 들어간다.
목적지에서 반대 방향으로 돌아서는 공간과 이후 급커브의 주행 가능 여부는 게임에서 아직 검증하지 않았다.

## 도착 시간 누적 CSV

`driving_logs/arrival_times.csv`에 경로 1~4의 성공한 목표 도착을 한 행씩 누적한다.
기존 실행 명령을 그대로 사용하면 된다. 경로 4는 같은 run_id로 목표 1,2,3을 별도 기록한다.

- `stage_elapsed_s`는 해당 구간의 경로 전송 직전부터 도착 상태를 확인할 때까지의 실제 경과 시간이다.
- `total_elapsed_s`는 실행의 첫 구간 전송 직전부터의 누적 시간이다. 경로 4의 구간 사이 정지 대기와 다음 구간 준비 시간을 포함한다.
- `arrived_at_kst`는 한국 시간 도착 확인 시각이다.
- 목표 및 도착 X,Z, 목표 오차, 요청 속도와 상세 주행 로그 경로도 기록한다.

시뮬레이터 화면의 Time 값을 직접 저장하는 기능은 아니다. 일시정지 시간도 실제 경과 시간에 포함된다.
상태 조회 간격 약 0.2초와 통신 지연이 측정값에 포함된다. 충돌·수동 정지·실패는 성공 도착 행으로 기록하지 않는다.
기존 기록은 덮어쓰지 않으며 이전 주행의 도착 시간을 소급해서 채우지 않는다.

계획 시간을 포함한 열도 같은 CSV에 기록한다.

- `planner`는 `astar` 또는 `hybrid_astar`다.
- `planning_elapsed_s`는 초기 경로 준비·허용 격자 생성·계획·곡률 검사에 사용한 시간이다. 서버 위치 조회 시간은 제외한다.
- `stage_planning_elapsed_s`는 해당 구간의 계획 시간이다. 경로 4는 세 구간을 출발 전에 모두 계획하며 각 행에 전체 계획 시간과 해당 구간 계획 시간을 나누어 기록한다.
- `command_to_arrival_s`는 프로그램의 `main()` 진입부터 해당 목표 도착 확인까지의 시간이다. 계획, 초기 서버 조회, 준비, 주행, 정지 대기 및 복구 시간이 포함된다. Python 실행 파일 기동과 모듈 import 시간은 포함하지 않는다.

기존 `stage_elapsed_s`와 `total_elapsed_s`의 의미는 바꾸지 않았다. 초기 계획 시간은 실행 중 복구 계획 시간과 별개다.
이전 CSV는 원본 백업 `arrival_times.before_planning_*.csv`를 만든 뒤 새 열을 추가하며, 과거 기록의 새 열은 빈칸이다.

## Hybrid A* 경로 선택

기존 `--planner astar`와 새 `--planner hybrid_astar`를 선택할 수 있다. 추종기는 동일한 Pure Pursuit다.

```powershell
python .\code\drive_country_road.py --route 1 --detour --planner hybrid_astar --controller pure_pursuit --target-speed 5 --play
python .\code\drive_country_road.py --route 4 --detour --planner hybrid_astar --controller pure_pursuit --target-speed 5 --play
```

2,3번도 `--route` 값만 변경한다. 기존 A* 경로·이미지는 유지한다.
새 미리보기 이미지는 `images/country_road_hybrid_route_01.png`부터 `04.png`까지다.
추가 생성한 참조 CSV와 설정은 `maps/Country-Road-editable-structures/hybrid_routes`에 저장된다.

새 계획기는 연속 위치와 방향으로 전진 직선·원호를 적분한다. 상태 키는 1m 위치와 5도 방향으로 구분한다.
기본 원호 최소 회전 반경은 8m이며 원호를 0.25m 간격으로 검사한다. 장애물 영역은 기존 추정 버퍼를 사용한다.
곡률 변화율과 정확한 차량 외곽·충돌체 검증은 포함하지 않는다. 탐색은 길이와 조향 비용을 사용하며 전역 최적성을 보장하지 않는다.
계산이 실패하면 오류로 종료하며 A* 경로로 자동 대체하지 않는다.
목표 위치는 0.65m 이내, 목표 방향은 15도 이내로 계획한다. 도착 기록의 목표 좌표는 실제 생성된 종단 좌표다.
그 때문에 원래 지정 목표와 생성된 종단 좌표에 최대 0.65m 차이가 날 수 있다.

라이브 경로 1~3과 경로 4 첫 구간은 현재 차량 방향을 초기 방향으로 사용한다.
오프라인 그림은 첫 도로 선분 방향을 사용한다. 경로 4의 다음 단계는 정지 후 제자리 방향 전환을 가정한다.
이 방향 전환은 전진 Hybrid A* 경로에 포함되지 않으며 게임 내 회전 공간은 별도 검증해야 한다.

미리보기 결과 재생성 명령이다.

```powershell
python .\code\export_hybrid_routes.py
```

구현 참고 자료는 [Dolgov 등의 Hybrid A* 보고서](https://ai.stanford.edu/~ddolgov/papers/dolgov_gpp_stair08.pdf)다.

## 전진 중 조향과 이탈 복구

Pure Pursuit 전방 주시 거리는 기본 3.5m + 속도 × 0.8초이며 2~10m로 제한한다.
조향 가중치 변화율을 초당 0.9로 제한하고, 방향 오차 2도 및 횡오차 0.25m 이내에서는 불필요한 조향을 줄인다.
방향 오차 65도 이하에서는 전진 조향을 사용한다. 작은 과속은 전진 출력을 0으로 낮추고, 큰 과속은 제동한다.
곡선 횡가속도와 목적지 제동 제한은 유지한다.

```powershell
python .\code\drive_country_road.py --route 1 --detour --planner hybrid_astar --target-speed 5 --recovery auto --play
```

`--recovery auto`가 기본값이다. `off`는 자동 복구를 끄고, `start`는 해당 구간 출발점 복귀,
`rejoin`은 기존 참조 경로 재합류를 우선한다.
자동 모드는 구간 출발점에서 25m 이내이고 진행도가 35m 미만이면 출발점으로 복귀한다.
나머지는 현재 진행도 부근의 기존 참조 경로에서 4~20m 앞의 합류 후보를 검사한다.
다른 도로나 이미 방문해야 할 목표를 건너뛰는 전역 재탐색은 하지 않는다.

횡오차 3m 초과 정지 또는 허용 격자 이탈을 감지하면 제동한다.
새 위치 수신과 함께 연속 3회 속도 0.35m/s 미만을 확인한 후 복구를 계획한다.
복구 연결부는 A*로 계산하고 장애물 필터를 적용한 기존 허용 영역 안에서 모든 선분을 검사한다.
이 연결부는 Hybrid A*가 아니며 곡률 제약을 보장하지 않는다. 정지·회전이 필요할 수 있다.
복구 연결부 속도 목표는 최대 2m/s로 낮추고, 합류하면 원래 설정 속도로 복원한다.
출발점 복귀 모드는 출발점 도착 및 정지를 확인한 뒤 원래 목표로 재출발한다.

현재 위치가 허용된 주행 격자 밖이면 알려지지 않은 지형을 가로질러 복귀하지 않고 정지한다.
검증 가능한 연결이 없거나 세 번의 복구를 소진하면 중단한다. 충돌 및 수동 정지는 자동 재출발 대상으로 삼지 않는다.
기존 맵의 장애물 정보가 완전하지 않으므로 자동 복구의 실제 통과 가능성은 게임에서 별도로 검증해야 한다.

복구 중에도 도착 타이머는 리셋하지 않는다. 복귀한 출발점은 최종 목표 도착 CSV에 기록하지 않는다.
주행 CSV에는 `recovery_count`, `recovery_mode`를 추가하고, `_recovery.jsonl`에는 복구 위치·속도·연결 경로를 기록한다.

저속·정지 확인은 중복 조회를 건너뛰고 새로운 시뮬레이터 요청이 들어온 표본만 세며, 새 표본 3회가 느리면 통과한다.
따라서 HTTP 조회 간격보다 게임 위치 갱신이 느린 경우에도 정지 확인이 진행된다.
복구 대기·계획 실패는 주행 CSV의 마지막 행과 `_recovery.jsonl`에 사유를 남긴다.
기존 추정 허용 영역은 유지하고 A*와 Hybrid A* 계획용 격자는 경계에서 약 1m 안쪽으로 제한한다.
지도 끝의 출발·도착 주변은 원래 허용 격자 안에서 예외로 처리한다.
곡률이 0.05/m보다 큰 급커브에서는 목표 속도 초과 0.35m/s에서 제동하고, 직선에서는 기존 0.8m/s 여유를 사용한다.
주행 JSON의 `reference_waypoints_xz`에는 추종기에 보낸 실제 참조 경유지를 보관한다.

초기 회전율 이득 `--yaw-rate-gain 0.8`은 rad/s / 조향 가중치 단위의 임시값이다.
실제 조향 가중치, 속도, 회전율을 직선·완만한 곡선에서 측정해 속도별 보정이 필요하다.
최소 회전 반경 `--min-turn-radius 8`m, 횡가속도 1.2m/s², 감속도 0.8m/s²도 측정값이 아니다.

현재 A* 경로에는 꺾인 폴리라인이 남아 있다. 2m 간격 세 점의 외접원으로 곡률을 진단하며 연속 곡률을 보장하지 않는다.
추종기의 곡률 포화는 LPP의 회전 반경 제약을 대체하지 않는다.
`--strict-radius`는 진단 반경이 설정값보다 작으면 실행을 거부한다.
LPP에는 추후 곡률 제한, 곡률 변화율, 차량 외곽 및 장애물 여유를 포함한 경로 생성·충돌 검증이 필요하다.

1번 경로의 진단 반경은 약 40.41m다. 2번은 약 1.79m, 3번은 약 3.56m여서 8m 가정에 부합하지 않는다.
원본 도로와 충돌 영역도 추정 상태이므로 게임 내 주행 검증이 별도로 필요하다.

## 검증 상태

단위 테스트는 거리 단위, 경로 투영, 교차점에서 진행도 유지, 출력 변환, 감속·종료,
단순 가상 운동 모델에서의 직선·30m 반경 곡선 추종을 확인한다.
단순 모델 테스트의 가속 및 회전율은 게임에서 측정한 모델이 아니다. 실제 5/10m/s 도달 또는 주행 안정성은 아직 검증되지 않았다.

Pure Pursuit 수식의 참고 자료는 Coulter의 CMU 보고서다.
https://publications.ri.cmu.edu/implementation-of-the-pure-pursuit-path-tracking-algorithm
