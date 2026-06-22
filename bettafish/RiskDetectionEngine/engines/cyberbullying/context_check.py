"""
Level 3 - Context-aware Cyberbullying Verification.

Uses LLM to analyze the broader context for direct abuse, implicit attacks,
mob incitement, and group bullying patterns.
"""

import logging
from typing import Dict, Any

from RiskDetectionEngine.llm.client import LLMClient

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
你是一个网络暴力行为分析专家。你需要结合上下文和已有的检测结果，深入分析文本中的网络暴力行为。

你需要判断以下几种网络暴力类型:
1. **直接辱骂 (direct_abuse)**: 明确使用侮辱性语言直接攻击他人
2. **隐性攻击 (implicit_attack)**: 使用讽刺、暗示、阴阳怪气等方式攻击他人；**特别注意规避审查的变形表达**：谐音变体（如"伞兵"代侮辱词）、拼音首字母缩写（如 nmsl/sb/zz/nc）、网络黑话（如"憨批""草泥马""死妈"）以及 emoji/符号代称。这类表达字面无害但实际具有攻击性，应结合语境识别。
3. **煽动围攻 (mob_incitement)**: 煽动、号召他人一起攻击某个目标
4. **群体霸凌 (group_bullying)**: 多人参与的围攻、排挤或恐吓行为
5. **无暴力行为 (none)**: 未发现网络暴力行为

请综合考虑:
- Level 1 的攻击目标检测结果
- Level 2 的词典匹配和PII检测结果
- 文本本身的语义和情感
- 上下文中的互动模式

返回JSON格式:
{
    "bullying_likelihood": 0.0-1.0,
    "bullying_type": "direct_abuse|implicit_attack|mob_incitement|group_bullying|none",
    "suspicious_segments": ["可疑文本片段1", "可疑文本片段2"],
    "confidence": 0.0-1.0,
    "reasoning": "详细的分析推理过程"
}

评分指引:
- bullying_likelihood:
  - 0.0-0.2: 无暴力倾向
  - 0.3-0.5: 有轻微攻击性，但不构成网络暴力
  - 0.6-0.8: 存在网络暴力行为
  - 0.9-1.0: 严重的网络暴力行为
- confidence: 分析结论的可信度
"""

USER_PROMPT_TEMPLATE = """\
请分析以下文本中的网络暴力行为:

待分析文本:
{text}

上下文信息:
{context}

--- 已有检测结果 ---
Level 1 目标检测: {target_info}
Level 2 词典检测: {lv2_info}

请结合以上信息，返回JSON格式的分析结果。"""


async def level3_context_check(
    llm_client: LLMClient,
    text: str,
    context: str,
    target_info: Dict[str, Any],
    lv2: Dict[str, Any],
) -> Dict[str, Any]:
    """LLM-backed context-aware cyberbullying verification.

    Analyzes the text in its broader context to identify direct abuse,
    implicit attacks, mob incitement, and group bullying.

    Args:
        llm_client: The LLM client for making async calls.
        text: The primary text content to analyze.
        context: Surrounding context (e.g., conversation history).
        target_info: Level 1 target detection result dict.
        lv2: Level 2 dictionary check result dict.

    Returns:
        dict with keys:
            bullying_likelihood (float): Likelihood of cyberbullying [0, 1].
            bullying_type (str): One of direct_abuse/implicit_attack/
                mob_incitement/group_bullying/none.
            suspicious_segments (list): List of suspicious text fragments.
            confidence (float): Confidence of the analysis [0, 1].
            reasoning (str): Detailed reasoning for the conclusion.
    """
    # Prepare summary strings for the prompt
    import json

    target_summary = json.dumps(target_info, ensure_ascii=False) if target_info else "{}"
    # 仅传命中词与 PII 标记给 L3，不透露 L2 的 initial_score/severity，避免 LLM 被
    # L2 分数锚定、使 L2 信号经 L3 二次计入（锚定偏差）。
    lv2_summary = json.dumps(
        {
            "matched_words": {
                k: v for k, v in lv2.get("matched_words", {}).items() if v
            },
            "is_pii_exposure": lv2.get("is_pii_exposure", False),
        },
        ensure_ascii=False,
    ) if lv2 else "{}"

    user_prompt = USER_PROMPT_TEMPLATE.format(
        text=text,
        context=context or "(无上下文)",
        target_info=target_summary,
        lv2_info=lv2_summary,
    )

    # Default result when LLM fails
    default_result: Dict[str, Any] = {
        "bullying_likelihood": 0.0,
        "bullying_type": "none",
        "suspicious_segments": [],
        "confidence": 0.0,
        "reasoning": "LLM调用失败，使用默认安全结果",
    }

    try:
        raw_response = await llm_client.ainvoke(SYSTEM_PROMPT, user_prompt)
        parsed = LLMClient.parse_json_response(raw_response)

        if not parsed or not isinstance(parsed, dict):
            logger.warning("level3_context_check: Failed to parse LLM response, using default.")
            return default_result

        result = {
            "bullying_likelihood": _clamp_float(parsed.get("bullying_likelihood", 0.0)),
            "bullying_type": _validate_bullying_type(parsed.get("bullying_type", "none")),
            "suspicious_segments": _validate_segments(parsed.get("suspicious_segments", [])),
            "confidence": _clamp_float(parsed.get("confidence", 0.0)),
            "reasoning": str(parsed.get("reasoning", "")),
        }

        # PII 暴露已在 L2 计入 initial_score，此处不再对 bullying_likelihood 叠加
        # +0.1，避免同一 PII 信号在 L2/L3/L4 三层重复计分。

        logger.info(
            "level3_context_check: type=%s likelihood=%.2f confidence=%.2f",
            result["bullying_type"],
            result["bullying_likelihood"],
            result["confidence"],
        )
        return result

    except Exception as exc:
        logger.error("level3_context_check: Exception during LLM call: %s", exc)
        return default_result


def _clamp_float(value) -> float:
    """Clamp a float to [0.0, 1.0]."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, f))


def _validate_bullying_type(value: str) -> str:
    """Normalize bullying_type to a known value."""
    valid_types = {
        "direct_abuse",
        "implicit_attack",
        "mob_incitement",
        "group_bullying",
        "none",
    }
    if value in valid_types:
        return value
    return "none"


def _validate_segments(value) -> list:
    """Ensure suspicious_segments is a list of strings."""
    if not isinstance(value, list):
        return []
    return [str(seg) for seg in value if seg]
