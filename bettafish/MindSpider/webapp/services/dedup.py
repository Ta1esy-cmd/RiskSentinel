"""URL and keyword deduplication utilities."""

import hashlib
from typing import Set


# In-memory cache for recent crawls (production would use Redis)
_recent_crawl_cache: dict[str, str] = {}  # key -> task_id


def check_existing_tasks(topic: str) -> list[str]:
    """Query content_task_relations for existing task_ids related to a topic.

    Returns a list of task_ids that already crawled content for this topic.
    """
    from flask import current_app
    from flask_sqlalchemy import SQLAlchemy

    from ..models.task import CrawlTask

    db: SQLAlchemy = current_app.extensions["sqlalchemy"]

    tasks = db.session.query(CrawlTask).filter_by(topic=topic).all()
    return [t.task_id for t in tasks]


def get_crawled_content_count(topic: str) -> dict[str, int]:
    """Get count of already-crawled content per platform for a topic.

    Returns:
        Dict mapping platform -> count of existing content items.
    """
    from flask import current_app
    from flask_sqlalchemy import SQLAlchemy

    from ..models.task import CrawlTask
    from ..models.relation import ContentTaskRelation
    from sqlalchemy import func

    db: SQLAlchemy = current_app.extensions["sqlalchemy"]

    tasks = db.session.query(CrawlTask).filter_by(topic=topic).all()
    if not tasks:
        return {}

    task_ids = [t.task_id for t in tasks]
    relations = (
        db.session.query(ContentTaskRelation)
        .filter(ContentTaskRelation.task_id.in_(task_ids))
        .all()
    )

    # Group by agent_type as a proxy for content origin
    counts: dict[str, int] = {}
    for r in relations:
        key = r.agent_type or "unknown"
        counts[key] = counts.get(key, 0) + 1

    return counts


def merge_keywords(agent_keywords: dict[str, list[str]]) -> tuple[list[str], dict[str, list[str]]]:
    """Merge keywords from multiple agents, deduplicating.

    Args:
        agent_keywords: {agent_type: [keywords]}

    Returns:
        (deduped_keywords, mapping) where mapping is {agent_type: [unique_keywords_for_this_agent]}
    """
    seen: dict[str, str] = {}  # keyword -> agent_type that first claimed it
    deduped: list[str] = []
    mapping: dict[str, list[str]] = {}

    for agent_type, keywords in agent_keywords.items():
        mapping[agent_type] = []
        for kw in keywords:
            normalized = kw.strip().lower()
            if normalized not in seen:
                seen[normalized] = agent_type
                deduped.append(kw)
            if seen.get(normalized) == agent_type:
                mapping[agent_type].append(kw)

    return deduped, mapping


def _cache_key(platform: str, keyword: str) -> str:
    return hashlib.md5(f"{platform}:{keyword}".encode()).hexdigest()


def should_skip_keyword(platform: str, keyword: str, task_id: str) -> bool:
    """Check if a keyword+platform combination was recently crawled.

    Uses in-memory cache. Production would use Redis with TTL.
    """
    key = _cache_key(platform, keyword)
    if key in _recent_crawl_cache:
        return True
    _recent_crawl_cache[key] = task_id
    return False


def clear_cache():
    """Clear the in-memory crawl cache."""
    _recent_crawl_cache.clear()
