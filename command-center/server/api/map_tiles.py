import re
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, send_from_directory

map_tiles = Blueprint("map_tiles", __name__)


@map_tiles.get("/api/maps/terrain/tiles/<code>.png")
def get_map_tile(code: str) -> Response:
    if code == "root":
        filename = Path("root.png")
    elif re.fullmatch(r"[ABCD]{1,3}", code):
        filename = Path(*code) / f"{code}.png"
    else:
        abort(404)

    tile_dir = Path(current_app.config["TERRAIN_TILE_DIR"])
    satellite = filename.with_stem(f"{filename.stem}_satellite")
    if (tile_dir / satellite).is_file():
        filename = satellite

    return send_from_directory(
        tile_dir,
        filename.as_posix(),
        mimetype="image/png",
    )
