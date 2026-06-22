"""Content-task relation ORM model for cross-agent data sharing."""
from datetime import datetime
from sqlalchemy import Integer, String, Float, BigInteger, DateTime, JSON, UniqueConstraint, Index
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
