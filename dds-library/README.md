# DDS Library — 독립 실험

합성 데이터를 이용한 독립적인 일반 DDS 라이브러리 실험 영역이다.

## Windows PC 준비

- 저장소 접근 권한과 Git을 준비한다.
- **Windows x64용 Python 3.11**과 `py` 런처를 사용한다. `py -3.11 --version`으로 확인한다.
- Cyclone DDS Python 패키지와 버전은 `requirements.txt`에 기록되어 있다. Windows x64용 wheel에 필요한 Cyclone DDS C 라이브러리가 포함되어 있다.

저장소를 받은 뒤 `C:\UTCS\dds-library` 또는 해당 PC의 `dds-library` 디렉터리에서 실행한다.

```powershell
py -3.11 --version
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe -c "from cyclonedds.domain import DomainParticipant; from importlib.metadata import version; print(version('cyclonedds'))"
```

마지막 명령의 예상 출력은 `11.1.0`이다. `.venv`가 이미 있다면 먼저 `.\.venv\Scripts\python.exe --version`으로 확인한다. 다른 Python 버전으로 만든 환경이 있으면 새 폴더 `.venv/dds311`에 환경을 생성하고, 이후 명령에서 해당 환경의 Python을 사용한다.

Windows용 Python 3.14 wheel은 이 패키지 버전에 제공되지 않는다. `Could not locate cyclonedds`가 나타나면 실행한 Python이 3.11 x64인지, 설치 명령에 `--only-binary=:all:`이 들어 있는지 확인한다. [PyPI 배포 파일](https://pypi.org/project/cyclonedds/11.1.0/#files)

## 로컬 송수신 확인

같은 프로세스에서 DDS 참여자 두 개를 만들어 합성 문자열 한 건을 송수신한다. 별도 PC에서 아래 블록을 그대로 실행한다.

```powershell
@'
from dataclasses import dataclass
from time import monotonic, sleep

from cyclonedds.domain import DomainParticipant
from cyclonedds.idl import IdlStruct
from cyclonedds.pub import DataWriter
from cyclonedds.sub import DataReader
from cyclonedds.topic import Topic


@dataclass
class SmokeMessage(IdlStruct):
    text: str


sender = DomainParticipant(71)
receiver = DomainParticipant(71)
writer = DataWriter(sender, Topic(sender, "UtcsDdsSmoke", SmokeMessage))
reader = DataReader(receiver, Topic(receiver, "UtcsDdsSmoke", SmokeMessage))

deadline = monotonic() + 8
while monotonic() < deadline:
    writer.write(SmokeMessage("hello-dds"))
    sleep(0.25)
    if any(getattr(sample, "text", None) == "hello-dds" for sample in reader.take()):
        print("DDS smoke test OK")
        break
else:
    raise SystemExit("DDS smoke test failed: no sample received")
'@ | .\.venv\Scripts\python.exe -
```

`DDS smoke test OK`가 나오면 해당 PC에서 패키지 로드와 로컬 송수신이 동작한 것이다. 두 PC 간 통신을 시험할 때는 두 프로세스에 같은 DDS 도메인 ID, 토픽 이름, 메시지 타입을 사용하고, 네트워크와 방화벽이 DDS 통신을 허용하는지 확인한다.
