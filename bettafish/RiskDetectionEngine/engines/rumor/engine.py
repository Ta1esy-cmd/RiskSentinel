"""谣言检测引擎 — 串联四级检测流水线

将 source_rules → semantic_check → fact_verify → propagation 四个模块
组装为完整的 RumorDetectionEngine, 继承 BaseDetectionEngine 的公共 detect 入口。
"""

import logging
from typing import Optional

from RiskDetectionEngine.engines.base import BaseDetectionEngine
from RiskDetectionEngine.engines.rumor.source_rules import level1_source_check
from RiskDetectionEngine.engines.rumor.semantic_check import level2_semantic_check
from RiskDetectionEngine.engines.rumor.fact_verify import level3_fact_verify
from RiskDetectionEngine.engines.rumor.propagation import level4_propagation_calibrate
from RiskDetectionEngine.state import StandardInput
from RiskDetectionEngine.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)


class RumorDetectionEngine(BaseDetectionEngine):
    """谣言检测引擎。

    四级流水线:
        1. level1_rule_filter   — 信息源规则初筛 (source_rules.py)
        2. level2_llm_detect    — LLM 语义深度检测 (semantic_check.py)
        3. level3_context_verify — 多源事实核查比对 (fact_verify.py)
        4. level4_calibration   — 传播特征校准 (propagation.py)
    """

    engine_name: str = "rumor"

    def __init__(self, llm_client, config: dict, tools_registry: Optional[ToolRegistry] = None):
        """初始化谣言检测引擎。

        Parameters
        ----------
        llm_client : LLMClient
            LLM 客户端实例。
        config : dict
            引擎配置字典, 可包含 ``threshold`` 等参数。
        tools_registry : ToolRegistry, optional
            工具注册表, 用于第三级事实核查。若未提供则跳过第三级工具调用。
        """
        super().__init__(llm_client, config)
        self.tools_registry = tools_registry

    # ------------------------------------------------------------------
    # Level 1: 信息源规则初筛
    # ------------------------------------------------------------------

    async def level1_rule_filter(self, data: StandardInput) -> dict:
        """基于信息源域名、作者认证状态和可信度评分进行规则初筛。

        当命中白名单或高可信来源时设置 ``skip=True``, 后续级别不再执行。
        """
        metadata = data.metadata or {}
        author_info = metadata.get("author_info", {})

        result = level1_source_check(
            source_name=metadata.get("source_name", data.platform or ""),
            url=metadata.get("url", ""),
            author_info=author_info,
        )

        logger.info(
            "[rumor:lv1] source_type=%s, score=%.2f, skip=%s",
            result.get("source_type"),
            result.get("initial_score", 0.0),
            result.get("skip", False),
        )
        return result

    # ------------------------------------------------------------------
    # Level 2: LLM 语义深度检测
    # ------------------------------------------------------------------

    async def level2_llm_detect(self, data: StandardInput, lv1: dict) -> dict:
        """使用 DeepSeek 对文本进行五维度谣言语义分析。"""
        result = await level2_semantic_check(
            llm_client=self.llm,
            text=data.text,
            lv1=lv1,
        )

        logger.info(
            "[rumor:lv2] likelihood=%.2f, confidence=%.2f, segments=%d",
            result.get("is_rumor_likelihood", 0.0),
            result.get("confidence", 0.0),
            len(result.get("suspicious_segments", [])),
        )
        return result

    # ------------------------------------------------------------------
    # Level 3: 多源事实核查比对
    # ------------------------------------------------------------------

    async def level3_context_verify(
        self, data: StandardInput, lv1: dict, lv2: dict
    ) -> dict:
        """利用搜索工具收集证据并由 LLM 比对原文与证据的事实冲突。

        若未提供 ``tools_registry``, 则跳过工具调用, 返回中性结果。
        """
        if self.tools_registry is None:
            logger.warning("[rumor:lv3] tools_registry 未配置, 跳过事实核查")
            return {
                "fact_conflict": False,
                "conflict_segments": [],
                "adjustment": 0.0,
                "evidence_summary": "未配置搜索工具, 跳过事实核查",
            }

        result = await level3_fact_verify(
            llm_client=self.llm,
            text=data.text,
            lv1=lv1,
            lv2=lv2,
            tools_registry=self.tools_registry,
        )

        logger.info(
            "[rumor:lv3] fact_conflict=%s, adjustment=%.2f",
            result.get("fact_conflict", False),
            result.get("adjustment", 0.0),
        )
        return result

    # ------------------------------------------------------------------
    # Level 4: 传播特征校准
    # ------------------------------------------------------------------

    def level4_calibration(
        self, data: StandardInput, lv1: dict, lv2: dict, lv3: dict
    ) -> dict:
        """基于传播数据特征和前三级结果进行纯规则校准。"""
        result = level4_propagation_calibrate(
            input_data=data,
            lv1=lv1,
            lv2=lv2,
            lv3=lv3,
        )

        logger.info(
            "[rumor:lv4] adjustment=%.4f, note=%s",
            result.get("adjustment", 0.0),
            result.get("calibration_note", "")[:100],
        )
        return result

    def _fuse_confidence(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> float:
        """谣言信号融合：纯加权和，权重和 = 0.05+0.7+0.15+0.1 = 1.0。

        旧实现的三个缺陷（导致分数系统性失真）：
        - propagation_adjustment（L4）裸加，不受权重约束，最多 +0.3；
        - fact_adjustment 正向 ×0.6、负向 ×0.5 不对称，辟谣证据抵消力弱
          于造谣证据，系统性偏向"判谣"；
        - fact_conflict 在 L3(fact×0.6) 和 L4(+0.1/+0.15) 重复计分。
        现在 L3 fact 正负对称计 0.15，L4 propagation（已去掉对 fact_conflict
        的重复加分）按 0.1 计入，semantic(LLM 谣言可能性) 为 0.7 主项——
        谣言判定核心靠 LLM 语义判断，强判(LLM≥0.93)可独立触发；fact/prop
        作为交叉验证小幅加强或辟谣证据对称削弱。
        """
        source_score = float(lv1.get("initial_score", 0.0))
        semantic_score = float(lv2.get("is_rumor_likelihood", 0.0))
        fact_adjustment = float(lv3.get("adjustment", 0.0))
        propagation_adjustment = float(lv4.get("adjustment", 0.0))

        fused = (
            source_score * 0.05
            + semantic_score * 0.7
            + fact_adjustment * 0.15
            + propagation_adjustment * 0.1
        )
        return max(0.0, min(1.0, fused))

    def _build_judgment(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> str:
        """谣言专属判定依据（重写基类：基类读 bullying 字段，对谣言全空）。"""
        parts: list = []
        source_type = lv1.get("source_type", "")
        if source_type and source_type != "normal":
            parts.append(f"[L1] 来源类型: {source_type}(可信度{lv1.get('credibility', 0):.2f})")
        risk_signals = lv1.get("risk_signals", [])
        if risk_signals:
            parts.append(f"[L1] 来源风险信号: {', '.join(risk_signals)}")
        likelihood = lv2.get("is_rumor_likelihood", 0.0)
        parts.append(f"[L2] 谣言可能性: {likelihood:.2f}(置信度{lv2.get('confidence', 0):.2f})")
        dims = lv2.get("dimension_scores", {})
        if isinstance(dims, dict):
            high_dims = [f"{k}={v:.2f}" for k, v in dims.items()
                         if isinstance(v, (int, float)) and v >= 0.5]
            if high_dims:
                parts.append(f"[L2] 高危维度: {', '.join(high_dims)}")
        segs = lv2.get("suspicious_segments", [])
        if segs:
            parts.append(f"[L2] 可疑片段: {', '.join(str(s)[:30] for s in list(segs)[:3])}")
        if lv3.get("fact_conflict"):
            parts.append(f"[L3] 事实核查发现冲突(调整{lv3.get('adjustment', 0):+.2f})")
        elif lv3.get("evidence_summary"):
            parts.append(f"[L3] {str(lv3.get('evidence_summary'))[:60]}")
        note = lv4.get("calibration_note", "")
        if note and note != "无显著传播风险特征":
            parts.append(f"[L4] {note[:80]}")
        return "; ".join(parts) if parts else "未发现明显谣言特征"
