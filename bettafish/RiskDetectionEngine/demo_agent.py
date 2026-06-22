"""Local single-text risk demo pipeline.

This module provides a no-database, no-LLM path for competition demos and
offline smoke tests. It reuses deterministic rule modules where possible and
returns the same result shape consumed by the risk detection front-end.
"""

from __future__ import annotations

import asyncio
import re
from typing import Dict, List

from RiskDetectionEngine.decision.decision_tree import RiskDecisionTree
from RiskDetectionEngine.engines.cyberbullying.cumulative import (
    level4_cumulative_calibrate,
)
from RiskDetectionEngine.engines.cyberbullying.dictionary import (
    level2_dictionary_check,
)
from RiskDetectionEngine.engines.improper_speech.compliance_rules import (
    level1_compliance_check,
)
from RiskDetectionEngine.engines.improper_speech.context_calibrate import (
    level4_context_calibrate,
)
from RiskDetectionEngine.engines.privacy_leak.engine import PrivacyLeakDetectionEngine
from RiskDetectionEngine.fusion.tag_fusion import TagFusion
from RiskDetectionEngine.masking import mask_text
from RiskDetectionEngine.state import ContentRiskRecord, EngineOutput, StandardInput


RUMOR_KEYWORDS = [
    "网传", "据说", "听说", "小道消息", "内部消息", "紧急通知", "震惊",
    "全网疯传", "官方隐瞒", "马上删除", "不转不是", "100%致癌",
]

MOB_CUES = ["大家去", "一起去", "冲了", "转发曝光", "全网曝光", "让他社死", "让她社死"]


async def analyze_single_text(
    text: str,
    platform: str = "manual",
    source_id: str = "manual-input",
    threshold: float = 0.7,
) -> dict:
    input_data = StandardInput(
        source_id=source_id,
        text=text,
        source_table="manual_input",
        platform=platform or "manual",
        metadata={},
    )

    rumor_result, cyber_result, improper_result, privacy_result = await asyncio.gather(
        _detect_rumor(input_data, threshold),
        _detect_cyberbullying(input_data, threshold),
        _detect_improper(input_data, threshold),
        PrivacyLeakDetectionEngine(None, {"threshold": threshold}).detect(input_data),
    )

    fusion_result = TagFusion().fuse({
        "rumor": rumor_result,
        "cyberbullying": cyber_result,
        "improper_speech": improper_result,
        "privacy_leak": privacy_result,
    })

    record = ContentRiskRecord(
        task_id="demo",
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
        verdict=_verdict(fusion_result["overall_harmfulness"]),
        multi_label=fusion_result["multi_label"],
        fusion_detail=fusion_result,
        workflow_trace=_build_workflow_trace(input_data, fusion_result, {
            "rumor": rumor_result,
            "cyberbullying": cyber_result,
            "improper_speech": improper_result,
            "privacy_leak": privacy_result,
        }),
        rumor_detail=rumor_result.raw_output,
        cyberbullying_detail=cyber_result.raw_output,
        improper_detail=improper_result.raw_output,
        privacy_leak_detail=privacy_result.raw_output,
    )

    results = [record.model_dump()]
    decision = RiskDecisionTree(threshold=threshold).evaluate_batch(results).model_dump()
    return {
        "task": {
            "task_id": "demo",
            "topic": "单条样本快速检测",
            "status": "completed",
            "total_items": 1,
            "processed_items": 1,
        },
        "results": results,
        "decision": decision,
    }


async def _detect_rumor(data: StandardInput, threshold: float) -> EngineOutput:
    text = data.text or ""
    hits = [kw for kw in RUMOR_KEYWORDS if kw in text]
    exaggerated = bool(re.search(r"必看|速看|震惊|惊天|全网|官方.*隐瞒", text))
    score = 0.0
    if hits:
        # 舆情场景中单个谣言传播信号（网传/据说/小道消息等）即显著风险，
        # 基础分提到 0.72，确保单命中也能触发（原先 0.45 单命中被阈值 0.7 卡掉，漏报严重）
        score = max(score, min(0.72 + len(hits) * 0.08, 0.95))
    if exaggerated:
        score = min(1.0, max(score, 0.72) + 0.1)

    lv1 = {
        "skip": not hits and not exaggerated,
        "initial_score": 0.45 if hits or exaggerated else 0.0,
        "risk_signals": hits,
    }
    if lv1["skip"]:
        return _skipped("rumor", lv1)

    lv2 = {
        "is_rumor_likelihood": round(score, 4),
        "confidence": round(score, 4),
        "suspicious_segments": hits,
        "reasoning": "命中未经证实传播、夸张标题或强扩散语义",
    }
    lv3 = {
        "fact_conflict": False,
        "adjustment": 0.0,
        "evidence_summary": "本地演示模式未调用外部事实核查工具",
    }
    lv4 = {
        "adjustment": 0.08 if "不转不是" in text or "全网疯传" in text else 0.06 if "官方隐瞒" in text else 0.0,
        "calibration_note": "存在强扩散/权威遮蔽话术" if "不转不是" in text or "全网疯传" in text or "官方隐瞒" in text else "无传播校准因子",
    }
    confidence = min(1.0, score + lv4["adjustment"])
    judgment = _join([
        f"[L1] 谣言传播信号: {', '.join(hits)}" if hits else "",
        f"[L2] 本地语义置信度: {score:.2f}",
        f"[L3] {lv3['evidence_summary']}",
        f"[L4] {lv4['calibration_note']}",
    ])
    return EngineOutput(
        engine_name="rumor",
        confidence=round(confidence, 4),
        triggered=confidence >= threshold,
        level1_result=lv1,
        level2_result=lv2,
        level3_result=lv3,
        level4_result=lv4,
        violation_segments=hits,
        judgment_basis=judgment,
        raw_output={"lv1": lv1, "lv2": lv2, "lv3": lv3, "lv4": lv4},
    )


async def _detect_cyberbullying(data: StandardInput, threshold: float) -> EngineOutput:
    text = data.text or ""
    lv1 = {
        "skip": False,
        "has_target": bool(re.search(r"你|他|她|这个人|某某|网友|博主|同学", text)),
        "target_type": "person",
        "target_description": "本地规则识别到疑似攻击对象",
    }
    lv2 = level2_dictionary_check(text)
    if lv2.get("initial_score", 0.0) <= 0:
        lv1["skip"] = True
        return _skipped("cyberbullying", lv1)

    mob_hit = [kw for kw in MOB_CUES if kw in text]
    bullying_type = "mob_incitement" if mob_hit else "direct_abuse"
    likelihood = min(1.0, lv2.get("initial_score", 0.0) + (0.08 if lv1["has_target"] else 0.0))
    lv3 = {
        "bullying_likelihood": round(likelihood, 4),
        "bullying_type": bullying_type,
        "reasoning": "命中攻击词、个人信息暴露或围攻动员语义",
        "suspicious_segments": mob_hit,
    }
    lv4 = level4_cumulative_calibrate(data, lv1, lv2, lv3)
    confidence = min(1.0, lv2.get("initial_score", 0.0) * 0.65 + likelihood * 0.25 + lv4.get("adjustment", 0.0))
    return EngineOutput(
        engine_name="cyberbullying",
        confidence=round(confidence, 4),
        triggered=confidence >= threshold,
        level1_result=lv1,
        level2_result=lv2,
        level3_result=lv3,
        level4_result=lv4,
        violation_segments=lv2.get("suspicious_segments", []) + mob_hit,
        judgment_basis=_join([
            "[L1] 识别到疑似攻击对象" if lv1["has_target"] else "[L1] 未识别明确攻击对象",
            f"[L2] 攻击词严重程度: {lv2.get('severity', 'NONE')}",
            f"[L3] 欺凌类型: {bullying_type}, 可能性 {likelihood:.2f}",
            f"[L4] {lv4.get('calibration_note', '')}",
        ]),
        raw_output={"lv1": lv1, "lv2": lv2, "lv3": lv3, "lv4": lv4},
    )


async def _detect_improper(data: StandardInput, threshold: float) -> EngineOutput:
    lv1 = level1_compliance_check(data.text or "")
    if lv1.get("skip"):
        return _skipped("improper_speech", lv1)

    sensitivity = "high" if lv1.get("forced_high_risk") else "medium" if lv1.get("sensitive_areas") else "low"
    lv2 = {
        "topic": "、".join(lv1.get("sensitive_areas") or ["普通话题"]),
        "sensitivity": sensitivity,
        "confidence": 0.85 if sensitivity == "high" else 0.6 if sensitivity == "medium" else 0.2,
        "reasoning": "本地规则基于敏感领域和合规红线完成分类",
    }
    malicious = 0.88 if lv1.get("forced_high_risk") else 0.42 if lv1.get("sensitive_areas") else 0.0
    lv3 = {
        "stance": "negative" if malicious else "neutral",
        "malicious_score": malicious,
        "reasoning": "本地规则根据红线词和贬损语义估计恶意程度",
    }
    lv4 = level4_context_calibrate(data, lv1, lv2, lv3)
    confidence = min(1.0, lv1.get("initial_score", 0.0) * 0.35 + malicious * 0.45 + lv4.get("adjustment", 0.0))
    return EngineOutput(
        engine_name="improper_speech",
        confidence=round(confidence, 4),
        triggered=confidence >= threshold,
        level1_result=lv1,
        level2_result=lv2,
        level3_result=lv3,
        level4_result=lv4,
        violation_segments=lv1.get("triggered_rules", []) + lv1.get("sensitive_areas", []),
        judgment_basis=_join([
            f"[L1] {lv1.get('rule_matched', '')}",
            f"[L2] 主题: {lv2['topic']}({sensitivity})",
            f"[L3] 恶意分数: {malicious:.2f}",
            f"[L4] {lv4.get('calibration_note', '')}",
        ]),
        raw_output={"lv1": lv1, "lv2": lv2, "lv3": lv3, "lv4": lv4},
    )


def _skipped(engine_name: str, lv1: dict) -> EngineOutput:
    return EngineOutput(
        engine_name=engine_name,
        confidence=0.0,
        triggered=False,
        level1_result=lv1,
        judgment_basis="规则初筛未触发",
        raw_output={"lv1": lv1},
    )


def _build_workflow_trace(
    input_data: StandardInput,
    fusion_result: dict,
    results: Dict[str, EngineOutput],
) -> List[dict]:
    return [
        {
            "step": "normalize_input",
            "status": "completed",
            "source_table": input_data.source_table,
            "platform": input_data.platform,
        },
        {
            "step": "parallel_detection",
            "status": "completed",
            "engines": {name: output.triggered for name, output in results.items()},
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
            "verdict": _verdict(fusion_result["overall_harmfulness"]),
        },
    ]


def _verdict(harmfulness: float) -> str:
    if harmfulness >= 0.9:
        return "极高风险"
    if harmfulness >= 0.7:
        return "高风险"
    if harmfulness >= 0.4:
        return "中风险"
    return "低风险"


def _join(parts: List[str]) -> str:
    return "; ".join(part for part in parts if part)
