# 프로젝트 구조

8인 협업용 모노레포. 4개 파트에 2명씩 배정하는 안은 가정이며 실제 담당은 미확정이다.

```text
UTCS/
├── command-center/
│   ├── web/       # 일반 지도/웹 UI 모사
│   └── server/    # 일반 웹 서버 연구
├── onboard/       # 독립 모사 환경 자리표시
├── dds-library/   # 일반 DDS 라이브러리 독립 실험
├── research/
│   ├── vision/    # 일반 객체 인식 독립 연구
│   └── driving/   # 비무장 차량 주행 독립 연구
├── shared/        # 공통 모의 데이터/형식
├── docs/
└── .github/
```

| 파트 | 담당 디렉터리 | 인원(안) |
| --- | --- | --- |
| UI | command-center/web | 2 |
| 서버 및 일반 통신 연구 | command-center/server, dds-library | 2 |
| 일반 객체 인식 연구 | research/vision | 2 |
| 비무장 차량 주행 연구 | research/driving | 2 |

onboard, shared 및 루트 설정은 담당 미확정. 공통 영역의 변경은 협의 후 진행한다.

각 파트는 자신의 README, 의존성, 테스트를 관리한다. 초기에는 빈 디렉터리 대신 README 또는 .gitkeep을 둔다. 미사용 하위 디렉터리는 실제 필요가 생길 때 추가할 수 있다.

연구 모듈은 training(학습), inference(독립 추론), models(구조 정의), weights(공유 가중치), datasets(외부 데이터 안내), configs(설정), tests(검증)로 분리한다. 실제 무장 체계와의 연동 구조는 이 구성에 포함되지 않는다.

`deployment/`와 `scripts/`는 현재 사용하지 않으므로 초기 구조에서 제외했다. 필요한 시점에 추가한다. `dds-library/`는 일반 DDS 라이브러리의 독립적인 합성 데이터 실험 영역이며, 현재 구현 및 다른 모듈 연동은 없다.
