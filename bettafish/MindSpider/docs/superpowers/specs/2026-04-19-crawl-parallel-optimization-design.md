# Crawl Pipeline Parallel Optimization

## Goal

Enable 7 platform crawlers to run in parallel instead of sequentially, by isolating each platform's config into an independent working directory. No changes to MediaCrawler submodule source code.

## Problem

Current crawl pipeline has two layers of serialization:

1. **Platform level**: Celery solo worker processes one platform at a time. 7 platforms run sequentially.
2. **Config race condition**: `create_base_config()` writes to a single shared `base_config.py` file, making parallel subprocess execution unsafe.

Additionally, speed-related config values are conservative: `MAX_CONCURRENCY_NUM=3`, `CRAWLER_MAX_SLEEP_SEC=1`, `CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES=20`.

## Approach

### 1. Independent work directories per platform

`platform_crawler.py` gains a `_prepare_workdir(platform, keywords, ...)` method:

- Creates `tmp/crawl_<platform>/` under the MediaCrawler root
- Copies `config/` directory into it
- Symlinks top-level `.py` files (`main.py`, `arg.py`, etc.) and the `media_platform/`, `api/`, `cmd_arg/`, `store/`, `proxy/` directories
- Writes platform-specific `base_config.py` and `db_config.py` into the temp config dir
- Each subprocess `cwd` is its own temp directory — no shared state

Cleanup: remove the temp dir after subprocess completes.

### 2. Parallel subprocess execution

`platform_crawler.py` gains `run_crawlers_parallel(platforms, keywords, ...)`:

- For each platform, call `_prepare_workdir()` then launch `subprocess.Popen` (non-blocking)
- Return a dict mapping platform -> Popen object
- Caller polls processes for completion

`crawl_subtask.py` changes:

- Each `run_platform_crawl` Celery task already handles one platform independently
- No change needed at the Celery task level — the isolation is at the subprocess level
- With independent work dirs, multiple Celery workers can safely run platform crawls simultaneously

### 3. Config parameter tuning

Values injected via `create_base_config()`, no source code changes:

| Setting | Before | After | Rationale |
|---------|--------|-------|-----------|
| `MAX_CONCURRENCY_NUM` | 3 | 6 | Double concurrent API calls per platform |
| `CRAWLER_MAX_SLEEP_SEC` | 1 | 0.3 | Faster page transitions, still polite |
| `CRAWLER_MAX_COMMENTS_COUNT_SINGLENOTES` | 20 | 10 | Half the comments per item |

### 4. Celery worker concurrency

`webapp/config.py`:

- `worker_concurrency`: 4 -> 7 (one slot per platform)

## Files Modified

| File | Change |
|------|--------|
| `DeepSentimentCrawling/platform_crawler.py` | Add `_prepare_workdir()`, `run_crawlers_parallel()`, update `run_crawler()` to use temp dir, update `create_base_config()` with tuned defaults |
| `webapp/config.py` | Increase `worker_concurrency` to 7 |
| `webapp/services/crawl_engine.py` | No structural change needed — each `crawl_platform()` call is independent with isolated workdir |

## Files NOT Modified

- All files under `MediaCrawler/media_platform/` (7 platform core.py files)
- All files under `MediaCrawler/api/`
- `MediaCrawler/config/base_config.py` (written by `create_base_config`, not edited directly)

## Expected Speedup

- Previous: 7 platforms serial, ~4-6 hours total
- After: 7 platforms parallel, bounded by slowest platform (~30-40 min)
- Estimated total: **30-40 minutes** instead of **4-6 hours** (6-10x speedup)
