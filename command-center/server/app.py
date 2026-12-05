from pathlib import Path

from flask import Flask

from api.map_tiles import map_tiles


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["TERRAIN_TILE_DIR"] = (
        Path(app.root_path) / "assets" / "maps" / "terrain" / "tiles"
    )
    app.config.from_prefixed_env(prefix="UTCS")
    app.register_blueprint(map_tiles)
    return app
