import re
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, request, send_from_directory

map_tiles = Blueprint("map_tiles", __name__)
MAP_LAYERS = frozenset({"satellite", "topographic", "height"})


@map_tiles.get("/api/maps/terrain/tiles/<code>.png")
def get_map_tile(code: str) -> Response:
    if code == "root":
        filename = Path("root.png")
    elif re.fullmatch(r"[ABCD]{1,3}", code):
        filename = Path(*code) / f"{code}.png"
    else:
        abort(404)

    layer = request.args.get("layer", "satellite")
    if layer not in MAP_LAYERS:
        abort(400, description="Unsupported map layer")

    tile_dir = Path(current_app.config["TERRAIN_TILE_DIR"])
    layered_file = filename.with_stem(f"{filename.stem}_{layer}")
    if (tile_dir / layered_file).is_file() or layer == "topographic":
        filename = layered_file
    elif layer == "height":
        # Older configured tile directories may still use the misspelled suffix.
        filename = filename.with_stem(f"{filename.stem}_heigtht")

    return send_from_directory(
        tile_dir,
        filename.as_posix(),
        mimetype="image/png",
    )
