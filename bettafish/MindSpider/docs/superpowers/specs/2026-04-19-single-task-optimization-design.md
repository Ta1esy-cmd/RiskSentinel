# Single Task Processing Optimization

## Goal

Improve speed and reliability of individual crawl task processing by removing synchronous LLM labeling from the critical path, adding retry/batching to LLM calls, eliminating wasteful DB polling, and optimizing DB writes.

## Problem

Current single-task flow has five issues:

1. **Labeling blocks crawl completion**: `crawl_subtask.py` synchronously calls `ContentLabeler.label_batch()` after each platform crawl finishes. If the LLM is slow (10-30s) or fails, the subtask stays "running" and the user sees no results. On failure, all labels silently default to neutral — no retry, no indication.

2. **LLM labeling has no batching limit**: All crawled items (up to 50) go in one LLM call. Large batches risk context overflow and lower quality. No retry on failure.

3. **Wasteful progress polling**: A background thread creates a second Flask app instance and runs `SELECT COUNT(*) FROM <content_table>` every 5 seconds. For large tables this is expensive. The second Flask app is redundant overhead.

4. **Label save is O(N) individual inserts**: `save_labels()` creates one ORM object per content item, calls `session.add()` N times, then commits. Can be done in one bulk operation.

5. **Redundant table name mapping**: `_PLATFORM_TABLE` in `crawl_subtask.py` duplicates `PLATFORM_TABLE_MAP` in `content_labeler.py`. Drift risk.

## Approach

### 1. Async labeling — separate Celery task

Remove labeling from `crawl_subtask.py`. Create a new `label_subtask` Celery task in a new file `webapp/tasks/label_subtask.py`.

**New task**: `run_platform_label(task_id, platform, items_crawled, started_at_iso)`
- Reads crawled content from DB (same query as current code in crawl_subtask.py lines 183-196)
- Calls `ContentLabeler.label_batch()` in chunks of 20
- Calls `ContentLabeler.save_labels()` with bulk insert
- On failure: retries up to 3 times with exponential backoff
- Updates subtask status to `labeled` (new status) or `label_failed`

**Dispatch**: Change `dispatch_phase2` from `group()` to `chord()`:
```python
# head: crawl all platforms in parallel
# callback: dispatch label tasks for all platforms
chord(
    run_platform_crawl.s(task_id, p) for p in platforms
)(dispatch_label_tasks.s(task_id))
```

New callback task `dispatch_label_tasks(results, task_id)`:
- Iterates completed subtasks
- For each successful subtask, dispatches `run_platform_label.delay(task_id, platform, items_crawled, started_at)`

**Status flow change**:
- Crawl subtask: `pending` → `running` → `completed` (immediately after crawl, no label wait)
- Label subtask: `pending` → `running` → `labeled` / `label_failed`
- Parent task: reaches `completed` when all crawl subtasks finish (labels run independently)

### 2. LLM batching + retry

Modify `ContentLabeler.label_batch()`:
- Accept `contents` list of any size
- Internally split into chunks of 20
- Call LLM per chunk with retry (3 attempts, exponential backoff: 1s, 2s, 4s)
- On chunk failure after retries: return `_default_label()` for that chunk, log warning with chunk details
- Aggregate all chunk results into single return list

New method signature stays the same: `label_batch(contents, topic, agent_type) -> list[dict]`

### 3. Remove progress polling thread

Remove the `_poll_progress` background thread and `_stop_poll` event from `crawl_subtask.py`.

**Replace with**: Single post-crawl DB count comparison:
```python
# After subprocess completes
post_count = db.session.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar() or 0
items_crawled = post_count - pre_count
```

**Progress during crawl**: Show 30% at crawl start, jump to 100% on completion. No real-time percentage — the user sees the spinner and the item count appears when done. This is simpler and eliminates the polling overhead entirely.

### 4. Bulk label insert

Change `ContentLabeler.save_labels()` to use `session.bulk_insert_mappings()`:
```python
def save_labels(self, task_id, content_table, contents, labels, db):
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
```

### 5. Unify platform table mapping

Remove `_PLATFORM_TABLE` from `crawl_subtask.py`. Import from `content_labeler.py`:
```python
from ..services.content_labeler import PLATFORM_TABLE_MAP
```

Use `PLATFORM_TABLE_MAP.get(platform)` instead of `_PLATFORM_TABLE.get(platform_ref)`.

## Files Modified

| File | Change |
|------|--------|
| `webapp/tasks/label_subtask.py` | **New**: Celery task for async labeling with retry |
| `webapp/tasks/crawl_subtask.py` | Remove labeling block (lines 176-200), remove poll thread (lines 111-161), import PLATFORM_TABLE_MAP |
| `webapp/tasks/crawl_task.py` | Change `group()` to `chord()` with label dispatch callback |
| `webapp/services/content_labeler.py` | Add chunking+retry to `label_batch()`, bulk insert in `save_labels()` |
| `webapp/celery_app.py` | Import new `label_subtask` module |
| `webapp/config.py` | Add task route for `run_platform_label` |

## Files NOT Modified

- `DeepSentimentCrawling/platform_crawler.py` (unchanged from parallel optimization)
- `webapp/models/task.py` (no schema changes needed — `labeled` is just a status string)
- `webapp/api/` (frontend API stays the same)
- `frontend/` (no UI changes needed)

## Expected Impact

| Metric | Before | After |
|--------|--------|-------|
| Crawl subtask completion | Blocked by LLM (10-30s extra) | Immediate on crawl finish |
| Label reliability | Silent default on any failure | 3 retries, per-chunk failure isolation |
| Progress polling overhead | COUNT(*) every 5s + extra Flask app | Zero overhead (single count on completion) |
| Label save speed | O(N) individual inserts | Single bulk INSERT |
| Large batch labeling quality | Degraded (all 50 in one prompt) | Consistent (20 per prompt) |
