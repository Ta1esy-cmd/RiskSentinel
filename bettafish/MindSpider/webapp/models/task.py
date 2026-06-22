"""Crawl task and subtask ORM models."""
from datetime import datetime
from sqlalchemy import Integer, String, Text, BigInteger, DateTime, JSON, Index, Float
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


class ContentLabel(WebappBase):
    __tablename__ = "content_labels"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    content_table: Mapped[str] = mapped_column(String(50), nullable=False)
    content_id: Mapped[str] = mapped_column(String(100), nullable=False)
    task_id: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    rumor_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bullying_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    is_sarcastic: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sarcasm_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    sentiment: Mapped[str | None] = mapped_column(String(20), nullable=True)
    label_details: Mapped[str | None] = mapped_column(JSON, nullable=True)
    labeled_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.now)

    __table_args__ = (
        Index("idx_content_labels_task", "task_id"),
        Index("idx_content_labels_content", "content_table", "content_id"),
    )
