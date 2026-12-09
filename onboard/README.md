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

## 테스트

```powershell
.\onboard\.venv\Scripts\python.exe -m unittest discover -s onboard/tests -v
```
