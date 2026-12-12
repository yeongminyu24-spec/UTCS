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
