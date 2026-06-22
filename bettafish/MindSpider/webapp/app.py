"""Flask application factory for MindSpider Web App."""
from pathlib import Path
from flask import Flask, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS

from .config import FlaskConfig

def create_app() -> Flask:
    app = Flask(
        __name__,
        static_folder=str(Path(__file__).parent / "static"),
        static_url_path="/static-reserved",  # unused path, don't conflict with SPA
    )
    app.config.from_object(FlaskConfig)
    CORS(app, origins="*")

    # Use WebappBase as the model class so Flask-SQLAlchemy adopts its metadata
    from .models import WebappBase
    db = SQLAlchemy(model_class=WebappBase)
    db.init_app(app)

    # Register API blueprints
    from .api.tasks import tasks_bp
    from .api.data import data_bp
    from .api.auth import auth_bp
    from .api.export import export_bp
    app.register_blueprint(tasks_bp, url_prefix="/api/v1/tasks")
    app.register_blueprint(data_bp, url_prefix="/api/v1/data")
    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(export_bp, url_prefix="/api/v1/export")

    # Serve Vue SPA (production: built files in webapp/static/)
    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_spa(path):
        from flask import abort
        if path.startswith("api/"):
            abort(404)
        static_dir = Path(__file__).parent / "static"
        if path and (static_dir / path).is_file():
            return send_from_directory(str(static_dir), path)
        return send_from_directory(str(static_dir), "index.html")

    # Create webapp tables on first request
    with app.app_context():
        WebappBase.metadata.create_all(db.engine)

    return app
