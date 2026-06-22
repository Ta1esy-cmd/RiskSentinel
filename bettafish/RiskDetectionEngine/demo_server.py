"""Standalone Flask server for the risk detection demo page."""

from flask import Flask
from flask_cors import CORS

from RiskDetectionEngine.flask_interface import risk_bp


def create_app() -> Flask:
    app = Flask(__name__)
    CORS(app, resources={r"/api/risk/*": {"origins": "*"}})
    app.register_blueprint(risk_bp)
    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="127.0.0.1", port=5055, debug=False)
