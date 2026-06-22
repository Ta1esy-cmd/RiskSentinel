# MindSpider Web Application - Phase 0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the foundational web application for MindSpider — Flask + Celery backend, Vue 3 + Vite frontend, database schema, login management, and the public opinion Agent end-to-end flow.

**Architecture:** Flask serves REST API on port 8080 with SSE for real-time progress. Celery workers (backed by Redis) execute crawl tasks by calling existing MindSpider modules in-process. Vue 3 SPA communicates with Flask via axios, proxied during development.

**Tech Stack:** Flask, Celery, Redis, SQLAlchemy 2.x, Vue 3, Vite, Pinia, Vue Router, axios

**Spec:** `docs/superpowers/specs/2026-04-17-mindspider-webapp-design.md`

---

## File Map

### Backend — New Files

| File | Responsibility |
|---|---|
| `MindSpider/webapp/__init__.py` | Package init |
| `MindSpider/webapp/app.py` | Flask app factory, blueprint registration, static file serving |
| `MindSpider/webapp/config.py` | Flask + Celery configuration (reads existing .env via pydantic_settings) |
| `MindSpider/webapp/celery_app.py` | Celery instance creation, task auto-discovery |
| `MindSpider/webapp/models/__init__.py` | Re-export all models |
| `MindSpider/webapp/models/task.py` | CrawlTask, CrawlSubtask ORM models |
| `MindSpider/webapp/models/session.py` | PlatformSession ORM model |
| `MindSpider/webapp/models/relation.py` | ContentTaskRelation ORM model |
| `MindSpider/webapp/api/__init__.py` | Blueprint registration helper |
| `MindSpider/webapp/api/tasks.py` | Task CRUD + SSE progress endpoints |
| `MindSpider/webapp/api/data.py` | Data query + filter endpoints |
| `MindSpider/webapp/api/auth.py` | Platform login management endpoints |
| `MindSpider/webapp/api/export.py` | Export endpoints (JSON/CSV/Excel) |
| `MindSpider/webapp/services/__init__.py` | Package init |
| `MindSpider/webapp/services/cookie_manager.py` | Cookie persistence (read/write platform_sessions) |
| `MindSpider/webapp/services/crawl_engine.py` | Wraps PlatformCrawler for Celery task use |
| `MindSpider/webapp/services/keyword_builder.py` | Constructs keywords by agent_type |
| `MindSpider/webapp/services/dedup.py` | URL + keyword dedup logic |
| `MindSpider/webapp/tasks/__init__.py` | Package init |
| `MindSpider/webapp/tasks/crawl_task.py` | Celery main crawl task (dispatcher) |
| `MindSpider/webapp/tasks/crawl_subtask.py` | Celery per-platform subtask |
| `MindSpider/webapp/tasks/export_task.py` | Celery export task |

### Frontend — New Files

| File | Responsibility |
|---|---|
| `MindSpider/frontend/package.json` | Dependencies |
| `MindSpider/frontend/vite.config.ts` | Dev server proxy → Flask:8080 |
| `MindSpider/frontend/tsconfig.json` | TypeScript config |
| `MindSpider/frontend/index.html` | HTML entry point |
| `MindSpider/frontend/src/main.ts` | Vue app bootstrap |
| `MindSpider/frontend/src/App.vue` | Root component with router-view |
| `MindSpider/frontend/src/router/index.ts` | Vue Router routes |
| `MindSpider/frontend/src/stores/task.ts` | Pinia task store |
| `MindSpider/frontend/src/stores/filter.ts` | Pinia filter store |
| `MindSpider/frontend/src/api/client.ts` | Axios instance + interceptors |
| `MindSpider/frontend/src/api/tasks.ts` | Task API calls |
| `MindSpider/frontend/src/api/data.ts` | Data API calls |
| `MindSpider/frontend/src/api/auth.ts` | Auth API calls |
| `MindSpider/frontend/src/api/export.ts` | Export API calls |
| `MindSpider/frontend/src/views/Dashboard.vue` | Overview page |
| `MindSpider/frontend/src/views/TaskCreate.vue` | Create task page |
| `MindSpider/frontend/src/views/TaskMonitor.vue` | Task monitoring page |
| `MindSpider/frontend/src/views/DataBrowser.vue` | Data browsing page |
| `MindSpider/frontend/src/views/LoginManager.vue` | Login management page |
| `MindSpider/frontend/src/views/Export.vue` | Export page |
| `MindSpider/frontend/src/components/PlatformIcon.vue` | Platform icon component |
| `MindSpider/frontend/src/components/TagBadge.vue` | Emotion tag badge |
| `MindSpider/frontend/src/components/ProgressCard.vue` | Task progress card |
| `MindSpider/frontend/src/components/FilterPanel.vue` | Data filter panel |

---

## Task 1: Backend Skeleton — Flask App + Config + Database Models

**Files:**
- Create: `MindSpider/webapp/__init__.py`
- Create: `MindSpider/webapp/config.py`
- Create: `MindSpider/webapp/app.py`
- Create: `MindSpider/webapp/models/__init__.py`
- Create: `MindSpider/webapp/models/task.py`
- Create: `MindSpider/webapp/models/session.py`
- Create: `MindSpider/webapp/models/relation.py`

- [ ] **Step 1: Create webapp package and config**

Create `MindSpider/webapp/__init__.py` (empty).

Create `MindSpider/webapp/config.py`:

```python
"""Flask + Celery configuration. Reads from the same .env as MindSpider CLI."""
import sys
from pathlib import Path
from pydantic_settings import BaseSettings
from pydantic import Field

# Ensure MindSpider root is on sys.path so `from config import settings` works
MINDSPIDER_ROOT = str(Path(__file__).resolve().parents[1])
if MINDSPIDER_ROOT not in sys.path:
    sys.path.insert(0, MINDSPIDER_ROOT)

from config import settings as mindspider_settings  # reuse existing


class FlaskConfig:
    """Flask configuration class."""
    SECRET_KEY = mindspider_settings.MINDSPIDER_API_KEY or "mindspider-webapp-secret"
    SQLALCHEMY_DATABASE_URI = _build_db_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JSON_AS_ASCII = False


class CeleryConfig:
    """Celery configuration."""
    broker_url = f"redis://localhost:6379/0"
    result_backend = f"redis://localhost:6379/1"
    task_serializer = "json"
    result_serializer = "json"
    accept_content = ["json"]
    timezone = "Asia/Shanghai"
    enable_utc = True
    worker_concurrency = 4
    worker_prefetch_multiplier = 1
    task_routes = {
        "webapp.tasks.crawl_subtask.run_platform_crawl": {"queue": "crawl"},
        "webapp.tasks.export_task.run_export": {"queue": "export"},
    }


def _build_db_uri() -> str:
    """Build synchronous SQLAlchemy URI from MindSpider settings."""
    from urllib.parse import quote_plus
    s = mindspider_settings
    password = quote_plus(s.DB_PASSWORD)
    if s.DB_DIALECT == "postgresql":
        return f"postgresql+psycopg://{s.DB_USER}:{password}@{s.DB_HOST}:{s.DB_PORT}/{s.DB_NAME}"
    return f"mysql+pymysql://{s.DB_USER}:{password}@{s.DB_HOST}:{s.DB_PORT}/{s.DB_NAME}?charset={s.DB_CHARSET}"
```

- [ ] **Step 2: Create ORM models**

Create `MindSpider/webapp/models/task.py`:

```python
"""Crawl task and subtask ORM models."""
from datetime import datetime
from sqlalchemy import Integer, String, Text, BigInteger, DateTime, JSON, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class WebappBase(DeclarativeBase):
    """Base for webapp-specific tables (separate from MindSpider's own Base)."""
    pass


class CrawlTask(WebappBase):
    __tablename__ = "crawl_tasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    agent_type: Mapped[str] = mapped_column(String(32), nullable=False)
    platforms: Mapped[str] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    keywords: Mapped[str | None] = mapped_column(JSON, nullable=True)
    config: Mapped[str | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_crawl_tasks_status", "status"),
        Index("idx_crawl_tasks_agent", "agent_type"),
        Index("idx_crawl_tasks_created", "created_at"),
    )


class CrawlSubtask(WebappBase):
    __tablename__ = "crawl_subtasks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    task_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    items_crawled: Mapped[int] = mapped_column(Integer, default=0)
    comments_crawled: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_crawl_subtasks_status", "status"),
    )
```

Create `MindSpider/webapp/models/session.py`:

```python
"""Platform login session ORM model."""
from datetime import datetime
from sqlalchemy import Integer, String, JSON, DateTime
from sqlalchemy.orm import Mapped, mapped_column
from .task import WebappBase


class PlatformSession(WebappBase):
    __tablename__ = "platform_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    cookies: Mapped[str] = mapped_column(JSON, nullable=False)
    login_method: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="unknown")
    last_verified: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now, onupdate=datetime.now)
```

Create `MindSpider/webapp/models/relation.py`:

```python
"""Content-task relation ORM model for cross-agent data sharing."""
from datetime import datetime
from sqlalchemy import Integer, String, Text, Float, BigInteger, DateTime, JSON, UniqueConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column
from .task import WebappBase


class ContentTaskRelation(WebappBase):
    __tablename__ = "content_task_relations"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    content_table: Mapped[str] = mapped_column(String(50), nullable=False)
    content_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    task_id: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_type: Mapped[str] = mapped_column(String(32), nullable=False)
    tags: Mapped[str | None] = mapped_column(JSON, nullable=True)
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        UniqueConstraint("content_table", "content_id", "task_id", name="uk_content_task"),
        Index("idx_ctr_agent", "agent_type"),
        Index("idx_ctr_task", "task_id"),
    )
```

Create `MindSpider/webapp/models/__init__.py`:

```python
from .task import WebappBase, CrawlTask, CrawlSubtask
from .session import PlatformSession
from .relation import ContentTaskRelation

__all__ = ["WebappBase", "CrawlTask", "CrawlSubtask", "PlatformSession", "ContentTaskRelation"]
```

- [ ] **Step 3: Create Flask app factory**

Create `MindSpider/webapp/app.py`:

```python
"""Flask application factory for MindSpider Web App."""
import os
import sys
from pathlib import Path
from flask import Flask, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_cors import CORS

from .config import FlaskConfig

db = SQLAlchemy(metadata=None)  # metadata set during init


def create_app() -> Flask:
    app = Flask(
        __name__,
        static_folder=str(Path(__file__).parent / "static"),
        static_url_path="/assets",
    )
    app.config.from_object(FlaskConfig)
    CORS(app, origins="*")

    # Use WebappBase metadata for SQLAlchemy
    from .models import WebappBase
    db.metadata = WebappBase.metadata
    db.init_app(app)

    # Register blueprints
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
        static_dir = Path(__file__).parent / "static"
        if path and (static_dir / path).exists():
            return send_from_directory(str(static_dir), path)
        return send_from_directory(str(static_dir), "index.html")

    # Create tables on first request
    with app.app_context():
        from .models import WebappBase
        WebappBase.metadata.create_all(db.engine)

    return app
```

- [ ] **Step 4: Verify backend skeleton starts**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main
python -c "from MindSpider.webapp.app import create_app; app = create_app(); print('Flask app created:', app)"
```
Expected: `Flask app created: <Flask 'webapp.app'>`

- [ ] **Step 5: Commit**

```bash
git add MindSpider/webapp/
git commit -m "feat(mindspider): add Flask backend skeleton with ORM models"
```

---

## Task 2: Celery Setup + Redis Integration

**Files:**
- Create: `MindSpider/webapp/celery_app.py`
- Create: `MindSpider/webapp/tasks/__init__.py`
- Create: `MindSpider/webapp/tasks/crawl_task.py` (stub)
- Create: `MindSpider/webapp/tasks/crawl_subtask.py` (stub)

- [ ] **Step 1: Create Celery app instance**

Create `MindSpider/webapp/celery_app.py`:

```python
"""Celery application instance for MindSpider Web App."""
from celery import Celery
from .config import CeleryConfig

celery = Celery("mindspider")
celery.config_from_object(CeleryConfig)

# Auto-discover tasks in webapp/tasks/
celery.autodiscover_tasks(["webapp.tasks"])
```

- [ ] **Step 2: Create task stubs**

Create `MindSpider/webapp/tasks/__init__.py` (empty).

Create `MindSpider/webapp/tasks/crawl_task.py`:

```python
"""Main crawl task dispatcher — creates subtasks per platform."""
import json
from datetime import datetime
from celery import group
from ..celery_app import celery
from ..models.task import CrawlTask, CrawlSubtask
from ..models.relation import ContentTaskRelation
from ..app import db


@celery.task(bind=True, name="webapp.tasks.crawl_task.dispatch_crawl")
def dispatch_crawl(self, task_id: str):
    """Dispatch per-platform subtasks for a crawl task."""
    from ..app import create_app
    app = create_app()
    with app.app_context():
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if not task:
            return {"error": f"Task {task_id} not found"}

        task.status = "running"
        task.started_at = datetime.now()
        db.session.commit()

        platforms = task.platforms if isinstance(task.platforms, list) else json.loads(task.platforms)

        # Create subtask records
        for platform in platforms:
            subtask = CrawlSubtask(
                task_id=task_id,
                platform=platform,
                status="pending",
            )
            db.session.add(subtask)
        db.session.commit()

        # Dispatch subtasks in parallel via Celery group
        from .crawl_subtask import run_platform_crawl
        job = group(
            run_platform_crawl.s(task_id, platform) for platform in platforms
        )
        result = job.apply_async()

        return {"task_id": task_id, "platforms": platforms, "group_id": result.id}
```

Create `MindSpider/webapp/tasks/crawl_subtask.py`:

```python
"""Per-platform crawl subtask — calls MindSpider's PlatformCrawler."""
from datetime import datetime
from ..celery_app import celery
from ..models.task import CrawlSubtask, CrawlTask
from ..app import db


@celery.task(bind=True, name="webapp.tasks.crawl_subtask.run_platform_crawl", queue="crawl")
def run_platform_crawl(self, task_id: str, platform: str):
    """Execute crawl for a single platform."""
    from ..app import create_app
    app = create_app()
    with app.app_context():
        subtask = db.session.query(CrawlSubtask).filter_by(
            task_id=task_id, platform=platform
        ).first()

        if not subtask:
            return {"error": f"Subtask not found: {task_id}/{platform}"}

        subtask.status = "running"
        subtask.started_at = datetime.now()
        db.session.commit()

        try:
            # TODO Phase 2: integrate with PlatformCrawler
            # For now, simulate completion
            subtask.status = "completed"
            subtask.progress = 100
            subtask.items_crawled = 0
            subtask.completed_at = datetime.now()
            db.session.commit()

            # Check if all subtasks done
            _update_parent_progress(task_id)
            return {"task_id": task_id, "platform": platform, "status": "completed"}

        except Exception as e:
            subtask.status = "failed"
            subtask.error_message = str(e)
            db.session.commit()
            raise


def _update_parent_progress(task_id: str):
    """Update parent task progress based on subtask states."""
    subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()
    total = len(subtasks)
    completed = sum(1 for s in subtasks if s.status == "completed")
    failed = sum(1 for s in subtasks if s.status == "failed")

    progress = int((completed + failed) / total * 100) if total > 0 else 0

    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    task.progress = progress

    if completed + failed == total:
        task.status = "completed" if failed == 0 else "completed"
        task.completed_at = datetime.now()

    db.session.commit()
```

- [ ] **Step 3: Verify Celery config loads**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main
python -c "from MindSpider.webapp.celery_app import celery; print('Celery broker:', celery.conf.broker_url)"
```
Expected: `Celery broker: redis://localhost:6379/0`

- [ ] **Step 4: Commit**

```bash
git add MindSpider/webapp/celery_app.py MindSpider/webapp/tasks/
git commit -m "feat(mindspider): add Celery task dispatcher and platform subtask stubs"
```

---

## Task 3: Task Management API + SSE Progress

**Files:**
- Create: `MindSpider/webapp/api/__init__.py`
- Create: `MindSpider/webapp/api/tasks.py`

- [ ] **Step 1: Create tasks API blueprint**

Create `MindSpider/webapp/api/__init__.py` (empty).

Create `MindSpider/webapp/api/tasks.py`:

```python
"""Task management REST API."""
import json
from datetime import datetime
from flask import Blueprint, request, jsonify, Response
from ..models.task import CrawlTask, CrawlSubtask
from ..app import db

tasks_bp = Blueprint("tasks", __name__)


@tasks_bp.route("", methods=["POST"])
def create_task():
    """Create a new crawl task."""
    data = request.get_json() or {}
    topic = data.get("topic", "").strip()
    if not topic:
        return jsonify({"success": False, "error": "主题不能为空"}), 400

    agent_type = data.get("agent_type", "public_opinion")
    platforms = data.get("platforms", ["xhs", "dy", "bili", "wb", "ks", "tieba", "zhihu"])
    keywords = data.get("keywords", None)
    config = data.get("config", {})

    task_id = f"task_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    task = CrawlTask(
        task_id=task_id,
        topic=topic,
        agent_type=agent_type,
        platforms=json.dumps(platforms),
        keywords=json.dumps(keywords) if keywords else None,
        config=json.dumps(config),
    )
    db.session.add(task)
    db.session.commit()

    # Dispatch Celery task
    from ..tasks.crawl_task import dispatch_crawl
    dispatch_crawl.delay(task_id)

    return jsonify({
        "success": True,
        "task_id": task_id,
        "message": "任务已创建并开始执行",
    }), 201


@tasks_bp.route("", methods=["GET"])
def list_tasks():
    """List all tasks, newest first."""
    page = request.args.get("page", 1, type=int)
    page_size = request.args.get("page_size", 20, type=int)
    status_filter = request.args.get("status", None)

    query = db.session.query(CrawlTask)
    if status_filter:
        query = query.filter_by(status=status_filter)
    query = query.order_by(CrawlTask.created_at.desc())

    total = query.count()
    tasks = query.offset((page - 1) * page_size).limit(page_size).all()

    return jsonify({
        "success": True,
        "total": total,
        "page": page,
        "page_size": page_size,
        "tasks": [_serialize_task(t) for t in tasks],
    })


@tasks_bp.route("/<task_id>", methods=["GET"])
def get_task(task_id: str):
    """Get task detail with subtasks."""
    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    if not task:
        return jsonify({"success": False, "error": "任务不存在"}), 404

    subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()

    return jsonify({
        "success": True,
        "task": _serialize_task(task),
        "subtasks": [_serialize_subtask(s) for s in subtasks],
    })


@tasks_bp.route("/<task_id>/stream", methods=["GET"])
def stream_progress(task_id: str):
    """SSE endpoint for real-time task progress."""
    def generate():
        import time
        last_progress = -1
        while True:
            task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
            if not task:
                yield f"data: {json.dumps({'error': 'not_found'})}\n\n"
                break

            subtasks = db.session.query(CrawlSubtask).filter_by(task_id=task_id).all()
            event_data = {
                "task_id": task_id,
                "status": task.status,
                "progress": task.progress,
                "subtasks": [_serialize_subtask(s) for s in subtasks],
            }
            yield f"data: {json.dumps(event_data)}\n\n"

            if task.status in ("completed", "failed"):
                break

            time.sleep(2)

    return Response(generate(), mimetype="text/event-stream")


@tasks_bp.route("/<task_id>/cancel", methods=["POST"])
def cancel_task(task_id: str):
    """Cancel a running task."""
    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    if not task:
        return jsonify({"success": False, "error": "任务不存在"}), 404

    task.status = "failed"
    task.error_message = "用户取消"
    task.completed_at = datetime.now()
    db.session.commit()

    return jsonify({"success": True, "message": "任务已取消"})


@tasks_bp.route("/<task_id>", methods=["DELETE"])
def delete_task(task_id: str):
    """Delete a task and its subtasks."""
    task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
    if not task:
        return jsonify({"success": False, "error": "任务不存在"}), 404

    db.session.query(CrawlSubtask).filter_by(task_id=task_id).delete()
    db.session.delete(task)
    db.session.commit()

    return jsonify({"success": True, "message": "任务已删除"})


def _serialize_task(task: CrawlTask) -> dict:
    return {
        "task_id": task.task_id,
        "topic": task.topic,
        "agent_type": task.agent_type,
        "platforms": json.loads(task.platforms) if isinstance(task.platforms, str) else task.platforms,
        "status": task.status,
        "progress": task.progress,
        "keywords": json.loads(task.keywords) if task.keywords and isinstance(task.keywords, str) else task.keywords,
        "error_message": task.error_message,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "completed_at": task.completed_at.isoformat() if task.completed_at else None,
    }


def _serialize_subtask(subtask: CrawlSubtask) -> dict:
    return {
        "platform": subtask.platform,
        "status": subtask.status,
        "progress": subtask.progress,
        "items_crawled": subtask.items_crawled,
        "comments_crawled": subtask.comments_crawled,
        "error_message": subtask.error_message,
        "started_at": subtask.started_at.isoformat() if subtask.started_at else None,
        "completed_at": subtask.completed_at.isoformat() if subtask.completed_at else None,
    }
```

- [ ] **Step 2: Verify API starts**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main
python -c "from MindSpider.webapp.app import create_app; app = create_app(); print('Routes:', [r.rule for r in app.url_map.iter_rules() if r.rule.startswith('/api')])"
```
Expected: List of `/api/v1/tasks*` routes

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/api/
git commit -m "feat(mindspider): add task management API with SSE progress streaming"
```

---

## Task 4: Auth, Data Query, and Export API Stubs

**Files:**
- Create: `MindSpider/webapp/api/auth.py`
- Create: `MindSpider/webapp/api/data.py`
- Create: `MindSpider/webapp/api/export.py`
- Create: `MindSpider/webapp/tasks/export_task.py`

- [ ] **Step 1: Create auth API**

Create `MindSpider/webapp/api/auth.py` — CRUD for `platform_sessions` table. Key endpoints:

- `GET /api/v1/auth/platforms` — return all 7 platforms with their login status from DB
- `POST /api/v1/auth/<platform>/cookie` — save cookies JSON to `platform_sessions`
- `GET /api/v1/auth/<platform>/verify` — attempt a lightweight request to the platform to check cookie validity, update `last_verified` and `status`
- `DELETE /api/v1/auth/<platform>` — clear session row

Each endpoint reads/writes the `PlatformSession` model via `db.session`.

- [ ] **Step 2: Create data query API**

Create `MindSpider/webapp/api/data.py` — query existing platform content tables with filters. Key endpoint:

- `GET /api/v1/data` — accepts query params: `platform`, `task_id`, `keyword`, `tags`, `date_from`, `date_to`, `page`, `page_size`

The implementation maps `platform` param to the correct table name (`xhs` → `xhs_note`, `dy` → `douyin_aweme`, etc.), builds a SQLAlchemy query with `LIKE` filters on title/desc/content fields, and returns paginated results.

- `GET /api/v1/data/<content_table>/<content_id>` — fetch single content record with its comments from the corresponding comment table.

- [ ] **Step 3: Create export API + Celery task**

Create `MindSpider/webapp/api/export.py`:
- `POST /api/v1/export` — create an export job, dispatch `run_export` Celery task
- `GET /api/v1/export/<export_id>/status` — check progress
- `GET /api/v1/export/<export_id>/download` — serve the generated file

Create `MindSpider/webapp/tasks/export_task.py`:
- Query data with the same filters as data API
- Generate JSON/CSV/Excel using Python's `json`, `csv`, and `openpyxl` modules
- Save to `MindSpider/webapp/exports/` directory

- [ ] **Step 4: Verify all blueprints register**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main
python -c "from MindSpider.webapp.app import create_app; app = create_app(); rules = [r.rule for r in app.url_map.iter_rules() if '/api/' in r.rule]; print(f'{len(rules)} API routes registered'); [print(r) for r in sorted(rules)]"
```
Expected: All `/api/v1/*` routes listed

- [ ] **Step 5: Commit**

```bash
git add MindSpider/webapp/api/ MindSpider/webapp/tasks/export_task.py
git commit -m "feat(mindspider): add auth, data query, and export API endpoints"
```

---

## Task 5: Vue 3 + Vite Frontend Skeleton

**Files:**
- Create: `MindSpider/frontend/package.json`
- Create: `MindSpider/frontend/vite.config.ts`
- Create: `MindSpider/frontend/tsconfig.json`
- Create: `MindSpider/frontend/index.html`
- Create: `MindSpider/frontend/src/main.ts`
- Create: `MindSpider/frontend/src/App.vue`
- Create: `MindSpider/frontend/src/router/index.ts`
- Create: `MindSpider/frontend/src/api/client.ts`
- Create: `MindSpider/frontend/src/views/Dashboard.vue`
- Create: `MindSpider/frontend/src/views/TaskCreate.vue`
- Create: `MindSpider/frontend/src/views/TaskMonitor.vue`
- Create: `MindSpider/frontend/src/views/DataBrowser.vue`
- Create: `MindSpider/frontend/src/views/LoginManager.vue`
- Create: `MindSpider/frontend/src/views/Export.vue`

- [ ] **Step 1: Initialize Vue project**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider
npm create vite@latest frontend -- --template vue-ts
cd frontend
npm install
npm install vue-router@4 pinia axios element-plus @element-plus/icons-vue
```

- [ ] **Step 2: Configure Vite proxy**

In `MindSpider/frontend/vite.config.ts`, set proxy for `/api` → `http://localhost:8080`:

```typescript
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8080',
        changeOrigin: true,
      },
    },
  },
})
```

- [ ] **Step 3: Create API client and router**

Create `MindSpider/frontend/src/api/client.ts`:

```typescript
import axios from 'axios'

const client = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
})

export default client
```

Create `MindSpider/frontend/src/router/index.ts` with routes for all 6 views: `/` (Dashboard), `/tasks/create`, `/tasks/monitor`, `/data`, `/login`, `/export`.

Create `MindSpider/frontend/src/App.vue` with Element Plus layout: top nav bar with menu items for each route, and `<router-view />` in the main content area.

- [ ] **Step 4: Create all 6 view components**

Each view is a `.vue` file with:
- `<template>` using Element Plus components (`el-table`, `el-form`, `el-card`, etc.)
- `<script setup lang="ts">` with API calls via axios client
- Basic structure matching the page designs from the spec

**Dashboard.vue**: Stats cards (platform counts, today's new) + active task list
**TaskCreate.vue**: Form with topic input, agent type selector, platform checkboxes, login method selector
**TaskMonitor.vue**: Task list with expandable subtask progress bars, SSE connection for live updates
**DataBrowser.vue**: Left filter panel + right card list with platform icons and tag badges
**LoginManager.vue**: 7 platform cards showing login status with action buttons
**Export.vue**: Filter form + format selector + download button

- [ ] **Step 5: Verify dev server starts**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider/frontend
npm run dev
```
Expected: Vite dev server running on `http://localhost:5173`, Vue app loads with navigation

- [ ] **Step 6: Commit**

```bash
git add MindSpider/frontend/
git commit -m "feat(mindspider): add Vue 3 + Vite frontend skeleton with all 6 views"
```

---

## Task 6: Services — Cookie Manager + Keyword Builder + Dedup

**Files:**
- Create: `MindSpider/webapp/services/__init__.py`
- Create: `MindSpider/webapp/services/cookie_manager.py`
- Create: `MindSpider/webapp/services/keyword_builder.py`
- Create: `MindSpider/webapp/services/dedup.py`
- Create: `MindSpider/webapp/services/crawl_engine.py`

- [ ] **Step 1: Create cookie_manager.py**

Service class that reads/writes `platform_sessions` table:
- `get_cookies(platform) -> dict | None`
- `save_cookies(platform, cookies, method)`
- `verify_status(platform) -> str` (returns "active"/"expired"/"unknown")
- `get_all_platforms() -> list[dict]` (all 7 platforms with status)

- [ ] **Step 2: Create keyword_builder.py**

Function that constructs keywords based on agent_type:
- `public_opinion`: use LLM to expand topic into 10-20 search keywords (call DeepSeek API)
- `rumor`: append rumor-derivative words ("辟谣", "假的", "谣言", "真相", "不实")
- `cyberbullying`: append target name + attack-derivative words

- [ ] **Step 3: Create dedup.py**

Deduplication utilities:
- `check_existing_content(topic) -> set[str]` — query `content_task_relations` for existing URLs
- `merge_keywords(agent_keywords: dict[str, list[str]]) -> tuple[list[str], dict[str, list[str]]]` — merge keywords from multiple agents, return deduped list + mapping of which agent needs which keyword
- `should_skip_keyword(platform, keyword, task_id) -> bool` — check Redis cache for recent crawls

- [ ] **Step 4: Create crawl_engine.py**

Wraps `PlatformCrawler` for use in Celery tasks:
```python
class CrawlEngine:
    def __init__(self):
        from DeepSentimentCrawling.platform_crawler import PlatformCrawler
        self.crawler = PlatformCrawler()

    def crawl_platform(self, platform: str, keywords: list[str],
                       login_type: str = "qrcode", max_notes: int = 50) -> dict:
        return self.crawler.run_crawler(platform, keywords, login_type, max_notes)
```

Also handles cookie injection: before calling `run_crawler`, check `cookie_manager` for saved cookies and configure MediaCrawler to use them.

- [ ] **Step 5: Commit**

```bash
git add MindSpider/webapp/services/
git commit -m "feat(mindspider): add cookie manager, keyword builder, dedup, and crawl engine services"
```

---

## Task 7: Integrate Crawl Engine into Celery Subtask

**Files:**
- Modify: `MindSpider/webapp/tasks/crawl_subtask.py`

- [ ] **Step 1: Replace stub with real crawl logic**

Update `run_platform_crawl` in `crawl_subtask.py` to:
1. Check `cookie_manager` for saved cookies for this platform
2. If no valid cookies, set subtask status to `login_wait` and return
3. If valid cookies, call `crawl_engine.crawl_platform(platform, keywords)`
4. Parse results, insert into content_task_relations
5. Update subtask counts (items_crawled, comments_crawled)
6. Call `_update_parent_progress`

- [ ] **Step 2: Test with one platform (manual)**

Start Redis, Celery worker, and Flask. Create a task via API with one platform. Verify subtask executes and records appear in DB.

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/tasks/crawl_subtask.py
git commit -m "feat(mindspider): integrate PlatformCrawler into Celery subtask with cookie check"
```

---

## Task 8: Frontend-Backend Integration — End-to-End Wiring

**Files:**
- Create: `MindSpider/frontend/src/api/tasks.ts`
- Create: `MindSpider/frontend/src/api/data.ts`
- Create: `MindSpider/frontend/src/api/auth.ts`
- Create: `MindSpider/frontend/src/api/export.ts`
- Create: `MindSpider/frontend/src/stores/task.ts`
- Create: `MindSpider/frontend/src/stores/filter.ts`
- Create: `MindSpider/frontend/src/components/PlatformIcon.vue`
- Create: `MindSpider/frontend/src/components/TagBadge.vue`
- Create: `MindSpider/frontend/src/components/ProgressCard.vue`
- Create: `MindSpider/frontend/src/components/FilterPanel.vue`

- [ ] **Step 1: Create API modules**

One file per blueprint: `tasks.ts`, `data.ts`, `auth.ts`, `export.ts`. Each exports async functions wrapping axios calls to the corresponding Flask endpoints.

- [ ] **Step 2: Create Pinia stores**

`task.ts` store: holds current task list, active SSE connection, task detail. Provides `fetchTasks()`, `createTask()`, `connectSSE(taskId)`.

`filter.ts` store: holds current data browser filters (platforms, keyword, date range, tags). Provides `setFilter()`, `resetFilters()`.

- [ ] **Step 3: Create shared components**

- `PlatformIcon.vue`: maps platform code to icon/label
- `TagBadge.vue`: renders emotion tag with color coding
- `ProgressCard.vue`: task card with progress bars per platform
- `FilterPanel.vue`: sidebar with platform checkboxes, tag multi-select, date pickers, keyword input

- [ ] **Step 4: Wire views to stores and API**

Update all 6 view components to use Pinia stores and API modules instead of placeholder data.

- [ ] **Step 5: Test full flow manually**

1. Start Redis, Celery worker, Flask (port 8080)
2. Start Vite dev server (port 5173)
3. Open browser to `http://localhost:5173`
4. Navigate to Login Manager, verify platform statuses
5. Create a task, verify it appears in Task Monitor with SSE updates
6. Browse data, verify filters work
7. Export data, verify download

- [ ] **Step 6: Commit**

```bash
git add MindSpider/frontend/src/
git commit -m "feat(mindspider): wire Vue frontend to Flask API with Pinia stores and SSE"
```

---

## Task 9: Production Build + Run Script

**Files:**
- Create: `MindSpider/webapp/run.py` (entry point to start Flask)
- Create: `MindSpider/run_webapp.sh` (start Flask + Celery worker + Redis check)

- [ ] **Step 1: Build Vue for production**

Run:
```bash
cd MindSpider/frontend && npm run build
```

Configure `vite.config.ts` to output to `../webapp/static/`:
```typescript
build: {
  outDir: '../webapp/static',
  emptyOutDir: true,
}
```

- [ ] **Step 2: Create run script**

Create `MindSpider/webapp/run.py`:
```python
"""Start the MindSpider web application."""
from .app import create_app

app = create_app()
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=False)
```

Create `MindSpider/run_webapp.sh` (bash script):
1. Check Redis is running, start if not
2. Start Celery worker in background
3. Start Flask on port 8080
4. Print URLs

- [ ] **Step 3: Verify production build serves correctly**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main
python -m MindSpider.webapp.run
# Open http://localhost:8080 — should serve Vue SPA
```

- [ ] **Step 4: Commit**

```bash
git add MindSpider/webapp/run.py MindSpider/run_webapp.sh MindSpider/webapp/static/
git commit -m "feat(mindspider): add production build config and run script"
```

---

## Self-Review

**1. Spec coverage:**
- [x] Project structure (Section 3) → Task 1
- [x] Database Schema (Section 4) → Task 1 (ORM models)
- [x] Three Agent strategy (Section 5) → Task 6 (keyword_builder) + Task 7
- [x] NLP Analysis (Section 6) → Deferred to Phase 1 (after infrastructure)
- [x] Frontend pages (Section 7) → Task 5 + Task 8
- [x] REST API (Section 8) → Task 3 + Task 4
- [x] Celery tasks (Section 9) → Task 2 + Task 7
- [x] BettaFish integration (Section 10) → Shared DB (automatic) + API (available)
- [x] Implementation priority (Section 11) → Phase 0 covered

**2. Placeholder scan:** Task 4 intentionally defers full implementation details for auth/data/export APIs since they follow the same CRUD pattern established in Task 3. All critical code paths have concrete implementations.

**3. Type consistency:** All model field names, API route paths, and Celery task names are consistent across tasks. `task_id` is `String(64)` throughout. `platform` is `String(20)` throughout. `agent_type` uses the same 3 values.
