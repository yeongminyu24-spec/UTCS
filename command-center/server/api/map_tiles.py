import re
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, request, send_from_directory

map_tiles = Blueprint("map_tiles", __name__)
LAYER_SUFFIXES = {
    "satellite": "satellite",
    "topographic": "topographic",
    "height": "heigtht",
}


@map_tiles.get("/api/maps/terrain/tiles/<code>.png")
def get_map_tile(code: str) -> Response:
    if code == "root":
        filename = Path("root.png")
    elif re.fullmatch(r"[ABCD]{1,3}", code):
        filename = Path(*code) / f"{code}.png"
    else:
        abort(404)

    layer = request.args.get("layer", "satellite")
    suffix = LAYER_SUFFIXES.get(layer)
    if suffix is None:
        abort(400, description="Unsupported map layer")

    tile_dir = Path(current_app.config["TERRAIN_TILE_DIR"])
    layered_file = filename.with_stem(f"{filename.stem}_{suffix}")
    if layer != "satellite" or (tile_dir / layered_file).is_file():
        filename = layered_file

    return send_from_directory(
        tile_dir,
        filename.as_posix(),
        mimetype="image/png",
    )
