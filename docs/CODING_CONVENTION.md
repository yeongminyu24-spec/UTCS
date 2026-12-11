# 코딩 컨벤션 (초안)

| 항목 | Python | JavaScript |
| --- | --- | --- |
| 클래스 | PascalCase | PascalCase |
| 함수/변수 | snake_case | camelCase |
| 상수 | UPPER_SNAKE_CASE | UPPER_SNAKE_CASE |
| 파일 | snake_case.py | kebab-case.js |
| 들여쓰기 | 공백 4칸 | 공백 4칸 |
| 모듈 | Python package | ES Module |
| 타입 문서화 | Type hints 권장 | JSDoc 권장 |

들여쓰기는 통일을 위한 제안이며 .editorconfig에 반영했다. 팀 합의 후 변경 가능하다.

- UTF-8, LF, 파일 끝 개행을 기본으로 한다.
- 이름에 책임과 의미를 드러내고 임시 축약어를 피한다.
- 주석은 코드로 알기 어려운 이유와 계약을 설명한다.
- 테스트와 기능 코드를 구분한다.
- 자동 포맷터 및 린터는 아직 미선정 상태다.
