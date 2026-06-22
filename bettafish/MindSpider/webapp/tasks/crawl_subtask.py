"""Per-platform crawl subtask — runs crawl only (labeling is async via label_subtask)."""
import json
from datetime import datetime

from loguru import logger

from ..celery_app import celery
from ..services.content_labeler import PLATFORM_TABLE_MAP


@celery.task(bind=True, name="webapp.tasks.crawl_subtask.run_platform_crawl", queue="crawl")
def run_platform_crawl(self, task_id: str, platform: str):
    """Execute crawl for a single platform.

    Flow:
    1. Check cookie status via cookie_bridge
    2. Read keywords/config from parent CrawlTask
    3. Call CrawlEngine.crawl_platform() with cookie login
    4. Update subtask counts and parent progress
    5. Labeling is handled separately by label_subtask (dispatched via chord callback)
    """
    from ..app import create_app
    from ..models.task import CrawlSubtask, CrawlTask
    from ..services.crawl_engine import CrawlEngine

    app = create_app()
    with app.app_context():
        db = app.extensions["sqlalchemy"]
        subtask = db.session.query(CrawlSubtask).filter_by(
            task_id=task_id, platform=platform
        ).first()

        if not subtask:
            return {"error": f"Subtask not found: {task_id}/{platform}"}

        subtask.status = "running"
        subtask.progress = 10
        subtask.started_at = datetime.now()
        db.session.commit()
        _update_parent_progress(task_id)

        try:
            # Step 1: Get keywords and config from parent task
            task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
            keywords = task.keywords if task.keywords else [task.topic]
            if isinstance(keywords, str):
                keywords = json.loads(keywords)

            task_config = task.config if task.config else {}
            if isinstance(task_config, str):
                task_config = json.loads(task_config)
            max_notes = task_config.get("max_notes", 50)

            # Step 2: Check if we have active cookies
            from ..services.cookie_bridge import get_cookie_string
            cookie_str = get_cookie_string(platform)

            if not cookie_str:
                subtask.status = "login_wait"
                subtask.error_message = "需要登录: 请先在登录管理页面完成登录"
                subtask.completed_at = datetime.now()
                db.session.commit()
                logger.warning(f"Subtask {task_id}/{platform}: login required (no active cookies)")
                _update_parent_progress(task_id)
                return {
                    "task_id": task_id,
                    "platform": platform,
                    "status": "login_wait",
                    "error": "需要登录: 请先在登录管理页面完成登录",
                }

            logger.info(
                f"Subtask {task_id}/{platform}: starting crawl "
                f"(login=cookie, {len(keywords)} keywords, max_notes={max_notes}, cookies={len(cookie_str)} chars)"
            )

            subtask.progress = 30
            db.session.commit()
            _update_parent_progress(task_id)

            # Record item count before crawl
            content_table = PLATFORM_TABLE_MAP.get(platform)
            from sqlalchemy import text as sa_text
            pre_count = 0
            if content_table:
                try:
                    pre_count = db.session.execute(
                        sa_text(f"SELECT COUNT(*) FROM {content_table}")
                    ).scalar() or 0
                except Exception:
                    pre_count = 0

            # Step 3: Execute crawl (no polling thread — single progress update on completion)
            engine = CrawlEngine()
            result = engine.crawl_platform(
                platform=platform,
                keywords=keywords,
                login_type="cookie",
                max_notes=max_notes,
                cookie_string=cookie_str,
            )

            # Step 4: Count new items from DB
            items_crawled = 0
            comments_crawled = 0
            if result.get("success", False) and content_table:
                try:
                    post_count = db.session.execute(
                        sa_text(f"SELECT COUNT(*) FROM {content_table}")
                    ).scalar() or 0
                    items_crawled = post_count - pre_count
                except Exception:
                    items_crawled = result.get("notes_count", 0)
                comments_crawled = result.get("comments_count", 0)

            # Step 5: Update subtask
            if result.get("success", False):
                subtask.status = "completed"
                subtask.progress = 100
                subtask.items_crawled = items_crawled
                subtask.comments_crawled = comments_crawled
                subtask.completed_at = datetime.now()
                logger.info(
                    f"Subtask {task_id}/{platform}: completed "
                    f"({items_crawled} items, {comments_crawled} comments)"
                )
            else:
                subtask.status = "failed"
                subtask.error_message = result.get("error", "爬取失败")
                subtask.items_crawled = items_crawled
                subtask.completed_at = datetime.now()
                logger.error(f"Subtask {task_id}/{platform}: failed - {subtask.error_message}")

            db.session.commit()
            _update_parent_progress(task_id)

            return {
                "task_id": task_id,
                "platform": platform,
                "status": subtask.status,
                "items_crawled": items_crawled,
                "started_at": subtask.started_at.isoformat() if subtask.started_at else None,
                "result": result,
            }

        except Exception as e:
            logger.exception(f"Subtask {task_id}/{platform}: exception - {e}")
            subtask.status = "failed"
            subtask.error_message = str(e)
            subtask.completed_at = datetime.now()
            db.session.commit()
            try:
                _update_parent_progress(task_id)
            except Exception as progress_err:
                logger.warning(f"Failed to update parent progress for {task_id}: {progress_err}")
            raise


def _update_parent_progress(task_id: str, _db=None):
    """Update parent task progress based on subtask progress averages."""
    from ..models.task import CrawlSubtask, CrawlTask

    if _db is None:
        from flask import current_app
        _db = current_app.extensions["sqlalchemy"]

    subtasks = _db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()
    total = len(subtasks)
    if not total:
        return

    progress = int(sum(s.progress for s in subtasks) / total)
    completed = sum(1 for s in subtasks if s.status == "completed")
    failed = sum(1 for s in subtasks if s.status == "failed")
    login_wait = sum(1 for s in subtasks if s.status == "login_wait")

    task = _db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    task.progress = progress

    if completed + failed + login_wait == total:
        if failed > 0 or login_wait > 0:
            task.status = "completed"
            task.error_message = f"部分平台未完成: {failed}个失败, {login_wait}个需要登录"
        else:
            task.status = "completed"
        task.completed_at = datetime.now()

    _db.session.commit()
