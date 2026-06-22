# Agent-Driven Two-Phase Crawl Pipeline Design

## Goal

Replace the template-based keyword generation with an LLM-driven two-phase crawl pipeline: Phase 1 does reconnaissance (search + analyze + generate keywords), user confirms keywords, Phase 2 does bulk crawl with real-time content labeling (rumor/bullying/sarcasm/sentiment).

## Architecture

### Flow

```
User inputs topic only (no manual keywords)
    ↓
Create CrawlTask (status=pending)
    ↓
Phase 1: ReconAgent (auto, Celery task)
    ├── LLM analyzes query intent (DeepSeek)
    ├── Quick sample crawl via CrawlEngine (max_notes=3 per platform)
    ├── LLM synthesizes samples → generates 8-15 refined keywords (DeepSeek)
    └── Write task.keywords + task.analysis + status=awaiting_keywords
    ↓
Frontend shows keywords → user confirms/edits
    ↓
POST /tasks/{id}/confirm-keywords → status=confirmed_keywords
    ↓
Phase 2: Bulk crawl + real-time labeling
    ├── CrawlEngine with confirmed keywords
    ├── ContentLabeler labels each batch (Qwen + DistilBERT)
    │   ├── rumor_score (0-100)
    │   ├── bullying_level (none/low/medium/high)
    │   ├── is_sarcastic (boolean + confidence)
    │   └── sentiment (5-level)
    └── Results in content_labels table, SSE streams progress
```

### LLM Usage

| Phase | Task | Model | Endpoint |
|-------|------|-------|----------|
| Phase 1 Step 1 | Query intent analysis | DeepSeek | config.py MINDSPIDER_DEEPSEEK |
| Phase 1 Step 3 | Keyword synthesis from samples | DeepSeek | config.py MINDSPIDER_DEEPSEEK |
| Phase 2 | Content labeling (rumor/bullying/sarcasm) | Qwen | config.py KEYWORD_OPTIMIZER |
| Phase 2 | Sentiment analysis | DistilBERT (local) | SentimentAnalyzer |

### Sarcasm Detection Strategy

Sarcasm is detected via sentiment contradiction + LLM reasoning:
1. DistilBERT returns literal sentiment (e.g., "positive")
2. LLM judges true intent in context of the topic (e.g., "mocking")
3. If literal sentiment contradicts true intent → flag as sarcastic
4. Only mark if LLM confidence > 0.7; lower scores go to "pending review"

Sarcasm types the prompt targets:
- Positive-sounding mockery ("真是太棒了呢")
- Exaggeration to absurdity
- Rhetorical questions with implicit criticism

## New Files

### `webapp/services/recon_agent.py`

ReconAgent class:
- `analyze_query(topic, agent_type) -> dict` — LLM intent analysis, returns event_summary, key_entities, key_topics, intent
- `quick_sample(platforms, initial_keywords, max_per_platform=3) -> list[dict]` — small CrawlEngine crawl
- `synthesize_keywords(topic, agent_type, samples) -> dict` — LLM generates refined keywords from samples, returns angles, keywords, reasoning
- `run(topic, agent_type, platforms) -> dict` — orchestrates the full Phase 1, returns keywords + analysis

### `webapp/services/content_labeler.py`

ContentLabeler class:
- `label_batch(contents: list[dict], topic: str, agent_type: str) -> list[dict]` — batch label 10-20 items via single LLM call
- `_build_label_prompt(contents, topic, agent_type) -> str` — constructs the labeling prompt
- `_parse_label_response(response: str) -> list[dict]` — parses structured LLM output
- `detect_sarcasm(text: str, literal_sentiment: str, topic: str) -> dict` — sentiment contradiction + LLM check

### DB: `content_labels` table

```sql
CREATE TABLE content_labels (
    id SERIAL PRIMARY KEY,
    content_table VARCHAR(50),
    content_id VARCHAR(100),
    task_id VARCHAR(50),
    rumor_score SMALLINT,
    bullying_level VARCHAR(10),
    is_sarcastic BOOLEAN,
    sarcasm_confidence FLOAT,
    sentiment VARCHAR(20),
    label_details JSONB,
    labeled_at TIMESTAMP
);
```

## Modified Files

### `webapp/models/task.py`
- Add `analysis` JSONB column to CrawlTask (stores Phase 1 full analysis)
- Add `ContentLabel` model for the new table
- Add `awaiting_keywords` and `confirmed_keywords` to valid statuses

### `webapp/tasks/crawl_subtask.py`
- `run_platform_crawl`: Before existing crawl logic, check if task needs Phase 1
- After crawl completes, call `ContentLabeler.label_batch()` on new items
- Write labels to `content_labels` table

### `webapp/api/tasks.py`
- New endpoint `POST /tasks/{id}/confirm-keywords` — accepts user-edited keywords, sets status to confirmed, triggers Phase 2
- `list_tasks` and `get_task`: include analysis field and label counts
- `create_task`: no longer requires keywords input; auto-triggers Phase 1

### `frontend/src/views/TaskCreate.vue`
- Remove manual keyword input
- User only fills: topic, platforms, agent_type
- After submit, poll task status until `awaiting_keywords`
- Show keyword confirmation dialog with:
  - Generated keywords as editable tags
  - Add/remove keywords
  - "确认开始爬取" button triggers confirm API

### `frontend/src/views/TaskMonitor.vue`
- Subtask expansion shows label summary (rumor count, bullying count, sarcasm count)
- Status supports `awaiting_keywords` and `confirmed_keywords`

## Key Design Decisions

1. **Batch LLM calls**: Pack 10-20 items per request to reduce API cost and latency
2. **Sarcasm = sentiment contradiction + LLM**: Combines local DistilBERT speed with LLM reasoning accuracy
3. **User-in-the-loop for keywords**: System generates, user confirms — prevents wasted crawl time on bad keywords
4. **DeepSeek for analysis, Qwen for labeling**: DeepSeek has stronger Chinese reasoning; Qwen is faster for batch classification
5. **No new infrastructure**: Everything runs in existing Celery workers, no new services to deploy
