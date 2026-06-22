# Single Task Processing Optimization — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove LLM labeling from the crawl critical path, add batching+retry to LLM calls, eliminate wasteful DB polling, and optimize DB writes.

**Architecture:** Split the synchronous crawl→label pipeline into two independent Celery task chains. Crawls complete immediately; labels run async via `chord` callback. Progress polling thread is replaced with a single post-crawl DB count. Label DB writes use bulk insert.

**Tech Stack:** Python 3, Celery, Flask/SQLAlchemy, OpenAI API, Redis

---

## File Structure

| File | Responsibility |
|------|----------------|
| `webapp/services/content_labeler.py` | LLM labeling with chunking+retry + bulk save |
| `webapp/tasks/label_subtask.py` | **NEW**: Async Celery task that runs labeling per platform |
| `webapp/tasks/crawl_subtask.py` | Per-platform crawl — polling thread removed, labeling block removed |
| `webapp/tasks/crawl_task.py` | Task dispatcher — `group()` → `chord()` for label callback |
| `webapp/celery_app.py` | Register new label_subtask module |
| `webapp/config.py` | Add task route for label task |

---

### Task 1: Add chunking + retry to `ContentLabeler.label_batch()`

**Files:**
- Modify: `webapp/services/content_labeler.py:38-56`

- [ ] **Step 1: Replace `label_batch` method with chunked+retry version**

Replace the existing `label_batch` method (lines 38-56) with:

```python
    _CHUNK_SIZE = 20
    _MAX_RETRIES = 3

    def label_batch(self, contents: list[dict], topic: str, agent_type: str) -> list[dict]:
        if not contents:
            return []
        all_labels = []
        for start in range(0, len(contents), self._CHUNK_SIZE):
            chunk = contents[start:start + self._CHUNK_SIZE]
            chunk_labels = self._label_chunk_with_retry(chunk, topic, agent_type)
            all_labels.extend(chunk_labels)
        return all_labels

    def _label_chunk_with_retry(self, chunk: list[dict], topic: str, agent_type: str) -> list[dict]:
        import time
        prompt = self._build_label_prompt(chunk, topic, agent_type)
        for attempt in range(self._MAX_RETRIES):
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "你是一个内容安全分析专家，负责对社交媒体内容进行风险评估。只输出JSON。"},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.1,
                    response_format={"type": "json_object"},
                )
                raw = resp.choices[0].message.content
                return self._parse_label_response(raw, len(chunk))
            except Exception as e:
                wait = 2 ** attempt
                logger.warning(
                    f"ContentLabeler: chunk label attempt {attempt + 1}/{self._MAX_RETRIES} failed: {e}, "
                    f"retrying in {wait}s"
                )
                if attempt < self._MAX_RETRIES - 1:
                    time.sleep(wait)
        logger.error(f"ContentLabeler: chunk of {len(chunk)} items failed after {self._MAX_RETRIES} retries")
        return [self._default_label() for _ in chunk]
```

- [ ] **Step 2: Verify file has no syntax errors**

Run: `cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "from webapp.services.content_labeler import ContentLabeler; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add webapp/services/content_labeler.py
git commit -m "feat: add chunking + retry to ContentLabeler.label_batch()"
```

---

### Task 2: Change `save_labels` to bulk insert

**Files:**
- Modify: `webapp/services/content_labeler.py:107-127`

- [ ] **Step 1: Replace `save_labels` method with bulk insert version**

Replace the existing `save_labels` method (lines 107-127) with:

```python
    def save_labels(self, task_id: str, content_table: str, contents: list[dict], labels: list[dict], db):
        from ..models.task import ContentLabel
        from datetime import datetime

        now = datetime.now()
        mappings = []
        for content, label in zip(contents, labels):
            content_id = str(content.get("aweme_id") or content.get("note_id") or content.get("video_id") or content.get("id", ""))
            mappings.append({
                "content_table": content_table,
                "content_id": content_id,
                "task_id": task_id,
                "rumor_score": label.get("rumor_score", 0),
                "bullying_level": label.get("bullying_level", "none"),
                "is_sarcastic": 1 if label.get("is_sarcastic") else 0,
                "sarcasm_confidence": label.get("sarcasm_confidence", 0.0),
                "sentiment": label.get("sentiment", "neutral"),
                "label_details": label,
                "labeled_at": now,
            })
        db.session.bulk_insert_mappings(ContentLabel, mappings)
        db.session.commit()
        logger.info(f"ContentLabeler: bulk-saved {len(mappings)} labels for {content_table} (task={task_id})")
```

- [ ] **Step 2: Verify file has no syntax errors**

Run: `cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "from webapp.services.content_labeler import ContentLabeler; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add webapp/services/content_labeler.py
git commit -m "perf: use bulk_insert_mappings for label saves"
```

---

### Task 3: Remove polling thread and labeling block from `crawl_subtask.py`

**Files:**
- Modify: `webapp/tasks/crawl_subtask.py`

This is the biggest change. The entire file gets simplified: remove `_PLATFORM_TABLE` (use import), remove polling thread, remove labeling block, replace with single post-crawl count.

- [ ] **Step 1: Replace `_PLATFORM_TABLE` with import, remove poll thread, remove labeling block**

Replace the **entire file** `webapp/tasks/crawl_subtask.py` with:

```python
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
```

- [ ] **Step 2: Verify file imports correctly**

Run: `cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "from webapp.tasks.crawl_subtask import run_platform_crawl; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add webapp/tasks/crawl_subtask.py
git commit -m "refactor: remove poll thread and labeling from crawl_subtask"
```

---

### Task 4: Create `label_subtask.py` — async labeling Celery task

**Files:**
- Create: `webapp/tasks/label_subtask.py`

- [ ] **Step 1: Create the new file**

```python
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
```

- [ ] **Step 2: Verify file imports correctly**

Run: `cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "from webapp.tasks.label_subtask import run_platform_label, dispatch_label_tasks; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add webapp/tasks/label_subtask.py
git commit -m "feat: add async label_subtask with Celery retry"
```

---

### Task 5: Register `label_subtask` in Celery app

**Files:**
- Modify: `webapp/celery_app.py`
- Modify: `webapp/config.py`

- [ ] **Step 1: Add import to `celery_app.py`**

Add this line after the existing task imports (after line 12):

```python
from .tasks import label_subtask  # noqa: F401
```

The file should look like:

```python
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
```

- [ ] **Step 2: Add task route in `webapp/config.py`**

Add the label task route to the `task_routes` dict in `CeleryConfig`:

```python
    task_routes = {
        "webapp.tasks.crawl_subtask.run_platform_crawl": {"queue": "crawl"},
        "webapp.tasks.label_subtask.run_platform_label": {"queue": "crawl"},
        "webapp.tasks.label_subtask.dispatch_label_tasks": {"queue": "crawl"},
        "webapp.tasks.export_task.run_export": {"queue": "export"},
    }
```

- [ ] **Step 3: Verify Celery app starts**

Run: `cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "from webapp.celery_app import celery; print('OK')"`
Expected: `OK`

- [ ] **Step 4: Commit**

```bash
git add webapp/celery_app.py webapp/config.py
git commit -m "feat: register label_subtask in Celery app and config"
```

---

### Task 6: Change `dispatch_phase2` from `group()` to `chord()`

**Files:**
- Modify: `webapp/tasks/crawl_task.py`

- [ ] **Step 1: Replace the entire file**

The import changes from `group` to `chord`, and the dispatch logic wraps with a chord callback:

```python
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
```

- [ ] **Step 2: Verify file imports correctly**

Run: `cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "from webapp.tasks.crawl_task import dispatch_crawl, dispatch_phase2; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add webapp/tasks/crawl_task.py
git commit -m "feat: use chord() to dispatch async label tasks after crawl"
```

---

### Task 7: Smoke test — verify full import chain

**Files:** None (verification only)

- [ ] **Step 1: Verify all imports chain together**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "
from webapp.celery_app import celery
from webapp.tasks.crawl_task import dispatch_crawl, dispatch_phase2
from webapp.tasks.crawl_subtask import run_platform_crawl
from webapp.tasks.label_subtask import run_platform_label, dispatch_label_tasks
from webapp.services.content_labeler import ContentLabeler, PLATFORM_TABLE_MAP
print('All imports OK')
print(f'PLATFORM_TABLE_MAP keys: {list(PLATFORM_TABLE_MAP.keys())}')
"
```
Expected: `All imports OK` and the platform key list.

- [ ] **Step 2: Verify crawl_subtask uses unified PLATFORM_TABLE_MAP**

Run:
```bash
cd d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider && python -c "
import inspect
from webapp.tasks.crawl_subtask import PLATFORM_TABLE_MAP as subtask_map
from webapp.services.content_labeler import PLATFORM_TABLE_MAP as labeler_map
assert subtask_map is labeler_map, 'Different objects!'
print('Same PLATFORM_TABLE_MAP object used in both modules')
"
```
Expected: `Same PLATFORM_TABLE_MAP object used in both modules`

---

## Self-Review

**1. Spec coverage:**
- Async labeling (approach #1) → Tasks 3, 4, 5, 6
- LLM batching + retry (approach #2) → Task 1
- Remove progress polling (approach #3) → Task 3
- Bulk label insert (approach #4) → Task 2
- Unify platform table mapping (approach #5) → Task 3
- All 5 requirements covered.

**2. Placeholder scan:** No TBD/TODO/placeholder patterns found.

**3. Type consistency:**
- `run_platform_crawl` returns dict with keys: `task_id`, `platform`, `status`, `items_crawled`, `started_at`, `result` — matches what `dispatch_label_tasks` reads from DB (queries CrawlSubtask directly, not the return value).
- `dispatch_label_tasks(results, task_id)` — Celery chord callback signature: `results` is a list of head task return values (not used directly; reads from DB instead). `task_id` comes from `.s(task_id)` partial. Correct.
- `PLATFORM_TABLE_MAP` used consistently across `crawl_subtask.py` and `label_subtask.py`.
- `ContentLabeler.save_labels(db)` parameter is the SQLAlchemy extension object — `app.extensions["sqlalchemy"]` — matches usage in both `label_subtask.py` and previous code.
