"""실험 영상 기록용 인터페이스."""

from os import SEEK_END

from flask import Blueprint, current_app, request
from flask.typing import ResponseReturnValue

camera_bp = Blueprint("camera", __name__)


@camera_bp.route("/stereo_image", methods=["POST"])
def receive_stereo_image() -> ResponseReturnValue:
    """좌우 영상 수신 여부와 바이트 수를 확인한다."""
    sizes = {}
    for field in ("left_image", "right_image"):
        image = request.files.get(field)
        sizes[field] = image.stream.seek(0, SEEK_END) if image is not None else None

    current_app.logger.warning(
        "Stereo upload: left_image_bytes=%s right_image_bytes=%s",
        sizes["left_image"],
        sizes["right_image"],
    )
    raise NotImplementedError
