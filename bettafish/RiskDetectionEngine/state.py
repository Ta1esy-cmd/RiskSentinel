from dataclasses import dataclass, field
from typing import Optional
from pydantic import BaseModel, Field


@dataclass
class StandardInput:
    source_id: str
    text: str
    source_table: str
    platform: str
    metadata: dict = field(default_factory=dict)


@dataclass
class EngineOutput:
    engine_name: str
    confidence: float
    triggered: bool
    level1_result: dict = field(default_factory=dict)
    level2_result: dict = field(default_factory=dict)
    level3_result: dict = field(default_factory=dict)
    level4_result: dict = field(default_factory=dict)
    violation_segments: list = field(default_factory=list)
    judgment_basis: str = ""
    raw_output: dict = field(default_factory=dict)


class ContentRiskRecord(BaseModel):
    task_id: str
    source_table: str
    source_id: str
    content_text: str
    platform: str
    rumor_confidence: float = 0.0
    cyberbullying_confidence: float = 0.0
    improper_confidence: float = 0.0
    privacy_leak_confidence: float = 0.0
    risk_tags: list = Field(default_factory=list)
    risk_tags_en: list = Field(default_factory=list)
    dominant_tag: str = ""
    overall_harmfulness: float = 0.0
    violation_segments: list = Field(default_factory=list)
    judgment_basis: str = ""
    verdict: str = ""
    multi_label: bool = False
    fusion_detail: dict = Field(default_factory=dict)
    workflow_trace: list = Field(default_factory=list)
    rumor_detail: dict = Field(default_factory=dict)
    cyberbullying_detail: dict = Field(default_factory=dict)
    improper_detail: dict = Field(default_factory=dict)
    privacy_leak_detail: dict = Field(default_factory=dict)


class DecisionResult(BaseModel):
    risk_level: str
    risk_level_cn: str
    risk_color: str
    trigger_report: bool
    report_type: str
    rule_matched: str
    high_risk_count: int = 0
    high_risk_ratio: float = 0.0
    category_summary: dict = Field(default_factory=dict)
    top_platforms: dict = Field(default_factory=dict)
    suggestions: list = Field(default_factory=list)
