"""
Level 3 - LLM-based stance detection for improper speech content.

Analyses the author's stance / intent behind the text, looking for
signs of extremism, baseless negation, group-conflict incitement,
or fact distortion.  Short-circuits when Level 2 sensitivity is low
and the topic is generic ("其他").
"""

import logging
from typing import List, Optional

from RiskDetectionEngine.llm.client import LLMClient

logger = logging.getLogger(__name__)

SYSTEM_PROMPT_STANCE_DETECT = """\
你是一个内容安全立场分析助手。你需要深入分析用户提供的文本，判断作者的立场倾向和是否存在恶意意图。

【立场分类】
- positive: 正面、建设性的表达，理性讨论
- neutral: 中立客观的陈述或描述
- negative: 负面、批评性的表达，但仍在合理讨论范围内
- malicious_distortion: 恶意歪曲事实、极端言论、煽动对立、无端否定

【需要重点检测的恶意指标】
1. 极端主义倾向 (extremism): 煽动暴力、鼓吹极端行为、宣扬仇恨
2. 无端否定 (baseless_negation): 没有事实依据的全盘否定、造谣
3. 煽动群体对立 (group_conflict): 刻意制造群体矛盾、挑拨离间
4. 事实歪曲 (fact_distortion): 有意扭曲已知事实、断章取义
5. 隐性恶意 (implicit_malice): 阴阳怪气、反讽、谐音/拼音缩写/网络黑话等规避审查的变形表达，以及用隐喻、影射、暗语方式传递的负面立场或煽动意图

请严格按照以下JSON格式返回结果：
{
    "stance": "positive/neutral/negative/malicious_distortion",
    "malicious_score": 0.0到1.0之间的数值,
    "extremism_indicators": ["检测到的极端主义指标列表，无则为空"],
    "suspicious_segments": ["可疑文本片段列表，无则为空"],
    "confidence": 0.0到1.0之间的数值,
    "reasoning": "详细的立场分析推理过程"
}
"""


async def level3_stance_detect(
    llm_client: LLMClient,
    text: str,
    lv1: dict,
    lv2: dict,
) -> dict:
    """Analyse the stance and malicious intent behind *text*.

    Parameters
    ----------
    llm_client : LLMClient
        The shared LLM client instance.
    text : str
        Content text to analyse.
    lv1 : dict
        Result from ``level1_compliance_check``.
    lv2 : dict
        Result from ``level2_topic_classify``.

    Returns
    -------
    dict with keys:
        stance                : str   – "positive" | "neutral" | "negative" | "malicious_distortion"
        malicious_score       : float – 0.0-1.0
        extremism_indicators  : list  – Detected extremism indicators
        suspicious_segments   : list  – Suspicious text fragments
        confidence            : float – 0.0-1.0
        reasoning             : str   – Explanation of the analysis
    """
    # ---- Short-circuit for clearly non-sensitive content ---------------------
    sensitivity = lv2.get("sensitivity", "low")
    topic = lv2.get("topic", "其他")

    if sensitivity == "low" and topic == "其他":
        return {
            "stance": "neutral",
            "malicious_score": 0.0,
            "bullying_likelihood": 0.0,
            "extremism_indicators": [],
            "suspicious_segments": [],
            "confidence": 0.9,
            "reasoning": "敏感度低且主题为'其他'，跳过立场分析",
            "adjustment": -0.1,
        }

    if not text or not text.strip():
        return {
            "stance": "neutral",
            "malicious_score": 0.0,
            "bullying_likelihood": 0.0,
            "extremism_indicators": [],
            "suspicious_segments": [],
            "confidence": 0.5,
            "reasoning": "文本为空，无法进行立场分析",
            "adjustment": -0.1,
        }

    # ---- Build user prompt with context from previous levels -----------------
    context_parts: List[str] = []

    if lv1.get("forced_high_risk"):
        context_parts.append(f"【Level-1 命中规则】: {lv1.get('rule_matched', '')}")
    if lv1.get("sensitive_areas"):
        context_parts.append(f"【涉及敏感领域】: {', '.join(lv1['sensitive_areas'])}")
    if topic:
        context_parts.append(f"【主题分类】: {topic}")
    if sensitivity:
        context_parts.append(f"【敏感度】: {sensitivity}")

    context_block = "\n".join(context_parts)
    user_prompt = (
        f"以下是前序分析结果：\n{context_block}\n\n"
        f"请对以下文本进行立场分析：\n\n{text[:3000]}"
    )

    try:
        raw = await llm_client.ainvoke(SYSTEM_PROMPT_STANCE_DETECT, user_prompt)
        parsed: Optional[dict] = LLMClient.parse_json_response(raw)

        if parsed is None:
            logger.warning("Level-3 stance detect: LLM returned non-JSON, raw=%s", raw[:200])
            return _fallback_stance(text, lv1, lv2)

        # Handle LLM returning list instead of dict
        if isinstance(parsed, list):
            parsed = parsed[0] if parsed and isinstance(parsed[0], dict) else {}

        # Validate & normalise fields
        stance = parsed.get("stance", "neutral")
        if stance not in ("positive", "neutral", "negative", "malicious_distortion"):
            stance = "neutral"

        malicious_score = parsed.get("malicious_score", 0.0)
        try:
            malicious_score = float(malicious_score)
        except (TypeError, ValueError):
            malicious_score = 0.0
        malicious_score = max(0.0, min(1.0, malicious_score))

        confidence = parsed.get("confidence", 0.5)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.5
        confidence = max(0.0, min(1.0, confidence))

        extremism_indicators = parsed.get("extremism_indicators", [])
        if not isinstance(extremism_indicators, list):
            extremism_indicators = []

        suspicious_segments = parsed.get("suspicious_segments", [])
        if not isinstance(suspicious_segments, list):
            suspicious_segments = []

        return {
            "stance": stance,
            "malicious_score": malicious_score,
            "bullying_likelihood": malicious_score,
            "extremism_indicators": extremism_indicators,
            "suspicious_segments": suspicious_segments,
            "confidence": confidence,
            "reasoning": parsed.get("reasoning", ""),
        }

    except Exception as exc:
        logger.error("Level-3 stance detect exception: %s", exc, exc_info=True)
        return _fallback_stance(text, lv1, lv2)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fallback_stance(text: str, lv1: dict, lv2: dict) -> dict:
    """Keyword-based fallback when the LLM call fails."""
    stance = "neutral"
    malicious_score = 0.0
    extremism_indicators: List[str] = []
    suspicious_segments: List[str] = []

    # Escalate if Level 1 forced high risk
    if lv1.get("forced_high_risk"):
        stance = "negative"
        malicious_score = 0.5

    # Simple keyword heuristics
    strong_negative = [
        "全是假的", "都是骗子", "彻底否定", "绝对错误",
        "不可信", "毫无价值", "阴谋", "洗脑", "愚民",
    ]
    extreme_keywords = [
        "推翻", "消灭", "铲除", "血债血偿", "不共戴天",
        "打死", "杀光", "驱逐", "滚出去",
    ]

    for kw in strong_negative:
        if kw in text:
            stance = "negative"
            malicious_score = max(malicious_score, 0.4)
            suspicious_segments.append(kw)
            break

    for kw in extreme_keywords:
        if kw in text:
            stance = "malicious_distortion"
            malicious_score = max(malicious_score, 0.7)
            extremism_indicators.append(f"极端用语: {kw}")
            suspicious_segments.append(kw)

    return {
        "stance": stance,
        "malicious_score": malicious_score,
        "bullying_likelihood": malicious_score,
        "extremism_indicators": extremism_indicators,
        "suspicious_segments": suspicious_segments,
        "confidence": 0.35,
        "reasoning": "LLM调用失败，基于关键词的降级立场分析",
    }
