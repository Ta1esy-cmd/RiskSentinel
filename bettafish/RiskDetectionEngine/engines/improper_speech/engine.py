"""
Improper speech (妄评妄议) detection engine.

Implements the 4-level detection pipeline defined by BaseDetectionEngine:
  Level 1 - compliance_rules:    Pure regex / keyword rule screening
  Level 2 - topic_classify:      LLM-based topic & sensitivity classification
  Level 3 - stance_detect:       LLM-based stance & malicious-intent analysis
  Level 4 - context_calibrate:   Deterministic score calibration
"""

import logging

from RiskDetectionEngine.engines.base import BaseDetectionEngine
from RiskDetectionEngine.engines.improper_speech.compliance_rules import (
    level1_compliance_check,
)
from RiskDetectionEngine.engines.improper_speech.topic_classify import (
    level2_topic_classify,
)
from RiskDetectionEngine.engines.improper_speech.stance_detect import (
    level3_stance_detect,
)
from RiskDetectionEngine.engines.improper_speech.context_calibrate import (
    level4_context_calibrate,
)
from RiskDetectionEngine.state import StandardInput

logger = logging.getLogger(__name__)


class ImproperSpeechEngine(BaseDetectionEngine):
    """Detection engine for improper speech (妄评妄议) risks."""

    # BaseDetectionEngine declares engine_name as an abstract property.
    @property
    def engine_name(self) -> str:
        return "improper_speech"

    # ------------------------------------------------------------------
    # Level 1 – Pure rules
    # ------------------------------------------------------------------

    async def level1_rule_filter(self, data: StandardInput) -> dict:
        """Run regex / keyword based compliance rules against *data.text*."""
        return level1_compliance_check(data.text)

    # ------------------------------------------------------------------
    # Level 2 – LLM topic classification
    # ------------------------------------------------------------------

    async def level2_llm_detect(self, data: StandardInput, lv1: dict) -> dict:
        """Classify the topic and sensitivity of *data.text* via the LLM."""
        return await level2_topic_classify(self.llm, data.text, lv1)

    # ------------------------------------------------------------------
    # Level 3 – LLM stance detection
    # ------------------------------------------------------------------

    async def level3_context_verify(
        self, data: StandardInput, lv1: dict, lv2: dict
    ) -> dict:
        """Analyse the author's stance and detect malicious intent."""
        return await level3_stance_detect(self.llm, data.text, lv1, lv2)

    # ------------------------------------------------------------------
    # Level 4 – Deterministic calibration
    # ------------------------------------------------------------------

    def level4_calibration(
        self, data: StandardInput, lv1: dict, lv2: dict, lv3: dict
    ) -> dict:
        """Apply rule-based score calibration based on all prior levels."""
        return level4_context_calibrate(data, lv1, lv2, lv3)

    def _fuse_confidence(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> float:
        """不当言论信号融合：纯加权和，权重和 = 0.2+0.35+0.4+0.05 = 1.0。

        旧实现权重和为 0.9（临界案例分数偏低）、calibration 裸加不受控、
        topic_confidence 弱奖励也裸加可突破上限。现 calibration 并入加权，
        sensitivity(L2 分类) 已含分类判断，移除冗余的 topic_confidence 弱奖励。
        stance(L3 恶意立场) 取最大权重 0.4 —— 不当言论的危害主要来自"敏感
        话题 + 恶意立场"组合，而非单纯命中敏感词（避免中性提及误报）。

        红线保底：L1 命中法律法规禁止性内容(forced_high_risk)时稳定触发，
        不被 L3 立场不确定性稀释。
        """
        rule_score = float(lv1.get("initial_score", 0.0))
        sensitivity_score = {
            "high": 0.75,
            "medium": 0.45,
            "low": 0.15,
        }.get(str(lv2.get("sensitivity", "low")).lower(), 0.15)
        stance_score = float(lv3.get("malicious_score", 0.0))
        calibration_adj = float(lv4.get("adjustment", 0.0))

        fused = (
            rule_score * 0.2
            + sensitivity_score * 0.35
            + stance_score * 0.4
            + calibration_adj * 0.05
        )
        # L1 命中合规红线（法律法规禁止性内容）时明确触发，证据确定性高。
        if lv1.get("forced_high_risk"):
            fused = max(fused, 0.7)
        return max(0.0, min(1.0, fused))

    # ------------------------------------------------------------------
    # Override judgment builder for improper-speech-specific fields
    # ------------------------------------------------------------------

    def _build_judgment(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> str:
        """Produce a human-readable judgment basis using improper-speech keys."""
        parts: list[str] = []

        # Level 1
        rule_matched = lv1.get("rule_matched", "")
        if rule_matched and rule_matched != "未触发规则":
            parts.append(f"[L1] {rule_matched}")
        if lv1.get("sensitive_areas"):
            parts.append(f"[L1] 敏感领域: {', '.join(lv1['sensitive_areas'])}")

        # Level 2
        topic = lv2.get("topic", "")
        sensitivity = lv2.get("sensitivity", "")
        if topic:
            parts.append(f"[L2] 主题: {topic}({sensitivity})")
        lv2_reasoning = lv2.get("reasoning", "")
        if lv2_reasoning:
            parts.append(f"[L2] {lv2_reasoning[:200]}")

        # Level 3
        stance = lv3.get("stance", "")
        if stance:
            parts.append(f"[L3] 立场: {stance}")
        malicious = lv3.get("malicious_score", 0.0)
        if malicious > 0:
            parts.append(f"[L3] 恶意分数: {malicious:.2f}")
        lv3_reasoning = lv3.get("reasoning", "")
        if lv3_reasoning:
            parts.append(f"[L3] {lv3_reasoning[:200]}")

        # Level 4
        cal_note = lv4.get("calibration_note", "")
        if cal_note:
            parts.append(f"[L4] {cal_note}")
        adj = lv4.get("adjustment", 0.0)
        if adj != 0.0:
            parts.append(f"[L4] 校准调整: +{adj}")

        return "; ".join(parts) if parts else "未发现明显风险特征"
