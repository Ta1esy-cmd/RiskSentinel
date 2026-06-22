"""
BaseDetectionEngine - 4-level chain pattern for risk detection.

Level 1: Rule-based fast filter
Level 2: Dictionary / semantic detection
Level 3: Context-aware verification via LLM
Level 4: Cumulative calibration and adjustment
"""

import logging
from abc import ABC, abstractmethod

from RiskDetectionEngine.state import StandardInput, EngineOutput

logger = logging.getLogger(__name__)


class BaseDetectionEngine(ABC):
    """Abstract base class for all risk detection engines.

    Subclasses must implement the four detection levels and declare an
    ``engine_name``.  The public entry point is :meth:`detect` which runs
    the 4-level chain and produces an :class:`EngineOutput`.
    """

    def __init__(self, llm_client, config: dict):
        self.llm = llm_client
        self.config = config
        self.threshold = config.get("threshold", 0.65)

    # ------------------------------------------------------------------
    # Abstract contract
    # ------------------------------------------------------------------

    @property
    @abstractmethod
    def engine_name(self) -> str:
        """Unique identifier for this engine (e.g. 'cyberbullying')."""

    @abstractmethod
    async def level1_rule_filter(self, data: StandardInput) -> dict:
        """Level 1 - Fast rule-based pre-filter.

        Returns a dict that must at least contain a ``skip`` key (bool).
        If ``skip`` is True the remaining levels are skipped.
        """

    @abstractmethod
    async def level2_llm_detect(self, data: StandardInput, lv1: dict) -> dict:
        """Level 2 - Dictionary / semantic detection.

        Receives the Level-1 result and returns a dict with detection
        details (matched words, scores, segments, etc.).
        """

    @abstractmethod
    async def level3_context_verify(self, data: StandardInput, lv1: dict, lv2: dict) -> dict:
        """Level 3 - Context-aware verification (typically LLM-backed).

        Returns a dict with contextual analysis such as bullying likelihood,
        suspicious segments, and confidence.
        """

    @abstractmethod
    def level4_calibration(self, data: StandardInput, lv1: dict, lv2: dict, lv3: dict) -> dict:
        """Level 4 - Cumulative calibration / adjustment (pure rules).

        Returns a dict with an ``adjustment`` value and a
        ``calibration_note``.
        """

    # ------------------------------------------------------------------
    # Concrete public API
    # ------------------------------------------------------------------

    async def detect(self, input_data: StandardInput) -> EngineOutput:
        """Run the full 4-level detection chain and return an EngineOutput."""
        logger.info(
            "[%s] Starting detection for source_id=%s",
            self.engine_name,
            input_data.source_id,
        )

        # Level 1 ----------------------------------------------------------
        lv1 = await self.level1_rule_filter(input_data)
        logger.debug("[%s] Level 1 result: %s", self.engine_name, lv1)

        if lv1.get("skip", False):
            logger.info("[%s] Level 1 skip=True, returning early.", self.engine_name)
            return EngineOutput(
                engine_name=self.engine_name,
                confidence=0.0,
                triggered=False,
                level1_result=lv1,
                judgment_basis="规则初筛未触发",
                raw_output={"lv1": lv1},
            )

        # Level 2 ----------------------------------------------------------
        lv2 = await self.level2_llm_detect(input_data, lv1)
        logger.debug("[%s] Level 2 result: %s", self.engine_name, lv2)

        # Level 3 ----------------------------------------------------------
        lv3 = await self.level3_context_verify(input_data, lv1, lv2)
        logger.debug("[%s] Level 3 result: %s", self.engine_name, lv3)

        # Level 4 ----------------------------------------------------------
        lv4 = self.level4_calibration(input_data, lv1, lv2, lv3)
        logger.debug("[%s] Level 4 result: %s", self.engine_name, lv4)

        # Fusion -----------------------------------------------------------
        confidence = self._fuse_confidence(lv1, lv2, lv3, lv4)

        # Evidence collection -----------------------------------------------
        violations = self._extract_violations(lv2, lv3)
        judgment = self._build_judgment(lv1, lv2, lv3, lv4)

        output = EngineOutput(
            engine_name=self.engine_name,
            confidence=round(confidence, 4),
            triggered=confidence >= self.threshold,
            level1_result=lv1,
            level2_result=lv2,
            level3_result=lv3,
            level4_result=lv4,
            violation_segments=violations,
            judgment_basis=judgment,
            raw_output={"lv1": lv1, "lv2": lv2, "lv3": lv3, "lv4": lv4},
        )

        logger.info(
            "[%s] Detection complete. confidence=%.4f triggered=%s",
            self.engine_name,
            output.confidence,
            output.triggered,
        )
        return output

    # ------------------------------------------------------------------
    # Helper methods (overridable by subclasses)
    # ------------------------------------------------------------------

    def _fuse_confidence(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> float:
        """Weighted confidence fusion across the four levels.

        Formula: base*0.2 + semantic*0.5 + context_adj*0.3 + calibrate*0.2
        """
        base_score = float(lv1.get("initial_score", 0.0))
        semantic_score = float(lv2.get("initial_score", 0.0))
        context_score = float(lv3.get("bullying_likelihood", 0.0))
        calibration_adj = float(lv4.get("adjustment", 0.0))

        fused = (
            base_score * 0.2
            + semantic_score * 0.5
            + context_score * 0.3
            + calibration_adj * 0.2
        )
        # Clamp to [0, 1]
        return max(0.0, min(1.0, fused))

    def _extract_violations(self, lv2: dict, lv3: dict) -> list:
        """Collect violation / suspicious segments from levels 2 and 3."""
        segments: list = []

        # Level 2 may provide suspicious_segments or matched_words
        lv2_segments = lv2.get("suspicious_segments", [])
        if isinstance(lv2_segments, list):
            segments.extend(lv2_segments)

        lv2_matched = lv2.get("matched_words", {})
        if isinstance(lv2_matched, dict):
            for severity, words in lv2_matched.items():
                if isinstance(words, list) and words:
                    segments.append(
                        {"source": "dictionary", "severity": severity, "words": words}
                    )

        # Level 3 provides conflict_segments and suspicious_segments
        lv3_conflict = lv3.get("conflict_segments", [])
        if isinstance(lv3_conflict, list):
            segments.extend(lv3_conflict)

        lv3_sus = lv3.get("suspicious_segments", [])
        if isinstance(lv3_sus, list):
            segments.extend(lv3_sus)

        return segments

    def _build_judgment(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> str:
        """Build a human-readable judgment basis from all levels."""
        parts: list[str] = []

        # Level 1
        if lv1.get("has_target"):
            target_desc = lv1.get("target_description", "")
            target_type = lv1.get("target_type", "")
            parts.append(
                f"[L1] 检测到攻击目标(target_type={target_type}): {target_desc}"
            )
        if lv1.get("is_self_mockery"):
            parts.append("[L1] 文本包含自嘲特征")

        # Level 2
        severity = lv2.get("severity", "")
        if severity:
            parts.append(f"[L2] 字典匹配严重程度: {severity}")
        pii = lv2.get("pii_detected", {})
        if pii:
            parts.append(f"[L2] PII检测结果: {pii}")
        lv2_score = lv2.get("initial_score", 0.0)
        if lv2_score > 0:
            parts.append(f"[L2] 字典匹配初始分数: {lv2_score}")

        # Level 3
        bullying_type = lv3.get("bullying_type", "")
        if bullying_type:
            parts.append(f"[L3] 欺凌类型: {bullying_type}")
        likelihood = lv3.get("bullying_likelihood", 0.0)
        parts.append(f"[L3] 欺凌可能性: {likelihood}")
        reasoning = lv3.get("reasoning", "")
        if reasoning:
            parts.append(f"[L3] 分析推理: {reasoning}")

        # Level 4
        cal_note = lv4.get("calibration_note", "")
        if cal_note:
            parts.append(f"[L4] 校准说明: {cal_note}")
        adj = lv4.get("adjustment", 0.0)
        parts.append(f"[L4] 累积校准调整: +{adj}")

        return "; ".join(parts) if parts else "未发现明显风险特征"
