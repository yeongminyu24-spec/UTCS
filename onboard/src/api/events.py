"""실험 이벤트 기록용 인터페이스."""

from flask import Blueprint
from flask.typing import ResponseReturnValue

events_bp = Blueprint("events", __name__)
destination_stub_bp = Blueprint("destination_stub", __name__)


@events_bp.route("/update_bullet", methods=["POST"])
def receive_bullet_impact() -> ResponseReturnValue:
    """POST /update_bullet: 탄착 이벤트의 사후 기록을 위한 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError


@destination_stub_bp.route("/set_destination", methods=["POST"])
def handle_set_destination() -> ResponseReturnValue:
    """POST /set_destination: 목적지 설정 이벤트의 기록을 위한 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError


@events_bp.route("/update_obstacle", methods=["POST"])
def receive_obstacles() -> ResponseReturnValue:
    """POST /update_obstacle: 실험 환경의 장애물 배치 기록을 위한 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError


@events_bp.route("/collision", methods=["POST"])
def receive_collision() -> ResponseReturnValue:
    """POST /collision: 충돌 이벤트 기록을 위한 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError
