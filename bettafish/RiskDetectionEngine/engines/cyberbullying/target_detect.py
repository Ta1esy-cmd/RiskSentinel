"""
Level 1 - Target Detection for Cyberbullying Engine.

Uses LLM to determine whether the text contains an attack target,
filtering out self-mockery and normal complaints.
"""

import logging
from typing import Dict, Any

from RiskDetectionEngine.llm.client import LLMClient

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
你是一个网络暴力检测专家。你的任务是判断给定文本是否包含对他人的人身攻击目标。

你需要区分以下情况:
1. **真正的攻击目标**: 文本明确针对某个具体个人或群体进行人身攻击、辱骂、威胁
2. **自嘲/自我调侃**: 文本是在调侃自己，不构成对他人的攻击
3. **正常抱怨/吐槽**: 文本是对某种情况的一般性不满表达，没有针对具体个人
4. **无攻击性内容**: 正常交流内容

请严格分析并返回JSON格式的结果。

返回格式:
{
    "has_target": true/false,
    "is_self_mockery": true/false,
    "target_type": "individual|group|organization|vague|none",
    "target_description": "对攻击目标的简要描述，如果没有则为空字符串",
    "skip": true/false,
    "initial_score": 0.0-1.0,
    "reasoning": "简要分析理由"
}

判定规则:
- has_target: 是否存在明确的攻击目标
- is_self_mockery: 是否为自嘲/自我调侃
- target_type:
  - individual: 针对特定个人
  - group: 针对某个群体
  - organization: 针对某个组织/机构
  - vague: 攻击目标模糊不清
  - none: 无攻击目标
- skip: 如果文本明显不含攻击性内容（正常交流、自嘲、普通抱怨），设为true
- initial_score: 基于攻击严重程度的初步评分
  - 0.0-0.2: 无攻击性
  - 0.3-0.5: 轻微冒犯或模糊攻击
  - 0.6-0.8: 明确的人身攻击
  - 0.9-1.0: 严重的人身攻击或威胁
"""

USER_PROMPT_TEMPLATE = """\
请分析以下文本是否存在攻击目标:

文本内容:
{text}

{context_section}

请返回JSON格式的分析结果。"""


async def level1_target_detect(
    llm_client: LLMClient,
    text: str,
    context: str = "",
) -> Dict[str, Any]:
    """Use LLM to detect whether the text contains an attack target.

    Filters out self-mockery and normal complaints.

    Args:
        llm_client: The LLM client for making async calls.
        text: The text content to analyze.
        context: Optional surrounding context (e.g., thread history).

    Returns:
        dict with keys:
            has_target (bool): Whether an attack target exists.
            is_self_mockery (bool): Whether the text is self-mockery.
            target_type (str): One of individual/group/organization/vague/none.
            target_description (str): Brief description of the target.
            skip (bool): Whether to skip further analysis.
            initial_score (float): Preliminary severity score in [0, 1].
    """
    context_section = f"上下文信息:\n{context}" if context else ""
    user_prompt = USER_PROMPT_TEMPLATE.format(
        text=text,
        context_section=context_section,
    )

    # 降级结果：LLM 不可用时不能武断地判定「无攻击目标」并 skip——那样会让
    # 后续 L2 字典检测被 base.detect 跳过（#11），故障窗口内明文「去死/傻逼」
    # 将 0 检出。改为 skip=False、中性分数，把判定权交给纯规则的 L2/L3/L4，
    # L3 自身失败时也会返回中性默认，L2 字典权重最高（0.5）足以独立触发。
    default_result: Dict[str, Any] = {
        "has_target": False,
        "is_self_mockery": False,
        "target_type": "none",
        "target_description": "",
        "skip": False,
        "initial_score": 0.0,
        "reasoning": "LLM调用失败，降级为纯规则检测（L1不判定目标，交由L2字典主导）",
    }

    try:
        raw_response = await llm_client.ainvoke(SYSTEM_PROMPT, user_prompt)
        parsed = LLMClient.parse_json_response(raw_response)

        if not parsed or not isinstance(parsed, dict):
            logger.warning("level1_target_detect: Failed to parse LLM response, using default.")
            return default_result

        # Validate and normalize the result
        result = {
            "has_target": bool(parsed.get("has_target", False)),
            "is_self_mockery": bool(parsed.get("is_self_mockery", False)),
            "target_type": _validate_target_type(parsed.get("target_type", "none")),
            "target_description": str(parsed.get("target_description", "")),
            "skip": bool(parsed.get("skip", True)),
            "initial_score": _clamp_score(parsed.get("initial_score", 0.0)),
            "reasoning": str(parsed.get("reasoning", "")),
        }

        # Safety: if it's self-mockery, force skip
        if result["is_self_mockery"] and not result["has_target"]:
            result["skip"] = True
            result["initial_score"] = min(result["initial_score"], 0.2)

        logger.info(
            "level1_target_detect: has_target=%s, is_self_mockery=%s, skip=%s, score=%.2f",
            result["has_target"],
            result["is_self_mockery"],
            result["skip"],
            result["initial_score"],
        )
        return result

    except Exception as exc:
        logger.error("level1_target_detect: Exception during LLM call: %s", exc)
        return default_result


def _validate_target_type(value: str) -> str:
    """Normalize target_type to a known value."""
    valid_types = {"individual", "group", "organization", "vague", "none"}
    if value in valid_types:
        return value
    return "none"


def _clamp_score(value) -> float:
    """Clamp a score value to [0.0, 1.0]."""
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, min(1.0, score))
