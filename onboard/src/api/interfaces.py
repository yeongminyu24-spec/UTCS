"""주행 명령 요청과 테스트용 객체 탐지 인터페이스."""

from flask import Blueprint
from flask.typing import ResponseReturnValue

interface_stub_bp = Blueprint("interface_stub_bp", __name__)
movement_bp = Blueprint("movement", __name__)


@interface_stub_bp.route("/detect", methods=["POST"])
def handle_detect() -> ResponseReturnValue:
    """POST /detect: 문서상 객체 탐지 인터페이스의 미구현 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError


@movement_bp.post("/get_action")
def handle_get_action() -> ResponseReturnValue:
    """시뮬레이터의 비무장 주행 명령 요청을 받는다."""
    raise NotImplementedError
