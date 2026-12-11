"""온보드 API 및 테스트 전용 경로의 등록 관리."""

from flask import Flask
from flask.typing import ResponseReturnValue

from .camera import camera_bp
from .events import destination_stub_bp, events_bp
from .interfaces import interface_stub_bp, movement_bp
from .simulation import simulation_stub_bp
from .telemetry import telemetry_bp

_recording_blueprints = (telemetry_bp, events_bp, camera_bp)
_test_stub_blueprints = (simulation_stub_bp, interface_stub_bp, destination_stub_bp)


def handle_not_implemented(error: NotImplementedError) -> ResponseReturnValue:
    """미구현 함수 호출에 HTTP 501을 반환한다."""
    return {"error": "Not implemented"}, 501


def _require_testing(state) -> None:
    """미구현 제어 인터페이스의 일반 애플리케이션 등록을 거부한다."""
    if not state.app.testing:
        raise RuntimeError("Placeholder blueprints are test-only.")


for blueprint in (*_recording_blueprints, movement_bp, *_test_stub_blueprints):
    blueprint.register_error_handler(NotImplementedError, handle_not_implemented)

for blueprint in _test_stub_blueprints:
    blueprint.record(_require_testing)


def register_recording_blueprints(app: Flask) -> None:
    """수동 기록용 Blueprint만 등록한다. 실행 서버는 시작하지 않는다."""
    for blueprint in _recording_blueprints:
        app.register_blueprint(blueprint)


def register_test_stub_blueprints(app: Flask) -> None:
    """독립 HTTP 경로 테스트에서만 나머지 미구현 경로를 등록한다."""
    if not app.testing:
        raise RuntimeError("Placeholder blueprints are test-only.")
    for blueprint in _test_stub_blueprints:
        app.register_blueprint(blueprint)
