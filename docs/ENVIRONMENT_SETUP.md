# 개발 환경

## 공통 도구

Git, Git LFS, VSCode를 사용한다. Python 및 JavaScript 도구의 정확한 버전과 라이브러리 버전은 팀에서 결정한다.

```bash
git lfs install
git clone https://github.com/jasonyim999/UTCS.git
cd UTCS
git lfs pull
```

Private 저장소이므로 팀원에게 적절한 GitHub 접근 권한이 필요하다. 인증정보는 저장소에 기록하지 않는다.

Python 모듈은 각 디렉터리에서 독립적인 가상환경을 사용하고 해당 requirements.txt의 확정된 의존성만 설치한다. 초기 requirements.txt는 자리표시이며 설치 가능한 완성 환경을 의미하지 않는다.

.env.example은 공개 가능한 설정 항목의 템플릿이다. 실제 .env, 로컬 DB 및 가상환경은 커밋하지 않는다.

## 기술 선택

웹: HTML/CSS/JavaScript, 지도 라이브러리는 OpenLayers 후보. 일반 서버 연구: Python/Flask/SQLite. 독립 통신 실험: Cyclone DDS 후보. AI 연구용 라이브러리와 버전은 연구 담당자가 결정한다.

현재 실행 기능과 라이브러리 설치 테스트는 아직 제공되지 않는다.
