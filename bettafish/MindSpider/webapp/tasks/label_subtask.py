"""Async per-platform labeling task — runs after crawl completes."""
from datetime import datetime

from loguru import logger

from ..celery_app import celery
from ..services.content_labeler import ContentLabeler, PLATFORM_TABLE_MAP


@celery.task(
    bind=True,
    name="webapp.tasks.label_subtask.run_platform_label",
    queue="crawl",
    autoretry_for=(Exception,),
    retry_backoff=True,
    retry_kwargs={"max_retries": 3},
)
def run_platform_label(self, task_id: str, platform: str,
                       items_crawled: int, started_at_iso: str = None):
    """Label crawled content for a single platform.

    Reads newly crawled rows from DB, runs LLM labeling in chunks,
    and saves results via bulk insert.
    """
    from ..app import create_app
    from ..models.task import CrawlSubtask, CrawlTask

    app = create_app()
    with app.app_context():
        db = app.extensions["sqlalchemy"]

        content_table = PLATFORM_TABLE_MAP.get(platform)
        if not content_table:
            logger.warning(f"Label subtask: unknown platform {platform}, skipping")
            return {"task_id": task_id, "platform": platform, "status": "skipped"}

        subtask = db.session.query(CrawlSubtask).filter_by(
            task_id=task_id, platform=platform
        ).first()
        if not subtask:
            return {"error": f"Subtask not found: {task_id}/{platform}"}

        # Query newly crawled content
        limit = items_crawled or 50
        query_str = (
            f"SELECT * FROM {content_table} WHERE add_ts >= :started "
            f"ORDER BY add_ts DESC LIMIT :limit"
        ) if started_at_iso else (
            f"SELECT * FROM {content_table} ORDER BY add_ts DESC LIMIT :limit"
        )
        params = {"limit": limit}
        if started_at_iso:
            params["started"] = started_at_iso

        try:
            rows = db.session.execute(db.text(query_str), params).fetchall()
        except Exception as e:
            logger.error(f"Label subtask {task_id}/{platform}: query failed: {e}")
            return {"task_id": task_id, "platform": platform, "status": "query_failed"}

        if not rows:
            logger.info(f"Label subtask {task_id}/{platform}: no rows to label")
            return {"task_id": task_id, "platform": platform, "status": "no_data"}

        # Convert rows to dicts
        columns = rows[0]._fields if hasattr(rows[0], '_fields') else rows[0].keys()
        contents = [dict(zip(columns, row)) for row in rows]

        # Get task info for labeling context
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        topic = task.topic if task else ""
        agent_type = task.agent_type if task else "public_opinion"

        # Run labeling (chunked + retry built into label_batch)
        labeler = ContentLabeler()
        labels = labeler.label_batch(contents, topic, agent_type)

        # Save labels (bulk insert)
        labeler.save_labels(task_id, content_table, contents, labels, db)
        logger.info(f"Label subtask {task_id}/{platform}: labeled {len(labels)} items")

        return {
            "task_id": task_id,
            "platform": platform,
            "status": "labeled",
            "labeled_count": len(labels),
        }


@celery.task(name="webapp.tasks.label_subtask.dispatch_label_tasks")
def dispatch_label_tasks(results, task_id: str):
    """Chord callback: dispatch label tasks for all successfully completed crawl subtasks.

    `results` is a list of return values from the run_platform_crawl chord head.
    """
    from ..app import create_app
    from ..models.task import CrawlSubtask

    app = create_app()
    with app.app_context():
        # Find all completed subtasks for this task
        db = app.extensions["sqlalchemy"]
        subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()

        dispatched = 0
        for sub in subtasks:
            if sub.status != "completed":
                continue
            if sub.items_crawled == 0:
                logger.info(f"Skipping label for {task_id}/{sub.platform}: 0 items")
                continue
            started_at_iso = sub.started_at.isoformat() if sub.started_at else None
            run_platform_label.delay(task_id, sub.platform, sub.items_crawled, started_at_iso)
            dispatched += 1

        logger.info(f"Dispatched {dispatched} label tasks for task {task_id}")
        return {"task_id": task_id, "label_tasks_dispatched": dispatched}
