"""
Report Engine状态管理
定义报告生成过程中的简化状态数据结构，支持暂停/继续的检查点持久化
"""

from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List
import json
import os
import tempfile
from datetime import datetime
from loguru import logger


@dataclass
class ReportMetadata:
    """简化的报告元数据"""
    query: str = ""
    template_used: str = ""
    generation_time: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())

    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "template_used": self.template_used,
            "generation_time": self.generation_time,
            "timestamp": self.timestamp
        }


@dataclass
class ReportCheckpoint:
    """
    报告生成检查点，保存每个阶段完成后的中间结果。

    检查点覆盖以下阶段:
      - template_selected: 模板选择完成
      - layout_designed: 文档布局设计完成
      - word_plan_ready: 篇幅规划完成
      - chapter_generating: 章节逐个生成中（记录已完成/剩余章节信息）
      - chapters_compiled: 全部章节完成，准备装订
    """
    stage: str = ""
    report_id: str = ""
    query: str = ""

    input_reports: List[str] = field(default_factory=list)
    forum_logs: str = ""
    custom_template: str = ""

    template_result: Dict[str, Any] = field(default_factory=dict)
    sections: List[Dict[str, Any]] = field(default_factory=list)
    layout_design: Dict[str, Any] = field(default_factory=dict)
    word_plan: Dict[str, Any] = field(default_factory=dict)
    template_overview: Dict[str, Any] = field(default_factory=dict)
    generation_context: Dict[str, Any] = field(default_factory=dict)
    manifest_meta: Dict[str, Any] = field(default_factory=dict)
    run_dir: str = ""

    completed_chapter_ids: List[str] = field(default_factory=list)
    remaining_sections: List[Dict[str, Any]] = field(default_factory=list)
    completed_chapters: List[Dict[str, Any]] = field(default_factory=list)

    progress: int = 0
    total_chapters: int = 0
    completed_chapter_count: int = 0
    paused_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "stage": self.stage,
            "report_id": self.report_id,
            "query": self.query,
            "input_reports": self.input_reports,
            "forum_logs": self.forum_logs,
            "custom_template": self.custom_template,
            "template_result": self.template_result,
            "sections": self.sections,
            "layout_design": self.layout_design,
            "word_plan": self.word_plan,
            "template_overview": self.template_overview,
            "generation_context": self.generation_context,
            "manifest_meta": self.manifest_meta,
            "run_dir": self.run_dir,
            "completed_chapter_ids": self.completed_chapter_ids,
            "remaining_sections": self.remaining_sections,
            "completed_chapters": self.completed_chapters,
            "progress": self.progress,
            "total_chapters": self.total_chapters,
            "completed_chapter_count": self.completed_chapter_count,
            "paused_at": self.paused_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ReportCheckpoint":
        return cls(
            stage=data.get("stage", ""),
            report_id=data.get("report_id", ""),
            query=data.get("query", ""),
            input_reports=data.get("input_reports", []),
            forum_logs=data.get("forum_logs", ""),
            custom_template=data.get("custom_template", ""),
            template_result=data.get("template_result", {}),
            sections=data.get("sections", []),
            layout_design=data.get("layout_design", {}),
            word_plan=data.get("word_plan", {}),
            template_overview=data.get("template_overview", {}),
            generation_context=data.get("generation_context", {}),
            manifest_meta=data.get("manifest_meta", {}),
            run_dir=data.get("run_dir", ""),
            completed_chapter_ids=data.get("completed_chapter_ids", []),
            remaining_sections=data.get("remaining_sections", []),
            completed_chapters=data.get("completed_chapters", []),
            progress=data.get("progress", 0),
            total_chapters=data.get("total_chapters", 0),
            completed_chapter_count=data.get("completed_chapter_count", 0),
            paused_at=data.get("paused_at", ""),
        )


@dataclass
class ReportState:
    """
    报告状态管理。

    存储任务基本信息、输入、输出与元数据，供Agent与Flask层共享。
    支持暂停/继续的检查点机制。
    """
    task_id: str = ""
    query: str = ""
    status: str = "pending"

    query_engine_report: str = ""
    media_engine_report: str = ""
    insight_engine_report: str = ""
    forum_logs: str = ""

    selected_template: str = ""
    html_content: str = ""

    metadata: ReportMetadata = field(default_factory=ReportMetadata)

    checkpoint: Optional[ReportCheckpoint] = field(default=None)
    error_message: str = ""

    def __post_init__(self):
        if not self.task_id:
            self.task_id = f"report_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.metadata.query = self.query

    def mark_processing(self):
        self.status = "processing"

    def mark_completed(self):
        self.status = "completed"

    def mark_paused(self):
        self.status = "paused"

    def mark_failed(self, error_message: str = ""):
        self.status = "failed"
        self.error_message = error_message

    def is_completed(self) -> bool:
        return self.status == "completed" and bool(self.html_content)

    def is_resumable(self) -> bool:
        return self.checkpoint is not None and self.status == "paused"

    def get_progress(self) -> float:
        if self.status == "completed":
            return 100.0
        elif self.status == "paused" and self.checkpoint:
            return float(self.checkpoint.progress)
        elif self.status == "processing":
            progress = 0.0
            if self.selected_template:
                progress += 30.0
            if self.html_content:
                progress += 70.0
            return progress
        else:
            return 0.0

    def to_dict(self) -> Dict[str, Any]:
        result = {
            "task_id": self.task_id,
            "query": self.query,
            "status": self.status,
            "progress": self.get_progress(),
            "selected_template": self.selected_template,
            "has_html_content": bool(self.html_content),
            "html_content_length": len(self.html_content) if self.html_content else 0,
            "metadata": self.metadata.to_dict(),
            "is_resumable": self.is_resumable(),
            "error_message": self.error_message,
        }
        if self.checkpoint:
            result["checkpoint"] = {
                "stage": self.checkpoint.stage,
                "progress": self.checkpoint.progress,
                "total_chapters": self.checkpoint.total_chapters,
                "completed_chapter_count": self.checkpoint.completed_chapter_count,
                "paused_at": self.checkpoint.paused_at,
                "report_id": self.checkpoint.report_id,
            }
        return result

    def save_checkpoint(self, checkpoint_dir: str) -> str:
        if not self.checkpoint:
            return ""
        os.makedirs(checkpoint_dir, exist_ok=True)
        filepath = os.path.join(checkpoint_dir, f"checkpoint_{self.task_id}.json")
        try:
            data = {
                "task_id": self.task_id,
                "query": self.query,
                "status": self.status,
                "metadata": self.metadata.to_dict(),
                "checkpoint": self.checkpoint.to_dict(),
            }
            # 原子写入：先写临时文件再替换，防止崩溃导致检查点损坏
            tmp_fd, tmp_path = tempfile.mkstemp(
                dir=checkpoint_dir, suffix='.tmp', prefix='.ckpt_'
            )
            try:
                with os.fdopen(tmp_fd, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, filepath)
            except Exception:
                # 写入失败时清理临时文件
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
                raise
            logger.info(f"检查点已保存: {filepath}")
            return filepath
        except Exception as e:
            logger.error(f"保存检查点失败: {e}")
            return ""

    @classmethod
    def load_checkpoint(cls, filepath: str) -> Optional["ReportState"]:
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            state = cls(
                task_id=data.get("task_id", ""),
                query=data.get("query", ""),
                status="paused",
            )

            metadata_data = data.get("metadata", {})
            state.metadata.template_used = metadata_data.get("template_used", "")
            state.metadata.generation_time = metadata_data.get("generation_time", 0.0)

            checkpoint_data = data.get("checkpoint")
            if checkpoint_data:
                state.checkpoint = ReportCheckpoint.from_dict(checkpoint_data)

            logger.info(f"检查点已加载: {filepath}, 阶段={state.checkpoint.stage if state.checkpoint else 'N/A'}")
            return state
        except json.JSONDecodeError as e:
            logger.error(f"检查点文件JSON格式损坏 ({filepath}): {e}")
            raise ValueError(f"检查点文件JSON格式损坏: {filepath} — {e}") from e
        except FileNotFoundError:
            logger.error(f"检查点文件不存在: {filepath}")
            raise FileNotFoundError(f"检查点文件不存在: {filepath}")
        except Exception as e:
            logger.error(f"加载检查点失败 ({filepath}): {type(e).__name__}: {e}")
            raise ValueError(f"加载检查点失败 ({filepath}): {type(e).__name__}: {e}") from e

    def save_to_file(self, file_path: str):
        try:
            state_data = self.to_dict()
            state_data.pop("html_content", None)
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(state_data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"保存状态文件失败: {str(e)}")

    @classmethod
    def load_from_file(cls, file_path: str) -> Optional["ReportState"]:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            state = cls(
                task_id=data.get("task_id", ""),
                query=data.get("query", ""),
                status=data.get("status", "pending"),
                selected_template=data.get("selected_template", "")
            )
            metadata_data = data.get("metadata", {})
            state.metadata.template_used = metadata_data.get("template_used", "")
            state.metadata.generation_time = metadata_data.get("generation_time", 0.0)
            return state
        except Exception as e:
            print(f"加载状态文件失败: {str(e)}")
            return None


def list_available_checkpoints(checkpoint_dir: str) -> List[Dict[str, Any]]:
    if not os.path.exists(checkpoint_dir):
        return []
    results = []
    for filename in os.listdir(checkpoint_dir):
        if not filename.startswith("checkpoint_") or not filename.endswith(".json"):
            continue
        filepath = os.path.join(checkpoint_dir, filename)
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
            ckpt = data.get("checkpoint", {})
            results.append({
                "filepath": filepath,
                "filename": filename,
                "task_id": data.get("task_id", ""),
                "query": data.get("query", ""),
                "stage": ckpt.get("stage", ""),
                "progress": ckpt.get("progress", 0),
                "total_chapters": ckpt.get("total_chapters", 0),
                "completed_chapter_count": ckpt.get("completed_chapter_count", 0),
                "paused_at": ckpt.get("paused_at", ""),
                "report_id": ckpt.get("report_id", ""),
            })
        except Exception:
            continue
    results.sort(key=lambda x: x.get("paused_at", ""), reverse=True)
    return results
