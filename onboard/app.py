from flask import Flask

from onboard.src.api import movement_bp, register_recording_blueprints


def create_app() -> Flask:
    app = Flask(__name__, static_folder=None)
    register_recording_blueprints(app)
    app.register_blueprint(movement_bp)
    return app
