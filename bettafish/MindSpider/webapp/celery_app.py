"""Celery application instance for MindSpider Web App."""
from celery import Celery
from .config import CeleryConfig

celery = Celery("mindspider")
celery.config_from_object(CeleryConfig)

# Explicitly import task modules so Celery registers them
from .tasks import crawl_task  # noqa: F401
from .tasks import crawl_subtask  # noqa: F401
from .tasks import export_task  # noqa: F401
from .tasks import recon_task  # noqa: F401
from .tasks import label_subtask  # noqa: F401
