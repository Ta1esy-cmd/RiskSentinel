"""
CyberbullyingDetectionEngine - Concrete engine implementing the 4-level
cyberbullying detection pipeline.

Level 1: LLM-based target detection (filter self-mockery / normal complaints)
Level 2: Aggressive dictionary + PII regex matching (pure rules)
Level 3: LLM-based context verification (direct abuse, implicit attack, mob, group)
Level 4: Cumulative calibration (pure rules)
"""

import logging
from typing import Dict, Any

from RiskDetectionEngine.engines.base import BaseDetectionEngine
from RiskDetectionEngine.state import StandardInput
from RiskDetectionEngine.engines.cyberbullying.target_detect import level1_target_detect
from RiskDetectionEngine.engines.cyberbullying.dictionary import level2_dictionary_check
from RiskDetectionEngine.engines.cyberbullying.context_check import level3_context_check
from RiskDetectionEngine.engines.cyberbullying.cumulative import level4_cumulative_calibrate

logger = logging.getLogger(__name__)


class CyberbullyingDetectionEngine(BaseDetectionEngine):
    """4-level cyberbullying detection engine.

    Orchestrates the detection pipeline:
        L1 - LLM target detection (async)
        L2 - Dictionary + PII rules (sync)
        L3 - LLM context verification (async)
        L4 - Cumulative calibration rules (sync)
    """

    engine_name = "cyberbullying"

    def __init__(self, llm_client, config: dict):
        """Initialize the cyberbullying detection engine.

        Args:
            llm_client: An instance of LLMClient for async LLM calls.
            config: Configuration dict. Recognized keys:
                - threshold (float): Detection confidence threshold.
                    Defaults to 0.65.
                - Any additional engine-specific settings.
        """
        super().__init__(llm_client, config)

    # ------------------------------------------------------------------
    # Level 1: LLM-based target detection
    # ------------------------------------------------------------------

    async def level1_rule_filter(self, data: StandardInput) -> Dict[str, Any]:
        """Detect attack targets using LLM, filtering self-mockery.

        Delegates to :func:`level1_target_detect`.
        """
        context = data.metadata.get("context", "")
        result = await level1_target_detect(self.llm, data.text, context)
        return result

    # ------------------------------------------------------------------
    # Level 2: Dictionary + PII detection (pure rules)
    # ------------------------------------------------------------------

    async def level2_llm_detect(
        self,
        data: StandardInput,
        lv1: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Aggressive dictionary and PII regex matching.

        Despite the method name (inherited from the base class contract),
        this level uses pure rule-based detection, not LLM.

        Delegates to :func:`level2_dictionary_check`.
        """
        result = level2_dictionary_check(data.text)

        # Enrich result with level 1 target info for downstream use
        result["target_type"] = lv1.get("target_type", "none")
        result["has_target"] = lv1.get("has_target", False)

        return result

    # ------------------------------------------------------------------
    # Level 3: LLM-based context verification
    # ------------------------------------------------------------------

    async def level3_context_verify(
        self,
        data: StandardInput,
        lv1: Dict[str, Any],
        lv2: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Context-aware cyberbullying verification via LLM.

        Delegates to :func:`level3_context_check`.
        """
        context = data.metadata.get("context", "")
        result = await level3_context_check(
            llm_client=self.llm,
            text=data.text,
            context=context,
            target_info=lv1,
            lv2=lv2,
        )
        return result

    # ------------------------------------------------------------------
    # Level 4: Cumulative calibration (pure rules)
    # ------------------------------------------------------------------

    def level4_calibration(
        self,
        data: StandardInput,
        lv1: Dict[str, Any],
        lv2: Dict[str, Any],
        lv3: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Cumulative calibration based on aggregated signals.

        Delegates to :func:`level4_cumulative_calibrate`.
        """
        result = level4_cumulative_calibrate(data, lv1, lv2, lv3)
        return result

    # ------------------------------------------------------------------
    # Confidence fusion override
    # ------------------------------------------------------------------

    def _fuse_confidence(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> float:
        """网暴信号融合：纯加权和 + 确定性证据保底。

        weighted 权重和 = 0.15+0.5+0.25+0.1 = 1.0（旧基类和为 1.2，系统性
        偏高约 20%；calibration 原裸加不受权重约束，现并入加权 0.1）。

        确定性证据保底：L1/L3 依赖 LLM，宕机时其 0.4 权重归零，会把 L2 字典
        命中的「去死」(0.9) 压到 0.45。当 L2 命中确定性信号(SEVERE /
        PERSONAL_ATTACK / PII 暴露)时，取 weighted 与「L2 字典分本身」的较大值
        ——确定性证据不被 LLM 层稀释，但保底值不超过 L2 分自身（旧实现
        ``semantic + calibration`` 量纲错配，能把 0~1 的分数冲到 1.0）。
        L2 无确定性命中时退化为 weighted，不引入误报。
        """
        base_score = float(lv1.get("initial_score", 0.0))
        semantic_score = float(lv2.get("initial_score", 0.0))
        context_score = float(lv3.get("bullying_likelihood", 0.0))
        calibration_adj = float(lv4.get("adjustment", 0.0))

        weighted = (
            base_score * 0.15
            + semantic_score * 0.5
            + context_score * 0.25
            + calibration_adj * 0.1
        )

        if self._has_deterministic_signal(lv2):
            # 确定性证据不被 LLM 层稀释：保底取 L2 字典分本身（不超自身）。
            return max(weighted, semantic_score)
        return max(0.0, min(1.0, weighted))

    @staticmethod
    def _has_deterministic_signal(lv2: dict) -> bool:
        """L2 是否命中确定性攻击信号（规则无歧义，不应被 LLM 稀释）。

        PII 暴露不再计入：PII 属隐私泄露范畴，由隐私引擎处理，避免"留个
        手机号"等正常内容被当网暴确定性信号跨域误判。
        """
        severity = lv2.get("severity", "")
        if severity in ("SEVERE", "PERSONAL_ATTACK"):
            return True
        # MILD_ATTACK（日常贬义词）/ SARCASM（阴阳怪气）歧义较大，走 LLM 验证。
        return False
