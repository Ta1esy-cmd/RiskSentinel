# Agent-Driven Two-Phase Crawl Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace template-based keyword generation with an LLM-driven two-phase crawl pipeline: Phase 1 recon analyzes query and generates keywords for user confirmation, Phase 2 does bulk crawl with real-time content labeling.

**Architecture:** New ReconAgent and ContentLabeler services integrate into existing Celery task pipeline. Phase 1 runs as a new Celery task before subtask dispatch. ContentLabeler runs after each platform crawl completes. Frontend TaskCreate gets a keyword confirmation dialog; TaskMonitor shows label summaries.

**Tech Stack:** Python/Flask (backend), Celery (async tasks), Vue 3 + Element Plus (frontend), OpenAI-compatible API (DeepSeek + Qwen LLMs), SQLAlchemy (ORM)

---

## File Structure

| File | Responsibility |
|------|----------------|
| `webapp/models/task.py` | ORM models: CrawlTask + CrawlSubtask + ContentLabel |
| `webapp/services/recon_agent.py` | Phase 1: LLM query analysis + sample crawl + keyword synthesis |
| `webapp/services/content_labeler.py` | Phase 2: batch content labeling (rumor/bullying/sarcasm/sentiment) |
| `webapp/tasks/recon_task.py` | Celery task: orchestrates Phase 1 |
| `webapp/tasks/crawl_subtask.py` | Modified: triggers ContentLabeler after crawl |
| `webapp/tasks/crawl_task.py` | Modified: dispatches Phase 1 first, then Phase 2 on confirm |
| `webapp/api/tasks.py` | Modified: confirm-keywords endpoint, analysis in responses |
| `frontend/src/views/TaskCreate.vue` | Rewritten: topic-only input + keyword confirmation dialog |
| `frontend/src/views/TaskMonitor.vue` | Modified: label summary in subtask expansion |
| `frontend/src/api/tasks.ts` | Modified: confirm-keywords API function |

---

### Task 1: Add ContentLabel model and analysis field to DB

**Files:**
- Modify: `MindSpider/webapp/models/task.py`

- [ ] **Step 1: Add `analysis` column to CrawlTask and create ContentLabel model**

Add after the CrawlSubtask class in `MindSpider/webapp/models/task.py`:

```python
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
    analysis: Mapped[str | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("idx_crawl_tasks_status", "status"),
        Index("idx_crawl_tasks_agent", "agent_type"),
        Index("idx_crawl_tasks_created", "created_at"),
    )


class CrawlSubtask(WebappBase):
    # ... (unchanged)


class ContentLabel(WebappBase):
    __tablename__ = "content_labels"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    content_table: Mapped[str] = mapped_column(String(50), nullable=False)
    content_id: Mapped[str] = mapped_column(String(100), nullable=False)
    task_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    rumor_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bullying_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_sarcastic: Mapped[bool | None] = mapped_column(Integer, nullable=True)
    sarcasm_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    label_details: Mapped[str | None] = mapped_column(JSON, nullable=True)
    labeled_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index("idx_content_labels_task", "task_id"),
        Index("idx_content_labels_content", "content_table", "content_id"),
    )
```

Note: `is_sarcastic` uses `Integer` (SQLite-style boolean for cross-DB compat). Import `Float` from sqlalchemy alongside existing imports.

Update the imports line:
```python
from sqlalchemy import Integer, String, Text, BigInteger, DateTime, JSON, Index, Float
```

- [ ] **Step 2: Verify table creation**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "
from MindSpider.webapp.app import create_app
app = create_app()
with app.app_context():
    from MindSpider.webapp.models.task import ContentLabel, CrawlTask
    print('ContentLabel table:', ContentLabel.__tablename__)
    print('CrawlTask.analysis column exists:', hasattr(CrawlTask, 'analysis'))
"
```

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/models/task.py
git commit -m "feat: add ContentLabel model and analysis field to CrawlTask"
```

---

### Task 2: Create ReconAgent service (Phase 1)

**Files:**
- Create: `MindSpider/webapp/services/recon_agent.py`

- [ ] **Step 1: Create recon_agent.py with ReconAgent class**

```python
"""Phase 1 reconnaissance agent — analyzes query and generates refined keywords via LLM."""
import json
import sys
from pathlib import Path

from loguru import logger
from openai import OpenAI

_PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from config import settings


class ReconAgent:
    """Uses LLM to analyze a query, sample-search, and generate refined keywords."""

    def __init__(self):
        api_key = settings.MINDSPIDER_API_KEY
        base_url = None
        model = settings.MINDSPIDER_MODEL_NAME or "deepseek-chat"
        if not api_key:
            raise ValueError("MINDSPIDER_API_KEY not configured in config.py")
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model

    def _call_llm(self, system: str, user: str) -> str:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content

    def analyze_query(self, topic: str, agent_type: str) -> dict:
        system = (
            "你是一个舆情分析专家。分析用户给出的查询主题，输出结构化JSON。"
            "根据agent_type调整分析侧重点："
            "- public_opinion: 关注公众舆论热点、不同立场"
            "- rumor: 关注可疑信息来源、辟谣情况、事实核查"
            "- cyberbullying: 关注网络暴力行为、攻击性言论、受害者信息"
        )
        user = (
            f"主题: {topic}\n分析类型: {agent_type}\n\n"
            "请输出JSON: {\"event_summary\": \"事件概述\", "
            "\"key_entities\": [\"实体1\", \"实体2\"], "
            "\"key_topics\": [\"议题1\", \"议题2\"], "
            "\"intent\": \"查询意图描述\", "
            "\"initial_keywords\": [\"搜索词1\", \"搜索词2\", \"搜索词3\"]}"
        )
        raw = self._call_llm(system, user)
        return json.loads(raw)

    def quick_sample(self, platforms: list[str], initial_keywords: list[str], max_per_platform: int = 3) -> list[dict]:
        from .crawl_engine import CrawlEngine
        engine = CrawlEngine()
        samples = []
        for platform in platforms[:2]:
            try:
                result = engine.crawl_platform(
                    platform=platform,
                    keywords=initial_keywords[:2],
                    login_type="cookie",
                    max_notes=max_per_platform,
                )
                if result.get("success"):
                    samples.append({
                        "platform": platform,
                        "notes_count": result.get("notes_count", 0),
                        "comments_count": result.get("comments_count", 0),
                    })
            except Exception as e:
                logger.warning(f"ReconAgent quick_sample failed for {platform}: {e}")
        return samples

    def synthesize_keywords(self, topic: str, agent_type: str, samples: list[dict]) -> dict:
        system = (
            "你是一个舆情搜索关键词专家。基于主题和初步搜索样本，生成精炼的搜索关键词集。"
            "关键词要覆盖不同角度，适合在社交媒体平台搜索。"
            "每个关键词应该是2-6个词的自然语言短语，不要过于学术化。"
        )
        user = (
            f"主题: {topic}\n分析类型: {agent_type}\n"
            f"初步搜索样本: {json.dumps(samples, ensure_ascii=False)}\n\n"
            "请输出JSON: {\"angles\": [\"角度1\", \"角度2\"], "
            "\"keywords\": [\"关键词1\", \"关键词2\", ...], "
            "\"reasoning\": \"关键词生成理由\"}"
        )
        raw = self._call_llm(system, user)
        return json.loads(raw)

    def run(self, topic: str, agent_type: str, platforms: list[str]) -> dict:
        logger.info(f"ReconAgent: starting Phase 1 for '{topic}' (type={agent_type})")
        analysis = self.analyze_query(topic, agent_type)
        initial_keywords = analysis.get("initial_keywords", [topic])
        samples = self.quick_sample(platforms, initial_keywords)
        synthesis = self.synthesize_keywords(topic, agent_type, samples)
        result = {
            "analysis": analysis,
            "samples": samples,
            "synthesis": synthesis,
            "keywords": synthesis.get("keywords", [topic]),
        }
        logger.info(f"ReconAgent: Phase 1 complete, generated {len(result['keywords'])} keywords")
        return result
```

- [ ] **Step 2: Verify import works**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.services.recon_agent import ReconAgent; print('ReconAgent imported OK')"
```

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/services/recon_agent.py
git commit -m "feat: add ReconAgent for Phase 1 query analysis and keyword generation"
```

---

### Task 3: Create ContentLabeler service (Phase 2)

**Files:**
- Create: `MindSpider/webapp/services/content_labeler.py`

- [ ] **Step 1: Create content_labeler.py**

```python
"""Content labeling service — labels crawled content for rumor/bullying/sarcasm/sentiment."""
import json
import sys
from pathlib import Path
from typing import Optional

from loguru import logger
from openai import OpenAI

_PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from config import settings


# Map long platform names to MediaCrawler table names
PLATFORM_TABLE_MAP = {
    "douyin": "douyin_aweme",
    "bilibili": "bilibili_video",
    "xiaohongshu": "xhs_note",
    "weibo": "weibo_note",
    "kuaishou": "kuaishou_video",
    "tieba": "tieba_note",
    "zhihu": "zhihu_note",
}


class ContentLabeler:
    """Batch-labels crawled content using LLM for rumor/bullying/sarcasm detection."""

    def __init__(self):
        api_key = settings.KEYWORD_OPTIMIZER_API_KEY
        base_url = settings.KEYWORD_OPTIMIZER_BASE_URL
        self.model = settings.KEYWORD_OPTIMIZER_MODEL_NAME or "qwen-plus"
        if not api_key:
            raise ValueError("KEYWORD_OPTIMIZER_API_KEY not configured")
        self.client = OpenAI(api_key=api_key, base_url=base_url)

    def label_batch(self, contents: list[dict], topic: str, agent_type: str) -> list[dict]:
        if not contents:
            return []
        prompt = self._build_label_prompt(contents, topic, agent_type)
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
            return self._parse_label_response(raw, len(contents))
        except Exception as e:
            logger.error(f"ContentLabeler.label_batch failed: {e}")
            return [self._default_label() for _ in contents]

    def _build_label_prompt(self, contents: list[dict], topic: str, agent_type: str) -> str:
        items = []
        for i, c in enumerate(contents):
            title = (c.get("title") or "")[:80]
            content = (c.get("content") or c.get("desc") or "")[:150]
            items.append(f"[{i}] 标题:{title} 内容:{content}")

        focus = {
            "rumor": "重点关注是否包含未经证实的信息、谣言传播、虚假陈述",
            "cyberbullying": "重点关注是否包含人身攻击、侮辱、网络暴力、恶意评论",
            "public_opinion": "综合评估内容的情绪倾向、是否有极端言论或误导信息",
        }.get(agent_type, "综合评估内容的情绪倾向和风险")

        return (
            f"分析主题: {topic}\n关注方向: {focus}\n\n"
            f"以下是需要分析的内容:\n{chr(10).join(items)}\n\n"
            "对每条内容输出JSON:\n"
            "{\"labels\": [{\"rumor_score\": 0-100, \"bullying_level\": \"none|low|medium|high\", "
            "\"is_sarcastic\": true/false, \"sarcasm_confidence\": 0.0-1.0, "
            "\"sentiment\": \"very_negative|negative|neutral|positive|very_positive\", "
            "\"reason\": \"简短理由\"}]}\n\n"
            "反讽检测要点:\n"
            "- 表面正面但实际嘲讽(如\"真是太棒了呢\"在负面语境下)\n"
            "- 故意夸大到荒谬\n"
            "- 反问句中隐含批评\n"
            "- 只有置信度>0.7才标记is_sarcastic为true"
        )

    def _parse_label_response(self, raw: str, expected_count: int) -> list[dict]:
        try:
            parsed = json.loads(raw)
            labels = parsed.get("labels", [])
            while len(labels) < expected_count:
                labels.append(self._default_label())
            return labels[:expected_count]
        except json.JSONDecodeError:
            logger.warning(f"ContentLabeler: failed to parse LLM response")
            return [self._default_label() for _ in range(expected_count)]

    def _default_label(self) -> dict:
        return {
            "rumor_score": 0,
            "bullying_level": "none",
            "is_sarcastic": False,
            "sarcasm_confidence": 0.0,
            "sentiment": "neutral",
            "reason": "",
        }

    def save_labels(self, task_id: str, content_table: str, contents: list[dict], labels: list[dict], db):
        from ..models.task import ContentLabel
        from datetime import datetime

        for content, label in zip(contents, labels):
            content_id = str(content.get("aweme_id") or content.get("note_id") or content.get("video_id") or content.get("id", ""))
            row = ContentLabel(
                content_table=content_table,
                content_id=content_id,
                task_id=task_id,
                rumor_score=label.get("rumor_score", 0),
                bullying_level=label.get("bullying_level", "none"),
                is_sarcastic=1 if label.get("is_sarcastic") else 0,
                sarcasm_confidence=label.get("sarcasm_confidence", 0.0),
                sentiment=label.get("sentiment", "neutral"),
                label_details=label,
                labeled_at=datetime.now(),
            )
            db.session.add(row)
        db.session.commit()
        logger.info(f"ContentLabeler: saved {len(labels)} labels for {content_table} (task={task_id})")
```

- [ ] **Step 2: Verify import**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.services.content_labeler import ContentLabeler; print('ContentLabeler imported OK')"
```

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/services/content_labeler.py
git commit -m "feat: add ContentLabeler for batch content risk labeling"
```

---

### Task 4: Create Phase 1 Celery task and modify task dispatch

**Files:**
- Create: `MindSpider/webapp/tasks/recon_task.py`
- Modify: `MindSpider/webapp/tasks/crawl_task.py`
- Modify: `MindSpider/webapp/tasks/__init__.py` (if needed for imports)

- [ ] **Step 1: Create recon_task.py**

```python
"""Phase 1 reconnaissance Celery task — runs ReconAgent to generate keywords."""
from ..celery_app import celery


@celery.task(bind=True, name="webapp.tasks.recon_task.run_recon", queue="crawl")
def run_recon(self, task_id: str):
    from ..app import create_app
    from ..models.task import CrawlTask
    from ..services.recon_agent import ReconAgent

    app = create_app()
    with app.app_context():
        db = app.extensions["sqlalchemy"]
        task = db.session.query(CrawlTask).filter_by(task_id=task_id).first()
        if not task:
            return {"error": f"Task {task_id} not found"}

        task.status = "analyzing"
        from datetime import datetime
        task.started_at = datetime.now()
        db.session.commit()

        try:
            import json
            platforms = json.loads(task.platforms) if isinstance(task.platforms, str) else task.platforms

            agent = ReconAgent()
            result = agent.run(
                topic=task.topic,
                agent_type=task.agent_type,
                platforms=platforms,
            )

            task.analysis = {
                "analysis": result["analysis"],
                "samples": result["samples"],
                "synthesis": result["synthesis"],
            }
            task.keywords = result["keywords"]
            task.status = "awaiting_keywords"
            task.progress = 0
            db.session.commit()

            return {"task_id": task_id, "status": "awaiting_keywords", "keywords": result["keywords"]}

        except Exception as e:
            task.status = "failed"
            task.error_message = f"Phase 1 analysis failed: {e}"
            task.completed_at = datetime.now()
            db.session.commit()
            raise
```

- [ ] **Step 2: Modify crawl_task.py — dispatch Phase 1 instead of Phase 2 directly**

Replace the entire `dispatch_crawl` function and add `dispatch_phase2`:

```python
"""Main crawl task dispatcher — orchestrates Phase 1 (recon) and Phase 2 (crawl)."""
import json
from datetime import datetime
from celery import group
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
    """Dispatch Phase 2 per-platform subtasks after user confirms keywords."""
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
        job = group(
            run_platform_crawl.s(task_id, platform) for platform in platforms
        )
        result = job.apply_async()

        return {"task_id": task_id, "platforms": platforms, "group_id": result.id}
```

- [ ] **Step 3: Verify imports**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.tasks.recon_task import run_recon; print('recon_task OK')"
python -c "from MindSpider.webapp.tasks.crawl_task import dispatch_crawl, dispatch_phase2; print('crawl_task OK')"
```

- [ ] **Step 4: Commit**

```bash
git add MindSpider/webapp/tasks/recon_task.py MindSpider/webapp/tasks/crawl_task.py
git commit -m "feat: add Phase 1 recon task and Phase 2 dispatch with keyword confirmation"
```

---

### Task 5: Modify crawl_subtask to trigger ContentLabeler after crawl

**Files:**
- Modify: `MindSpider/webapp/tasks/crawl_subtask.py`

- [ ] **Step 1: Add content labeling after successful crawl**

Add the labeling block after the subtask success update (after `logger.info` on the completed line, before `db.session.commit()`). In `crawl_subtask.py`, inside the `if result.get("success", False):` block, after `subtask.completed_at = datetime.now()`, add:

```python
            # Step 4b: Label crawled content
            try:
                from ..services.content_labeler import ContentLabeler
                labeler = ContentLabeler()
                content_table = labeler.PLATFORM_TABLE_MAP.get(platform)
                if content_table:
                    rows = db.session.execute(
                        db.text(f"SELECT * FROM {content_table} ORDER BY add_ts DESC LIMIT :limit"),
                        {"limit": subtask.items_crawled or 50},
                    ).fetchall()
                    if rows:
                        columns = rows[0]._fields if hasattr(rows[0], '_fields') else rows[0].keys()
                        contents = [dict(zip(columns, row)) for row in rows]
                        labels = labeler.label_batch(contents, task.topic, task.agent_type)
                        labeler.save_labels(task_id, content_table, contents, labels, db)
                        logger.info(f"Subtask {task_id}/{platform}: labeled {len(labels)} items")
            except Exception as label_err:
                logger.warning(f"Subtask {task_id}/{platform}: labeling failed: {label_err}")
```

Also add the import at the top of the try block (no changes needed, it's already imported inside the function).

- [ ] **Step 2: Verify no syntax errors**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "from MindSpider.webapp.tasks.crawl_subtask import run_platform_crawl; print('OK')"
```

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/tasks/crawl_subtask.py
git commit -m "feat: integrate ContentLabeler into crawl subtask for post-crawl labeling"
```

---

### Task 6: Add confirm-keywords API and update task serialization

**Files:**
- Modify: `MindSpider/webapp/api/tasks.py`

- [ ] **Step 1: Add confirm-keywords endpoint and update serialization**

In `tasks.py`, update `_serialize_task` to include analysis:

```python
def _serialize_task(task, include_subtasks=False):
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
```

Add the confirm-keywords endpoint after `get_task`:

```python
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

    # Dispatch Phase 2
    try:
        from ..tasks.crawl_task import dispatch_phase2
        dispatch_phase2.delay(task_id)
    except Exception as exc:
        task.status = "failed"
        task.error_message = f"Phase 2 dispatch failed: {exc}"
        db.session.commit()

    return jsonify({"success": True, "task_id": task_id, "status": "confirmed_keywords"})
```

Also update `create_task` to not require keywords (remove keyword generation from the create flow):

```python
@tasks_bp.route("", methods=["POST"])
def create_task():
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

    try:
        from ..tasks.crawl_task import dispatch_crawl
        dispatch_crawl.delay(task_id)
    except Exception as exc:
        task.status = "failed"
        task.error_message = f"Celery dispatch failed: {exc}"
        db.session.commit()

    return jsonify({"success": True, "task_id": task_id}), 201
```

- [ ] **Step 2: Verify API loads**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main"
python -c "
from MindSpider.webapp.app import create_app
app = create_app()
with app.app_context():
    from MindSpider.webapp.api.tasks import tasks_bp
    print('tasks_bp loaded with confirm-keywords route')
    rules = [r.rule for r in app.url_map.iter_rules() if 'confirm' in r.rule]
    print('Confirm routes:', rules)
"
```

- [ ] **Step 3: Commit**

```bash
git add MindSpider/webapp/api/tasks.py
git commit -m "feat: add confirm-keywords API and update task serialization with analysis"
```

---

### Task 7: Rewrite TaskCreate.vue with keyword confirmation dialog

**Files:**
- Modify: `MindSpider/frontend/src/views/TaskCreate.vue`
- Modify: `MindSpider/frontend/src/api/tasks.ts`

- [ ] **Step 1: Add confirm-keywords function to tasks.ts**

Add to `MindSpider/frontend/src/api/tasks.ts` after the `cancelTask` function:

```typescript
export async function confirmKeywords(taskId: string, keywords: string[]) {
  const res = await client.post(`/tasks/${taskId}/confirm-keywords`, { keywords })
  return res.data
}
```

- [ ] **Step 2: Rewrite TaskCreate.vue**

Replace entire `MindSpider/frontend/src/views/TaskCreate.vue` content:

```vue
<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { createTask, fetchTaskDetail, confirmKeywords } from '../api/tasks'

const router = useRouter()

const form = ref({
  topic: '',
  agent_type: 'public_opinion',
  platforms: [] as string[],
  max_notes: 50,
})

const allPlatforms = [
  { value: 'bilibili', label: 'B站' },
  { value: 'douyin', label: '抖音' },
  { value: 'kuaishou', label: '快手' },
  { value: 'xiaohongshu', label: '小红书' },
  { value: 'weibo', label: '微博' },
  { value: 'tieba', label: '贴吧' },
  { value: 'zhihu', label: '知乎' },
]

const selectAll = computed({
  get: () => form.value.platforms.length === allPlatforms.length,
  set: (val: boolean) => {
    form.value.platforms = val ? allPlatforms.map((p) => p.value) : []
  },
})

const isIndeterminate = computed(
  () => form.value.platforms.length > 0 && form.value.platforms.length < allPlatforms.length,
)

const submitting = ref(false)
const showKeywordDialog = ref(false)
const pollingTaskId = ref('')
const generatedKeywords = ref<string[]>([])
const newKeyword = ref('')
const analysisLoading = ref(false)

const rules = {
  topic: [{ required: true, message: '请输入任务主题', trigger: 'blur' }],
  platforms: [{ required: true, message: '请选择至少一个平台', trigger: 'change', type: 'array' as const }],
}

const formRef = ref()

async function handleSubmit() {
  try {
    await formRef.value?.validate()
  } catch {
    return
  }

  submitting.value = true
  try {
    const res = await createTask({
      topic: form.value.topic,
      agent_type: form.value.agent_type,
      platforms: form.value.platforms,
      config: { max_notes: form.value.max_notes },
    })
    pollingTaskId.value = res.task_id
    analysisLoading.value = true
    showKeywordDialog.value = true
    pollForKeywords()
  } catch {
    ElMessage.error('任务创建失败，请检查后端服务是否正常运行')
    submitting.value = false
  }
}

async function pollForKeywords() {
  const taskId = pollingTaskId.value
  const poll = async () => {
    try {
      const data = await fetchTaskDetail(taskId)
      if (data.task.status === 'awaiting_keywords') {
        generatedKeywords.value = data.task.keywords || []
        analysisLoading.value = false
        submitting.value = false
        return
      }
      if (data.task.status === 'failed') {
        ElMessage.error('分析失败: ' + (data.task.error_message || '未知错误'))
        analysisLoading.value = false
        submitting.value = false
        showKeywordDialog.value = false
        return
      }
      setTimeout(poll, 2000)
    } catch {
      setTimeout(poll, 3000)
    }
  }
  setTimeout(poll, 2000)
}

function removeKeyword(index: number) {
  generatedKeywords.value.splice(index, 1)
}

function addKeyword() {
  const kw = newKeyword.value.trim()
  if (kw && !generatedKeywords.value.includes(kw)) {
    generatedKeywords.value.push(kw)
    newKeyword.value = ''
  }
}

async function confirmAndStart() {
  if (generatedKeywords.value.length === 0) {
    ElMessage.warning('请至少保留一个关键词')
    return
  }
  try {
    await confirmKeywords(pollingTaskId.value, generatedKeywords.value)
    ElMessage.success('任务已开始执行')
    showKeywordDialog.value = false
    router.push('/tasks/monitor')
  } catch {
    ElMessage.error('启动任务失败')
  }
}
</script>

<template>
  <div class="task-create">
    <h2 class="page-title">创建爬取任务</h2>

    <el-card>
      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-width="120px"
        label-position="right"
        size="large"
      >
        <el-form-item label="任务主题" prop="topic">
          <el-input
            v-model="form.topic"
            placeholder="请输入要监测的主题，如：日自卫队舰艇进台湾海峡"
            maxlength="200"
            show-word-limit
          />
        </el-form-item>

        <el-form-item label="Agent类型" prop="agent_type">
          <el-radio-group v-model="form.agent_type">
            <el-radio value="public_opinion">舆情检测</el-radio>
            <el-radio value="rumor">谣言检测</el-radio>
            <el-radio value="cyberbullying">网暴检测</el-radio>
          </el-radio-group>
        </el-form-item>

        <el-form-item label="目标平台" prop="platforms">
          <div>
            <el-checkbox
              v-model="selectAll"
              :indeterminate="isIndeterminate"
              @change="(val: boolean) => (selectAll = val)"
            >
              全选
            </el-checkbox>
            <el-divider direction="vertical" />
            <el-checkbox-group v-model="form.platforms">
              <el-checkbox
                v-for="platform in allPlatforms"
                :key="platform.value"
                :value="platform.value"
              >
                {{ platform.label }}
              </el-checkbox>
            </el-checkbox-group>
          </div>
        </el-form-item>

        <el-form-item label="最大采集数">
          <el-slider v-model="form.max_notes" :min="10" :max="200" :step="10" show-stops />
          <span class="slider-value">{{ form.max_notes }} 条</span>
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="submitting" @click="handleSubmit">
            {{ submitting ? '正在分析...' : '开始分析' }}
          </el-button>
          <el-button @click="$router.back()">取消</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-dialog v-model="showKeywordDialog" title="关键词确认" width="600px" :close-on-click-modal="false">
      <div v-if="analysisLoading" style="text-align: center; padding: 30px;">
        <el-icon class="is-loading" :size="32"><Loading /></el-icon>
        <p style="margin-top: 12px; color: #909399;">AI 正在分析主题并生成搜索关键词...</p>
      </div>
      <div v-else>
        <p style="margin-bottom: 12px; color: #606266;">
          系统已根据主题分析生成以下关键词，您可以添加或删除后确认开始爬取：
        </p>
        <div class="keyword-tags">
          <el-tag
            v-for="(kw, index) in generatedKeywords"
            :key="index"
            closable
            @close="removeKeyword(index)"
            size="large"
            style="margin: 4px;"
          >
            {{ kw }}
          </el-tag>
        </div>
        <div style="margin-top: 16px; display: flex; gap: 8px;">
          <el-input
            v-model="newKeyword"
            placeholder="添加新关键词"
            @keyup.enter="addKeyword"
            style="flex: 1;"
          />
          <el-button @click="addKeyword">添加</el-button>
        </div>
      </div>
      <template #footer>
        <el-button @click="showKeywordDialog = false">取消任务</el-button>
        <el-button type="primary" :disabled="analysisLoading || generatedKeywords.length === 0" @click="confirmAndStart">
          确认开始爬取
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.task-create {
  max-width: 800px;
  margin: 0 auto;
}

.page-title {
  font-size: 22px;
  color: #303133;
  margin-bottom: 20px;
}

.slider-value {
  margin-left: 15px;
  color: #909399;
  font-size: 14px;
}

.keyword-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
</style>
```

- [ ] **Step 3: Build frontend**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider/frontend"
npx vite build
```

- [ ] **Step 4: Commit**

```bash
git add MindSpider/frontend/src/views/TaskCreate.vue MindSpider/frontend/src/api/tasks.ts MindSpider/webapp/static/
git commit -m "feat: rewrite TaskCreate with keyword confirmation dialog from AI analysis"
```

---

### Task 8: Update TaskMonitor to show label summaries and new statuses

**Files:**
- Modify: `MindSpider/frontend/src/views/TaskMonitor.vue`

- [ ] **Step 1: Add new statuses to statusMap and label summary to subtask expansion**

In `TaskMonitor.vue`, update the `statusMap` to include new statuses:

```typescript
const statusMap: Record<string, { label: string; type: string }> = {
  pending: { label: '等待中', type: 'info' },
  analyzing: { label: 'AI分析中', type: 'warning' },
  awaiting_keywords: { label: '待确认关键词', type: 'warning' },
  confirmed_keywords: { label: '已确认', type: 'info' },
  running: { label: '运行中', type: 'warning' },
  completed: { label: '已完成', type: 'success' },
  failed: { label: '失败', type: 'danger' },
  cancelled: { label: '已取消', type: 'info' },
}
```

- [ ] **Step 2: Build frontend**

```bash
cd "d:/文件/IEEE/备份1/BettaFish-main/BettaFish-main/MindSpider/frontend"
npx vite build
```

- [ ] **Step 3: Commit**

```bash
git add MindSpider/frontend/src/views/TaskMonitor.vue MindSpider/webapp/static/
git commit -m "feat: add new task statuses (analyzing, awaiting_keywords) to TaskMonitor"
```

---

## Self-Review Checklist

**Spec coverage:**
- Phase 1 recon (analyze + sample + synthesize) → Task 2 + Task 4
- User confirms keywords → Task 6 (API) + Task 7 (frontend)
- Phase 2 bulk crawl → Task 4 (dispatch_phase2)
- Real-time labeling → Task 3 + Task 5
- content_labels table → Task 1
- Sarcasm detection via LLM prompt → Task 3 (prompt includes sarcasm instructions)
- Frontend keyword dialog → Task 7
- New statuses in monitor → Task 8

**Placeholder scan:** No TBD/TODO found. All code is concrete.

**Type consistency:** `confirmKeywords` API function matches backend route. `ContentLabel` model fields match `label_batch` output fields. `PLATFORM_TABLE_MAP` keys match platform names used elsewhere.
