"""Flask + Celery configuration. Reads from the same .env as MindSpider CLI."""
import sys
from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field

# Ensure MindSpider root is on sys.path so existing config module is importable
MINDSPIDER_ROOT = str(Path(__file__).resolve().parents[1])
if MINDSPIDER_ROOT not in sys.path:
    sys.path.insert(0, MINDSPIDER_ROOT)

from config import settings as mindspider_settings


def _build_db_uri() -> str:
    """Build synchronous SQLAlchemy URI from MindSpider settings."""
    from urllib.parse import quote_plus
    s = mindspider_settings
    password = quote_plus(s.DB_PASSWORD)
    if s.DB_DIALECT == "postgresql":
        return f"postgresql+psycopg://{s.DB_USER}:{password}@{s.DB_HOST}:{s.DB_PORT}/{s.DB_NAME}"
    return f"mysql+pymysql://{s.DB_USER}:{password}@{s.DB_HOST}:{s.DB_PORT}/{s.DB_NAME}?charset={s.DB_CHARSET}"


class FlaskConfig:
    """Flask configuration class."""
    SECRET_KEY = mindspider_settings.MINDSPIDER_API_KEY or "change-me-in-production"
    SQLALCHEMY_DATABASE_URI = _build_db_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JSON_AS_ASCII = False


class CeleryConfig:
    """Celery configuration."""
    broker_url = "redis://localhost:6379/0"
    result_backend = "redis://localhost:6379/1"
    task_serializer = "json"
    result_serializer = "json"
    accept_content = ["json"]
    timezone = "Asia/Shanghai"
    enable_utc = True
    worker_concurrency = 7
    worker_prefetch_multiplier = 1
    task_routes = {
        "webapp.tasks.crawl_subtask.run_platform_crawl": {"queue": "crawl"},
        "webapp.tasks.label_subtask.run_platform_label": {"queue": "crawl"},
        "webapp.tasks.label_subtask.dispatch_label_tasks": {"queue": "crawl"},
        "webapp.tasks.export_task.run_export": {"queue": "export"},
    }
