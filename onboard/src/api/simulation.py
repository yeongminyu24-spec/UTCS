"""시뮬레이션 생명주기 관련 인터페이스."""

from flask import Blueprint
from flask.typing import ResponseReturnValue

simulation_stub_bp = Blueprint("simulation_stub_bp", __name__)


@simulation_stub_bp.route("/init", methods=["GET"])
def init_simulation() -> ResponseReturnValue:
    """GET /init: 시뮬레이션 초기 설정 요청에 해당하는 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError


@simulation_stub_bp.route("/start", methods=["GET"])
def get_start_status() -> ResponseReturnValue:
    """GET /start: 시뮬레이션 시작 상태 조회에 해당하는 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError
