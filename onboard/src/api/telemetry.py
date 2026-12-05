"""실험 기록용 상태 데이터 인터페이스."""

from flask import Blueprint
from flask.typing import ResponseReturnValue

telemetry_bp = Blueprint("telemetry", __name__)


@telemetry_bp.route("/info", methods=["POST"])
def receive_info() -> ResponseReturnValue:
    """POST /info: 시뮬레이션 상태 및 로그 수신에 해당하는 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError
