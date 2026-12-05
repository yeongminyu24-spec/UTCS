"""문서상 인터페이스 이름의 비활성 자리표시. 실제 연동 기능은 제공하지 않는다."""

from flask import Blueprint
from flask.typing import ResponseReturnValue

interface_stub_bp = Blueprint("interface_stub_bp", __name__)


@interface_stub_bp.route("/detect", methods=["POST"])
def handle_detect() -> ResponseReturnValue:
    """POST /detect: 문서상 객체 탐지 인터페이스의 미구현 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError


@interface_stub_bp.route("/get_action", methods=["POST"])
def handle_get_action() -> ResponseReturnValue:
    """POST /get_action: 문서상 액션 요청 인터페이스의 미구현 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError
