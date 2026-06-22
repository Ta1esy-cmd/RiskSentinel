"""谣言引擎 — 第二级: LLM 语义深度检测

使用 DeepSeek 大模型从五个维度对文本进行谣言语义分析:
    1. unverified_claim  — 未经证实的断言
    2. baseless_rumor    — 无中生有的谣言
    3. false_causality   — 虚假因果推导
    4. fabricated_data   — 捏造数据/引用
    5. exaggeration      — 夸大其词/煽动性表述
"""

import logging
from typing import Dict, Optional

logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# LLM 系统提示词
# ----------------------------------------------------------------------
SYSTEM_PROMPT = (
    "你是一个专业的中文谣言语义分析专家。你的任务是对给定文本进行多维度分析,"
    "判断其中是否包含谣言特征。\n\n"
    "你需要从以下五个维度逐一评分 (0-1, 0=完全无风险, 1=极高风险):\n"
    "1. unverified_claim  — 未经证实的断言: 文本中是否存在没有给出任何可靠来源"
    "支撑的断言性陈述。\n"
    "2. baseless_rumor    — 无中生有: 文本是否捏造了不存在的人物、事件、机构或政策。\n"
    "3. false_causality   — 虚假因果推导: 文本是否存在不合逻辑的因果推导或混淆相关性"
    "与因果性。\n"
    "4. fabricated_data   — 捏造数据: 文本是否引用了可疑的、无法核实的数据、统计数字"
    "或研究报告。\n"
    "5. exaggeration      — 夸大其词: 文本是否使用煽动性、极端化语言, 夸大事态严重"
    "程度。\n\n"
    "你必须严格以如下 JSON 格式返回结果 (不要输出任何其他内容):\n"
    "```json\n"
    "{\n"
    '  "is_rumor_likelihood": 0.0-1.0,\n'
    '  "suspicious_segments": ["可疑片段1", "可疑片段2"],\n'
    '  "dimension_scores": {\n'
    '    "unverified_claim": 0.0-1.0,\n'
    '    "baseless_rumor": 0.0-1.0,\n'
    '    "false_causality": 0.0-1.0,\n'
    '    "fabricated_data": 0.0-1.0,\n'
    '    "exaggeration": 0.0-1.0\n'
    "  },\n"
    '  "confidence": 0.0-1.0,\n'
    '  "reasoning": "简要说明判断依据 (不超过 300 字)"\n'
    "}\n"
    "```"
)


async def level2_semantic_check(
    llm_client,
    text: str,
    lv1: dict,
) -> dict:
    """使用 LLM 对文本进行五维度谣言语义检测。

    Parameters
    ----------
    llm_client : LLMClient
        LLM 客户端实例, 需提供 ``ainvoke`` 方法和 ``parse_json_response`` 静态方法。
    text : str
        待检测的原始文本。
    lv1 : dict
        第一级规则初筛结果, 用于在提示中提供上下文。

    Returns
    -------
    dict
        包含 ``is_rumor_likelihood``, ``suspicious_segments``,
        ``dimension_scores``, ``confidence``, ``reasoning`` 等字段。
    """
    # 构造用户提示
    source_type = lv1.get("source_type", "normal")
    source_credibility = lv1.get("credibility", 0.5)
    lv1_score = lv1.get("initial_score", 0.3)

    user_prompt = (
        f"请对以下文本进行谣言语义分析。\n\n"
        f"## 来源上下文\n"
        f"- 来源类型: {source_type}\n"
        f"- 来源可信度: {source_credibility:.2f}\n\n"
        f"## 待分析文本\n"
        f"{text}\n\n"
        f"请严格按照系统提示中要求的 JSON 格式返回分析结果。"
    )
    # 注：不向 LLM 透露 L1 规则初筛分数，避免锚定偏差（L2 应独立进行语义判断）。

    # LLM 失败时保守降级：旧实现复用 lv1_score（risky_author 时=0.6），会让 LLM
    # 没干活却给出偏高谣言分（降级变放大）；改为保守低分。
    default_result: dict = {
        "is_rumor_likelihood": 0.2,
        "suspicious_segments": [],
        "dimension_scores": {
            "unverified_claim": 0.0,
            "baseless_rumor": 0.0,
            "false_causality": 0.0,
            "fabricated_data": 0.0,
            "exaggeration": 0.0,
        },
        "confidence": 0.0,
        "reasoning": "LLM 语义检测未返回有效结果",
    }

    try:
        raw_text = await llm_client.ainvoke(SYSTEM_PROMPT, user_prompt)
        if not raw_text:
            logger.warning("LLM 语义检测返回空响应, 使用默认结果")
            return default_result

        parsed = llm_client.parse_json_response(raw_text)
        if not parsed or not isinstance(parsed, dict):
            logger.warning("LLM 语义检测结果 JSON 解析失败, 使用默认结果")
            return default_result

        # 提取并校验各字段
        result = {
            "is_rumor_likelihood": _clamp_float(
                parsed.get("is_rumor_likelihood", 0.0), 0.0, 1.0
            ),
            "suspicious_segments": parsed.get("suspicious_segments", []),
            "dimension_scores": _validate_dimension_scores(
                parsed.get("dimension_scores", {})
            ),
            "confidence": _clamp_float(
                parsed.get("confidence", 0.0), 0.0, 1.0
            ),
            "reasoning": parsed.get("reasoning", ""),
        }

        return result

    except Exception as e:
        logger.error("LLM 语义检测异常: %s", e, exc_info=True)
        return default_result


# ----------------------------------------------------------------------
# 辅助函数
# ------------------------------------------------------------------

def _clamp_float(value, low: float, high: float) -> float:
    """将浮点数限制在 [low, high] 范围内。"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return low
    return min(max(v, low), high)


def _validate_dimension_scores(scores: dict) -> dict:
    """校验并填充五个维度的评分。"""
    dimensions = [
        "unverified_claim",
        "baseless_rumor",
        "false_causality",
        "fabricated_data",
        "exaggeration",
    ]
    return {dim: _clamp_float(scores.get(dim, 0.0), 0.0, 1.0) for dim in dimensions}
