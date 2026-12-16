# NewMaptest1 실험 (yym)

차량·전차·사람·벽이 섞인 테스트 맵에서 A* 경로를 계획한 실험이다. 출발점은 (10, 10)이고 목적지는 세 곳이다.

| 목적지 | X, Z |
| --- | --- |
| 1 | 10, 290 |
| 2 | 290, 290 |
| 3 | 247, 101 |

## 파일

| 경로 | 내용 |
| --- | --- |
| `NewMaptest1.map` | 시뮬레이터에서 저장한 맵. 장애물 이름·위치·회전만 있고 크기는 없다. |
| `topdown.png` | 맵을 수직으로 내려다본 캡처(912×911px, 약 3.007px/m). 장애물 크기 측정의 근거다. |
| `routes_estimated/` | 크기를 추정값으로 쓰던 이전 모델의 경로. 차량 방향이 90° 어긋나 있었다. |
| `routes_measured/` | `topdown.png`에서 측정한 크기로 다시 계획한 경로. |
| `figures/` | 팀 설명용 그림: 수직뷰 위 두 모델 비교, 여유 잠식 개념도, 경로 비교. |

`goal1_west.png`는 `--clearance 2 --edge-margin 2`처럼 여유를 줄여 서쪽 틈을 통과시킨 경로다. 정확한 실행 옵션은 기록되어 있지 않다.

## 측정 결과

| 종류 | 이전 추정 | 측정 (길이 × 폭) | 이전 모델이 놓친 최대 여유 |
| --- | --- | --- | --- |
| Tank002 | 8m 선분 | 9.8 × 3.7m (포신 포함) | 6.0m |
| Car005 | 5m 선분 | 6.3 × 3.0m | 3.8m |
| Human002 | 1m 선분 | 1 × 1m (1px 미만, 측정 불가) | 0.5m |
| Wall x5 | 20m 선분 | 19.6 × 0.7m | 0.35m |

측정값은 `code/drive_astar_route.py`의 `BODY_FOOTPRINTS`와 `WALL_HALF_THICKNESS`에 반영했다. 보이는 외형이며 충돌체 크기는 아니다.

| 목적지 | 경로 길이 (추정 → 측정) | 실제 차체까지 최소 거리 (추정 → 측정) |
| --- | --- | --- |
| 1 | 351.6 → 355.9m | 3.7 → 9.0m |
| 2 | 411.7 → 414.2m | 6.7 → 9.3m |
| 3 | 378.6 → 401.7m | 8.5 → 9.3m |

## 재생성

`research/driving/path_planning`에서 실행한다.

```powershell
$exp = ".\experiments\newmaptest1_yym"
python .\code\drive_astar_route.py --map $exp\NewMaptest1.map --start 10 10 --goal 10 290 --plan-only --plot $exp\routes_measured\goal1.png
python .\code\drive_astar_route.py --map $exp\NewMaptest1.map --start 10 10 --goal 290 290 --plan-only --plot $exp\routes_measured\goal2.png
python .\code\drive_astar_route.py --map $exp\NewMaptest1.map --start 10 10 --goal 247 101 --plan-only --plot $exp\routes_measured\goal3.png
python .\code\drive_astar_route.py --map $exp\NewMaptest1.map --start 10 10 --goal 10 290 --goal 290 290 --goal 247 101 --plan-only --plot $exp\routes_measured\chain_1_2_3.png
```

## 미검증

- 시뮬레이터 실주행은 하지 않았다.
- 수직뷰의 (136, 276)과 (59, 26) 근처 물체는 맵 파일에 없어 장애물에 넣지 않았다.
