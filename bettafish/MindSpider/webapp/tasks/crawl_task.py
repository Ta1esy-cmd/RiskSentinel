"""Main crawl task dispatcher — orchestrates Phase 1 (recon) and Phase 2 (crawl)."""
import json
from datetime import datetime
from celery import chord
from ..celery_app import celery


@celery.task(bind=True, name="webapp.tasks.crawl_task.dispatch_crawl")
def dispatch_crawl(self, task_id: str):
    """Dispatch Phase 1 reconnaissance task for a new crawl task."""
    from ..app import create_app
    from ..models.task import CrawlTask

    app = create_app()
    with app.app_context():
        db = app.extensions["sqlalchemy"]
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if not task:
            return {"error": f"Task {task_id} not found"}

        task.status = "pending"
        task.started_at = datetime.now()
        db.session.commit()

        from .recon_task import run_recon
        result = run_recon.delay(task_id)

        return {"task_id": task_id, "phase": "recon", "recon_task_id": result.id}


@celery.task(bind=True, name="webapp.tasks.crawl_task.dispatch_phase2")
def dispatch_phase2(self, task_id: str):
    """Dispatch Phase 2 per-platform subtasks after user confirms keywords.

    Uses chord: crawl all platforms in parallel, then dispatch label tasks.
    """
    from ..app import create_app
    from ..models.task import CrawlTask, CrawlSubtask

    app = create_app()
    with app.app_context():
        db = app.extensions["sqlalchemy"]
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if not task:
            return {"error": f"Task {task_id} not found"}

        task.status = "running"
        db.session.commit()

        platforms = json.loads(task.platforms) if isinstance(task.platforms, str) else task.platforms

        for platform in platforms:
            subtask = CrawlSubtask(
                task_id=task_id,
                platform=platform,
                status="pending",
            )
            db.session.add(subtask)
        db.session.commit()

        from .crawl_subtask import run_platform_crawl
        from .label_subtask import dispatch_label_tasks

        job = chord(
            [run_platform_crawl.s(task_id, platform) for platform in platforms],
            dispatch_label_tasks.s(task_id),
        )
        result = job.apply_async()

        return {"task_id": task_id, "platforms": platforms, "chord_id": result.id}
