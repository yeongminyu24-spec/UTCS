# UTCS

Unmanned Tank Control System — 프로젝트 개발용 저장소.

8인 협업을 위한 모노레포 초기 구성이다. 현재 실제 기능은 구현되어 있지 않으며, 공통 개발 규칙과 디렉터리 및 형상 관리 설정을 제공한다. AI 및 통신 실험은 일반 객체 인식, 비무장 차량 주행, 합성 데이터 기반 통신 등 독립 연구 범위로 구성한다.

## 개발 기준

- 모듈화, 객체 지향 설계 및 SOLID 원칙
- 모듈별 독립 개발, 테스트 및 의존성 관리
- main은 검증된 안정 버전 유지
- 공유 모델 가중치는 동일 저장소에서 Git LFS 사용
- 학습 데이터셋 및 임시 체크포인트는 외부 저장소 관리

## 팀원 시작하기

1. [개발 환경 설정](docs/ENVIRONMENT_SETUP.md)을 읽는다.
2. [프로젝트 구조](docs/PROJECT_STRUCTURE.md)에서 담당 영역을 확인한다.
3. [개발 참여 규칙](CONTRIBUTING.md)과 [Git 운영 규칙](docs/GIT_GUIDE.md)을 확인한다.
4. 각 모듈의 README를 확인한다.

## 문서

| 문서 | 내용 |
| --- | --- |
| [PROJECT_STRUCTURE](docs/PROJECT_STRUCTURE.md) | 디렉터리 및 담당 영역 |
| [DEVELOPMENT_GUIDE](docs/DEVELOPMENT_GUIDE.md) | 객체 지향 및 모듈화 |
| [CODING_CONVENTION](docs/CODING_CONVENTION.md) | 코드 작성 규칙 |
| [GIT_GUIDE](docs/GIT_GUIDE.md) | 브랜치, 커밋 및 PR |
| [MODEL_MANAGEMENT](docs/MODEL_MANAGEMENT.md) | 모델 버전 및 LFS |
| [ENVIRONMENT_SETUP](docs/ENVIRONMENT_SETUP.md) | 개발 환경 |
| [DEPLOYMENT_GUIDE](docs/DEPLOYMENT_GUIDE.md) | 일반 배포 원칙 |
| [AGENTS](AGENTS.md) | AI 코딩 도구 작업 지침 |

파트별 인원 및 계정, develop 브랜치 사용 여부, 배포 방식과 라이브러리 버전은 미확정이다. 이 초기 버전은 실행 가능한 제품이 아니다.
