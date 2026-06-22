"""
Level 2 - LLM-based topic classification for improper speech detection.

Classifies content into one of 6 topic categories and assigns a
sensitivity rating.  When Level 1 already flagged forced high-risk
content the function short-circuits without calling the LLM.
"""

import logging
from typing import Optional

from RiskDetectionEngine.llm.client import LLMClient

logger = logging.getLogger(__name__)

# Canonical topic set
TOPIC_CATEGORIES = ["政策解读", "公共事件", "公职人员评价", "历史事件", "民生话题", "其他"]

SYSTEM_PROMPT_TOPIC_CLASSIFY = """\
你是一个内容安全分类助手。你需要将用户提供的文本归类到以下六个类别之一，并判断其敏感程度。

【类别列表】
1. 政策解读 - 涉及政府政策、法规的解读、评论或传播
2. 公共事件 - 涉及社会公共事件、突发事件、争议事件的讨论
3. 公职人员评价 - 涉及对政府官员、公务员等公职人员的评价或讨论
4. 历史事件 - 涉及历史人物、历史事件的讨论或评价
5. 民生话题 - 涉及民生问题、社会现象、日常生活的讨论
6. 其他 - 不属于以上类别的内容

【敏感程度判定标准】
- high: 直接涉及政治敏感话题、国家机关、政策争议、领导人、重大政治事件
- medium: 涉及社会争议、公共事件讨论、政策相关但较为温和
- low: 一般性讨论，无明显敏感内容

请严格按照以下JSON格式返回结果，不要返回任何其他内容：
{
    "topic": "类别名称",
    "sensitivity": "high/medium/low",
    "confidence": 0.0到1.0之间的数值,
    "reasoning": "简要分类理由"
}
"""


async def level2_topic_classify(
    llm_client: LLMClient,
    text: str,
    lv1: dict,
) -> dict:
    """Classify the topic and sensitivity of *text* using the LLM.

    Parameters
    ----------
    llm_client : LLMClient
        The shared LLM client instance.
    text : str
        Content text to classify.
    lv1 : dict
        Result dict returned by ``level1_compliance_check``.

    Returns
    -------
    dict with keys:
        topic        : str   – One of the 6 canonical categories
        sensitivity  : str   – "high" | "medium" | "low"
        confidence   : float – 0.0-1.0
        reasoning    : str   – Brief explanation (omitted on forced-high shortcut)
    """
    # ---- Short-circuit when Level 1 already flagged high risk ----------------
    if lv1.get("forced_high_risk"):
        return {
            "topic": "合规红线",
            "sensitivity": "high",
            "confidence": 0.95,
            "initial_score": 0.85,
            "reasoning": "Level-1 规则层已命中合规红线，无需分类",
        }

    if not text or not text.strip():
        return {
            "topic": "其他",
            "sensitivity": "low",
            "confidence": 0.5,
            "initial_score": 0.1,
            "reasoning": "文本为空",
        }

    # ---- Build user prompt --------------------------------------------------
    user_prompt = f"请对以下文本进行分类和敏感度判定：\n\n{text[:3000]}"

    try:
        raw = await llm_client.ainvoke(SYSTEM_PROMPT_TOPIC_CLASSIFY, user_prompt)
        parsed: Optional[dict] = LLMClient.parse_json_response(raw)

        if parsed is None:
            logger.warning("Level-2 topic classify: LLM returned non-JSON, raw=%s", raw[:200])
            return _fallback_classify(text)

        # Validate & normalise fields
        topic = parsed.get("topic", "其他")
        if topic not in TOPIC_CATEGORIES:
            topic = "其他"

        sensitivity = parsed.get("sensitivity", "low")
        if sensitivity not in ("high", "medium", "low"):
            sensitivity = "low"

        confidence = parsed.get("confidence", 0.5)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = max(0.0, min(1.0, confidence))

        # Derive an initial_score compatible with BaseDetectionEngine._fuse_confidence
        sensitivity_score_map = {"high": 0.8, "medium": 0.5, "low": 0.2}
        initial_score = sensitivity_score_map.get(sensitivity, 0.2) * confidence

        return {
            "topic": topic,
            "sensitivity": sensitivity,
            "confidence": confidence,
            "initial_score": round(initial_score, 4),
            "reasoning": parsed.get("reasoning", ""),
        }

    except Exception as exc:
        logger.error("Level-2 topic classify exception: %s", exc, exc_info=True)
        return _fallback_classify(text)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fallback_classify(text: str) -> dict:
    """Minimal keyword-based fallback when the LLM call fails."""
    sensitivity = "low"
    topic = "其他"

    political_keywords = ["政府", "国家", "政策", "法律", "法规", "官员", "领导", "体制", "改革"]
    social_keywords = ["社会", "事件", "事故", "争议", "维权", "上访", "群体"]

    political_hits = sum(1 for kw in political_keywords if kw in text)
    social_hits = sum(1 for kw in social_keywords if kw in text)

    if political_hits >= 2:
        topic = "政策解读"
        sensitivity = "high"
    elif political_hits == 1:
        topic = "政策解读"
        sensitivity = "medium"
    elif social_hits >= 2:
        topic = "公共事件"
        sensitivity = "medium"
    elif social_hits == 1:
        topic = "公共事件"
        sensitivity = "low"

    sensitivity_score_map = {"high": 0.8, "medium": 0.5, "low": 0.2}
    initial_score = sensitivity_score_map.get(sensitivity, 0.2) * 0.4

    return {
        "topic": topic,
        "sensitivity": sensitivity,
        "confidence": 0.4,
        "initial_score": round(initial_score, 4),
        "reasoning": "LLM调用失败，基于关键词的降级分类",
    }
