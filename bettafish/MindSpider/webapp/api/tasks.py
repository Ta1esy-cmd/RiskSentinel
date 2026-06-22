"""Task management REST API."""
import json
import threading
import time
import uuid
from datetime import datetime

from flask import Blueprint, request, jsonify, Response, current_app
from flask_sqlalchemy import SQLAlchemy
from loguru import logger

from ..models.task import CrawlTask, CrawlSubtask, ContentLabel

tasks_bp = Blueprint("tasks", __name__)


# ---------------------------------------------------------------------------
# Serialization helpers
# ---------------------------------------------------------------------------

def _serialize_task(task, include_subtasks=False):
    """Convert a CrawlTask ORM object to a JSON-serializable dict."""
    result = {
        "task_id": task.task_id,
        "topic": task.topic,
        "agent_type": task.agent_type,
        "platforms": json.loads(task.platforms) if isinstance(task.platforms, str) else task.platforms,
        "status": task.status,
        "progress": task.progress,
        "keywords": json.loads(task.keywords) if task.keywords and isinstance(task.keywords, str) else task.keywords,
        "analysis": json.loads(task.analysis) if task.analysis and isinstance(task.analysis, str) else task.analysis,
        "error_message": task.error_message,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }
    if include_subtasks:
        db = _get_db()
        subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task.task_id).all()
        result["subtasks"] = [_serialize_subtask(s) for s in subtasks]
    return result


def _serialize_subtask(subtask):
    """Convert a CrawlSubtask ORM object to a JSON-serializable dict."""
    result = {
        "platform": subtask.platform,
        "status": subtask.status,
        "progress": subtask.progress,
        "items_crawled": subtask.items_crawled,
        "comments_crawled": subtask.comments_crawled,
        "error_message": subtask.error_message,
        "started_at": subtask.started_at.isoformat() if subtask.started_at else None,
        "completed_at": subtask.completed_at.isoformat() if subtask.completed_at else None,
    }
    # Add label summary for completed subtasks
    try:
        db = _get_db()
        from sqlalchemy import func
        labels = db.session.query(ContentLabel).filter_by(task_id=subtask.task_id).all()
        if labels:
            from ..services.content_labeler import PLATFORM_TABLE_MAP
            content_table = PLATFORM_TABLE_MAP.get(subtask.platform)
            platform_labels = [l for l in labels if l.content_table == content_table]
            if platform_labels:
                result["label_summary"] = {
                    "total": len(platform_labels),
                    "rumor_high": sum(1 for l in platform_labels if (l.rumor_score or 0) >= 60),
                    "bullying": sum(1 for l in platform_labels if l.bullying_level in ("medium", "high")),
                    "sarcastic": sum(1 for l in platform_labels if l.is_sarcastic),
                }
    except Exception:
        pass
    return result


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_db() -> SQLAlchemy:
    """Return the SQLAlchemy db instance bound to the current app."""
    return current_app.extensions["sqlalchemy"]


def _fetch_cookies_map(db) -> dict[str, str]:
    """Fetch active cookies from platform_sessions and convert to {short_name: cookie_string}.

    MediaCrawler expects cookies as a semicolon-separated string like "key1=val1; key2=val2".
    The DB stores them as JSON objects like {"key1": "val1", ...}.
    """
    from sqlalchemy import text
    from ..services.crawl_engine import PLATFORM_NAME_MAP

    try:
        rows = db.session.execute(
            text("SELECT platform, cookies FROM platform_sessions WHERE status = 'active'")
        ).fetchall()
    except Exception:
        return {}

    result = {}
    for platform, cookies_raw in rows:
        if not cookies_raw:
            continue
        # Convert DB platform name (long) to MediaCrawler short name
        short = PLATFORM_NAME_MAP.get(platform, platform)
        if isinstance(cookies_raw, dict):
            cookie_str = "; ".join(f"{k}={v}" for k, v in cookies_raw.items() if v)
        elif isinstance(cookies_raw, str):
            try:
                parsed = json.loads(cookies_raw)
                cookie_str = "; ".join(f"{k}={v}" for k, v in parsed.items() if v)
            except (json.JSONDecodeError, AttributeError):
                cookie_str = cookies_raw
        else:
            continue
        result[short] = cookie_str

    return result


def _try_celery_dispatch(task_id: str) -> bool:
    """Try to dispatch task via Celery. Returns True if dispatch succeeded."""
    try:
        from ..tasks.crawl_task import dispatch_crawl
        dispatch_crawl.delay(task_id)
        return True
    except Exception as e:
        logger.info(f"Celery dispatch failed ({e}), will use sync execution")
        return False


# ---------------------------------------------------------------------------
# Sync execution helpers (fallback when Celery is unavailable)
# ---------------------------------------------------------------------------

def _run_recon_sync(app, task_id: str):
    """Run Phase 1 recon synchronously in a background thread."""
    with app.app_context():
        db = app.extensions["sqlalchemy"]
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if not task:
            return

        task.status = "analyzing"
        task.started_at = datetime.now()
        db.session.commit()

        try:
            platforms = json.loads(task.platforms) if isinstance(task.platforms, str) else task.platforms

            cookies_map = _fetch_cookies_map(db)

            from ..services.recon_agent import ReconAgent
            agent = ReconAgent(cookies_map=cookies_map)
            result = agent.run(
                topic=task.topic,
                agent_type=task.agent_type,
                platforms=platforms,
            )

            task.analysis = json.dumps({
                "analysis": result["analysis"],
                "samples": result["samples"],
                "sampled_content_count": result.get("sampled_content_count", 0),
                "synthesis": result["synthesis"],
            })
            task.keywords = json.dumps(result["keywords"], ensure_ascii=False)
            task.status = "awaiting_keywords"
            task.progress = 0
            db.session.commit()

            logger.info(f"[sync] Recon complete for task {task_id}, {len(result['keywords'])} keywords")

        except Exception as e:
            logger.error(f"[sync] Recon failed for task {task_id}: {e}")
            task.status = "failed"
            task.error_message = f"Phase 1 analysis failed: {e}"
            task.completed_at = datetime.now()
            db.session.commit()


def _run_crawl_sync(app, task_id: str):
    """Run Phase 2 crawl in parallel threads — one per platform."""
    with app.app_context():
        db = app.extensions["sqlalchemy"]
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if not task:
            return

        task.status = "running"
        db.session.commit()

        try:
            platforms = json.loads(task.platforms) if isinstance(task.platforms, str) else task.platforms
            keywords = json.loads(task.keywords) if isinstance(task.keywords, str) else (task.keywords or [])

            cookies_map = _fetch_cookies_map(db)

            for platform in platforms:
                subtask = CrawlSubtask(
                    task_id=task_id,
                    platform=platform,
                    status="pending",
                )
                db.session.add(subtask)
            db.session.commit()

            from ..services.crawl_engine import CrawlEngine, PLATFORM_NAME_MAP

            def _crawl_one_platform(platform: str):
                """Crawl a single platform in its own thread with its own app context."""
                with app.app_context():
                    t_db = app.extensions["sqlalchemy"]
                    t_subtask = t_db.session.query(CrawlSubtask).filter_by(
                        task_id=task_id, platform=platform
                    ).first()
                    if t_subtask:
                        t_subtask.status = "running"
                        t_subtask.started_at = datetime.now()
                        t_db.session.commit()

                    try:
                        short = PLATFORM_NAME_MAP.get(platform, platform)
                        cookie = cookies_map.get(short, "")
                        engine = CrawlEngine()
                        result = engine.crawl_platform(
                            platform=platform,
                            keywords=keywords,
                            login_type="cookie",
                            max_notes=50,
                            cookie_string=cookie,
                        )
                        notes = result.get("notes_count", 0)
                        comments = result.get("comments_count", 0)

                        if t_subtask:
                            if result.get("success"):
                                t_subtask.status = "completed"
                                t_subtask.items_crawled = notes
                                t_subtask.comments_crawled = comments
                            else:
                                t_subtask.status = "failed"
                                t_subtask.error_message = result.get("error", "爬取失败")
                            t_subtask.completed_at = datetime.now()
                    except Exception as e:
                        logger.error(f"[sync] Crawl failed for {platform}: {e}")
                        if t_subtask:
                            t_subtask.status = "failed"
                            t_subtask.error_message = str(e)
                            t_subtask.completed_at = datetime.now()

                    t_db.session.commit()

            # Crawl platforms sequentially to avoid CDP port conflicts
            # (CDP browser instances share debug ports and conflict when parallel)
            for platform in platforms:
                _crawl_one_platform(platform)
                logger.info(f"[sync] Finished crawl for {platform}")

            # Update parent task
            subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()
            completed = sum(1 for s in subtasks if s.status == "completed")
            failed = sum(1 for s in subtasks if s.status == "failed")
            progress = int(sum(s.progress for s in subtasks) / len(subtasks)) if subtasks else 100

            task.progress = progress
            if completed + failed == len(subtasks):
                task.status = "completed"
                task.completed_at = datetime.now()
                if failed > 0:
                    task.error_message = f"部分平台未完成: {failed}个失败"
            db.session.commit()

            logger.info(f"[sync] Parallel crawl complete for task {task_id}: {completed} ok, {failed} failed")

        except Exception as e:
            logger.error(f"[sync] Crawl failed for task {task_id}: {e}")
            task.status = "failed"
            task.error_message = str(e)
            task.completed_at = datetime.now()
            db.session.commit()


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@tasks_bp.route("", methods=["POST"])
def create_task():
    """Create a new crawl task and dispatch Phase 1 recon."""
    data = request.get_json(force=True, silent=True) or {}

    topic = data.get("topic")
    agent_type = data.get("agent_type", "default")
    platforms = data.get("platforms", [])
    config = data.get("config")

    if not topic:
        return jsonify({"success": False, "error": "topic is required"}), 400

    db = _get_db()
    task_id = uuid.uuid4().hex[:16]

    task = CrawlTask(
        task_id=task_id,
        topic=topic,
        agent_type=agent_type,
        platforms=json.dumps(platforms) if not isinstance(platforms, str) else platforms,
        status="pending",
        progress=0,
        config=json.dumps(config) if config is not None and not isinstance(config, str) else config,
    )
    db.session.add(task)
    db.session.commit()

    # Use sync thread directly (Celery solo pool can't handle tasks reliably)
    app = current_app._get_current_object()
    thread = threading.Thread(
        target=_run_recon_sync, args=(app, task_id), daemon=True
    )
    thread.start()
    logger.info(f"[sync] Started recon thread for task {task_id}")

    return jsonify({"success": True, "task_id": task_id}), 201


@tasks_bp.route("", methods=["GET"])
def list_tasks():
    """List crawl tasks (paginated, newest first)."""
    db = _get_db()

    page = request.args.get("page", 1, type=int)
    page_size = request.args.get("page_size", 20, type=int)
    status_filter = request.args.get("status")

    query = db.session.query(CrawlTask).order_by(CrawlTask.created_at.desc())
    if status_filter:
        query = query.filter_by(status=status_filter)

    total = query.count()
    tasks = query.offset((page - 1) * page_size).limit(page_size).all()

    return jsonify({
        "success": True,
        "total": total,
        "page": page,
        "page_size": page_size,
        "tasks": [_serialize_task(t, include_subtasks=True) for t in tasks],
    })


@tasks_bp.route("/<task_id>", methods=["GET"])
def get_task(task_id):
    """Get task detail together with its subtasks."""
    db = _get_db()

    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    if not task:
        return jsonify({"success": False, "error": "Task not found"}), 404

    subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()

    return jsonify({
        "success": True,
        "task": _serialize_task(task),
        "subtasks": [_serialize_subtask(s) for s in subtasks],
    })


@tasks_bp.route("/<task_id>/confirm-keywords", methods=["POST"])
def confirm_keywords(task_id):
    """User confirms/edits keywords, triggering Phase 2 bulk crawl."""
    db = _get_db()

    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    if not task:
        return jsonify({"success": False, "error": "Task not found"}), 404

    if task.status != "awaiting_keywords":
        return jsonify({"success": False, "error": f"Task status is {task.status}, expected awaiting_keywords"}), 400

    data = request.get_json(force=True, silent=True) or {}
    keywords = data.get("keywords")

    if keywords:
        task.keywords = json.dumps(keywords) if not isinstance(keywords, str) else keywords

    task.status = "confirmed_keywords"
    db.session.commit()

    # Use sync parallel threads (Celery solo pool can't do parallel)
    app = current_app._get_current_object()
    thread = threading.Thread(
        target=_run_crawl_sync, args=(app, task_id), daemon=True
    )
    thread.start()
    logger.info(f"[sync] Started parallel crawl thread for task {task_id}")

    return jsonify({"success": True, "task_id": task_id, "status": "confirmed_keywords"})


@tasks_bp.route("/<task_id>/stream", methods=["GET"])
def stream_task(task_id):
    """SSE endpoint for real-time task progress streaming.

    Polls the database every 2 seconds and yields SSE ``data`` events.
    Automatically stops when the task reaches a terminal state
    (``completed`` or ``failed``).
    """

    def generate():
        last_progress = -1
        last_status = None

        while True:
            with current_app.app_context():
                db = _get_db()
                task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
                if not task:
                    yield f"event: error\ndata: {json.dumps({'error': 'Task not found'})}\n\n"
                    break

                subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()

                payload = {
                    "task": _serialize_task(task),
                    "subtasks": [_serialize_subtask(s) for s in subtasks],
                }

            yield f"data: {json.dumps(payload)}\n\n"

            # Stop streaming when the task is in a terminal state
            if task.status in ("completed", "failed", "cancelled", "awaiting_keywords"):
                break

            time.sleep(2)

    return Response(generate(), mimetype="text/event-stream")


@tasks_bp.route("/<task_id>/cancel", methods=["POST"])
def cancel_task(task_id):
    """Cancel a running task by setting its status to failed."""
    db = _get_db()

    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    if not task:
        return jsonify({"success": False, "error": "Task not found"}), 404

    if task.status in ("completed", "failed"):
        return jsonify({"success": False, "error": f"Task already {task.status}"}), 400

    task.status = "failed"
    task.error_message = "用户取消"
    task.completed_at = datetime.now()
    db.session.commit()

    return jsonify({"success": True, "task_id": task_id})


@tasks_bp.route("/<task_id>", methods=["DELETE"])
def delete_task(task_id):
    """Delete a task and all its subtasks."""
    db = _get_db()

    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    if not task:
        return jsonify({"success": False, "error": "Task not found"}), 404

    # Delete labels and subtasks first (foreign-key safety)
    db.session.query(ContentLabel).filter_by(task_id=task_id).delete()
    db.session.query(CrawlSubtask).filter_by(task_id=task_id).delete()
    db.session.delete(task)
    db.session.commit()

    return jsonify({"success": True, "task_id": task_id})
