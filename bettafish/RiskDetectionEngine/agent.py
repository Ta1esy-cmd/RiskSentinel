import asyncio
import logging
import os
import uuid

from .config import risk_settings
from .llm.client import LLMClient
from .engines.rumor.engine import RumorDetectionEngine
from .engines.cyberbullying.engine import CyberbullyingDetectionEngine
from .engines.improper_speech.engine import ImproperSpeechEngine
from .engines.privacy_leak.engine import PrivacyLeakDetectionEngine
from .fusion.tag_fusion import TagFusion
from .masking import mask_text
from .decision.decision_tree import RiskDecisionTree
from .db.accessor import (
    fetch_content_by_topic, fetch_comments_by_topic,
    create_task, update_task, write_detection_result, write_decision
)
from .state import StandardInput, ContentRiskRecord
from .tools.registry import setup_default_tools

logger = logging.getLogger(__name__)


class RiskDetectionAgent:
    def __init__(self):
        self.llm = LLMClient(
            api_key=risk_settings.RISK_ENGINE_API_KEY,
            model_name=risk_settings.RISK_ENGINE_MODEL_NAME,
            base_url=risk_settings.RISK_ENGINE_BASE_URL,
            # 分析引擎每条都是短问答+JSON（响应 5-30s），用 120s 短超时；
            # 单条卡死 2 分钟即超时走降级，不会拖垮并发批次。
            # ReportEngine 万字生成不传此参数，仍用 LLM_REQUEST_TIMEOUT 默认 1800s。
            timeout=float(os.getenv("RISK_LLM_TIMEOUT") or "120"),
        )
        self.tools = setup_default_tools()

        config = {
            "threshold": risk_settings.RISK_THRESHOLD,
        }

        self.rumor_engine = RumorDetectionEngine(self.llm, config, self.tools)
        self.cyberbullying_engine = CyberbullyingDetectionEngine(self.llm, config)
        self.improper_engine = ImproperSpeechEngine(self.llm, config)
        self.privacy_engine = PrivacyLeakDetectionEngine(self.llm, config)

        self.fusion = TagFusion()
        self.decision_tree = RiskDecisionTree(threshold=risk_settings.RISK_THRESHOLD)

    async def analyze_topic(self, topic: str, max_items: int = 50,
                            include_comments: bool = True,
                            progress_callback=None) -> dict:
        task_id = str(uuid.uuid4())[:8]
        logger.info("[RiskAgent] 开始分析任务 task_id=%s topic=%s", task_id, topic)

        await create_task(task_id, topic)

        items = await fetch_content_by_topic(topic, limit=max_items)
        if include_comments:
            comments = await fetch_comments_by_topic(topic, limit=max_items)
            items.extend(comments)

        total = len(items)
        await update_task(task_id, {"total_items": total, "status": "running"})

        if total == 0:
            await update_task(task_id, {"status": "completed", "processed_items": 0})
            return {"task_id": task_id, "total_items": 0, "decision": None, "results": []}

        all_fusion_results = []

        # 并发处理（保守：同时最多 4 条 item，避免 deepseek 并发限流）。
        # 检测/融合/判定逻辑与原串行版完全一致，仅把逐条 for 改为并发执行；
        # 结果按 source_id 写库，decision_tree.evaluate_batch 只看聚合统计
        # （触发占比/最高分/触发条数），与处理顺序无关，故判定结果不变。
        sem = asyncio.Semaphore(int(os.getenv("RISK_ANALYZE_CONCURRENCY") or "4"))
        progress_lock = asyncio.Lock()
        processed_counter = {"count": 0}

        async def _tick():
            """进度计数 +1；每 5 条或末条才写库，减少约 80% DB 往返。
            锁内完成计数与「是否上报」判定（基于同一 processed），锁外写库，
            避免并发 update_task 乱序写入导致进度回退。"""
            async with progress_lock:
                processed_counter["count"] += 1
                processed = processed_counter["count"]
                should_report = (processed % 5 == 0 or processed == total)
            if should_report:
                await update_task(task_id, {"processed_items": processed})
            return processed

        async def process_one(item):
            async with sem:
                input_data = StandardInput(
                    source_id=str(item.get("id", "")),
                    text=f"{item.get('title', '')} {item.get('content', '')}",
                    source_table=item.get("source_table", ""),
                    platform=item.get("source_table", "").split("_")[0],
                    metadata=item.get("metadata", {})
                )

                try:
                    rumor_result, cyber_result, improper_result, privacy_result = await asyncio.gather(
                        self.rumor_engine.detect(input_data),
                        self.cyberbullying_engine.detect(input_data),
                        self.improper_engine.detect(input_data),
                        self.privacy_engine.detect(input_data)
                    )
                except Exception as e:
                    logger.error("[RiskAgent] 多引擎检测异常 item=%s error=%s", input_data.source_id, e)
                    await _tick()
                    return None

                fusion_result = self.fusion.fuse({
                    "rumor": rumor_result,
                    "cyberbullying": cyber_result,
                    "improper_speech": improper_result,
                    "privacy_leak": privacy_result,
                })

                workflow_trace = [
                    {
                        "step": "normalize_input",
                        "status": "completed",
                        "source_table": input_data.source_table,
                        "platform": input_data.platform,
                    },
                    {
                        "step": "parallel_detection",
                        "status": "completed",
                        "engines": {
                            "rumor": rumor_result.triggered,
                            "cyberbullying": cyber_result.triggered,
                            "improper_speech": improper_result.triggered,
                            "privacy_leak": privacy_result.triggered,
                        },
                    },
                    {
                        "step": "tag_fusion",
                        "status": "completed",
                        "risk_tags": fusion_result["risk_tags"],
                        "overall_harmfulness": fusion_result["overall_harmfulness"],
                    },
                    {
                        "step": "decision_ready",
                        "status": "completed",
                        "verdict": self._verdict(fusion_result["overall_harmfulness"]),
                    },
                ]

                record = ContentRiskRecord(
                    task_id=task_id,
                    source_table=input_data.source_table,
                    source_id=input_data.source_id,
                    content_text=mask_text(input_data.text),
                    platform=input_data.platform,
                    rumor_confidence=rumor_result.confidence,
                    cyberbullying_confidence=cyber_result.confidence,
                    improper_confidence=improper_result.confidence,
                    privacy_leak_confidence=privacy_result.confidence,
                    risk_tags=fusion_result["risk_tags"],
                    risk_tags_en=fusion_result["risk_tags_en"],
                    dominant_tag=fusion_result["dominant_tag"],
                    overall_harmfulness=fusion_result["overall_harmfulness"],
                    violation_segments=fusion_result["violation_segments"],
                    judgment_basis=str(fusion_result["tag_details"]),
                    verdict=self._verdict(fusion_result["overall_harmfulness"]),
                    multi_label=fusion_result["multi_label"],
                    fusion_detail=fusion_result,
                    workflow_trace=workflow_trace,
                    rumor_detail=rumor_result.raw_output,
                    cyberbullying_detail=cyber_result.raw_output,
                    improper_detail=improper_result.raw_output,
                    privacy_leak_detail=privacy_result.raw_output,
                )

                try:
                    await write_detection_result(record.model_dump())
                except Exception as e:
                    logger.error("[RiskAgent] 写入检测记录失败: %s", e)

                record_dict = record.model_dump()
                processed = await _tick()
                if progress_callback:
                    progress_callback(processed, total, record_dict)
                return record_dict

        results = await asyncio.gather(*[process_one(item) for item in items])
        all_fusion_results = [r for r in results if r is not None]

        decision = self.decision_tree.evaluate_batch(all_fusion_results)

        try:
            await write_decision(task_id, decision.model_dump())
        except Exception as e:
            logger.error("[RiskAgent] 写入决策结果失败: %s", e)

        await update_task(task_id, {
            "status": "completed",
            "high_risk_count": decision.high_risk_count,
            "risk_level": decision.risk_level,
            "risk_color": decision.risk_color,
            "rule_matched": decision.rule_matched,
            "report_triggered": decision.trigger_report
        })

        logger.info("[RiskAgent] 任务完成 task_id=%s risk_level=%s", task_id, decision.risk_level)

        return {
            "task_id": task_id,
            "total_items": total,
            "decision": decision.model_dump(),
        }

    @staticmethod
    def _verdict(harmfulness: float) -> str:
        if harmfulness >= 0.9:
            return "极高风险"
        if harmfulness >= 0.7:
            return "高风险"
        if harmfulness >= 0.4:
            return "中风险"
        return "低风险"
