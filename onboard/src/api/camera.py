"""실험 영상 기록용 인터페이스."""

from flask import Blueprint
from flask.typing import ResponseReturnValue

camera_bp = Blueprint("camera", __name__)


@camera_bp.route("/stereo_image", methods=["POST"])
def receive_stereo_image() -> ResponseReturnValue:
    """POST /stereo_image: 좌우 카메라 이미지 기록을 위한 자리표시 함수."""
    # TODO: 구현되지 않은 자리표시 함수.
    raise NotImplementedError
