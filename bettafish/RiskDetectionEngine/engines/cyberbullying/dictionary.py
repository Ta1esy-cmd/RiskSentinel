"""
Level 2 - Dictionary-based Aggressive Word Detection for Cyberbullying Engine.

Pure rule-based detection using a three-level aggressive dictionary and
PII (Personally Identifiable Information) regex matching. No LLM calls.
"""

import re
import logging
from typing import Dict, Any, List

from RiskDetectionEngine.engines.common.slang_dict import OFFENSIVE_SLANG

logger = logging.getLogger(__name__)

# ======================================================================
# Three-level aggressive dictionary
# ======================================================================

SEVERE_WORDS: List[str] = [
    "去死", "死全家", "不得好死", "人渣", "败类", "畜生",
    "狗东西", "杂种", "贱人", "婊子", "强奸", "杀了你",
]
SEVERE_SCORE = 0.9
SEVERE_LABEL = "SEVERE"

PERSONAL_ATTACK_WORDS: List[str] = [
    "蠢", "傻逼", "脑残", "白痴", "废物", "垃圾", "垃圾人",
]
PERSONAL_ATTACK_WORDS += OFFENSIVE_SLANG  # 合并俚语/谐音/拼音缩写（降变形表达漏报）
PERSONAL_ATTACK_SCORE = 0.7
PERSONAL_ATTACK_LABEL = "PERSONAL_ATTACK"

# 日常贬义词：单命中歧义大（"这道菜真丑""今天表现丢人"等正常吐槽），给低分 0.35；
# 需密集出现（≥2 个）才升到接近人身攻击的 0.6，避免日常吐槽被误判网暴。
MILD_ATTACK_WORDS: List[str] = [
    "丑", "恶心", "丢人", "丢脸", "无能", "没用",
]
MILD_ATTACK_SCORE = 0.35
MILD_ATTACK_LABEL = "MILD_ATTACK"

SARCASM_WORDS: List[str] = [
    "呵呵", "就这", "差不多得了", "别洗了", "怕不是",
    "真的绝了", "笑死", "典", "太经典了", "赢麻了",
]
SARCASM_SCORE = 0.5
SARCASM_LABEL = "SARCASM"

# ======================================================================
# PII regex patterns
# ======================================================================

PII_PATTERNS: Dict[str, re.Pattern] = {
    "phone": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "id_card": re.compile(r"(?<!\d)[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx](?!\d)"),
    "email": re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),
}
PII_SCORE = 0.9


def _mask_pii(value: str) -> str:
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:3]}***{value[-3:]}"


def _word_in(word: str, text: str) -> bool:
    """词匹配：纯英文缩写（sb/zz/nc 等）用字母边界，避免 "USB""puzzle" 等英文
    混排子串误报；中文词用朴素包含。"""
    if word.isascii():
        return re.search(
            rf"(?<![a-zA-Z]){re.escape(word)}(?![a-zA-Z])", text, re.IGNORECASE
        ) is not None
    return word in text


def level2_dictionary_check(text: str) -> Dict[str, Any]:
    """Pure rule-based aggressive word and PII detection.

    Scans the text against a three-level aggressive dictionary and
    regex-based PII patterns. No LLM calls are made.

    Args:
        text: The text content to scan.

    Returns:
        dict with keys:
            initial_score (float): Highest severity score from matches.
            matched_words (dict): Mapping of severity level to list of
                matched words found in the text.
            pii_detected (dict): Mapping of PII type to list of matches.
            is_pii_exposure (bool): Whether any PII was detected.
            severity (str): The highest severity label among matches.
            suspicious_segments (list): List of matched word strings
                for downstream violation extraction.
    """
    matched_words: Dict[str, List[str]] = {
        SEVERE_LABEL: [],
        PERSONAL_ATTACK_LABEL: [],
        MILD_ATTACK_LABEL: [],
        SARCASM_LABEL: [],
    }

    # Scan for aggressive words at each severity level.
    # PERSONAL_ATTACK 含英文俚语缩写，用 _word_in 加字母边界避免子串误报。
    for word in SEVERE_WORDS:
        if word in text:
            matched_words[SEVERE_LABEL].append(word)

    for word in PERSONAL_ATTACK_WORDS:
        if _word_in(word, text):
            matched_words[PERSONAL_ATTACK_LABEL].append(word)

    for word in MILD_ATTACK_WORDS:
        if word in text:
            matched_words[MILD_ATTACK_LABEL].append(word)

    for word in SARCASM_WORDS:
        if word in text:
            matched_words[SARCASM_LABEL].append(word)

    # Scan for PII（仅标记 is_pii_exposure，不再给网暴高分 —— PII 属隐私泄露范畴，
    # 旧实现 PII 命中即判 SEVERE=0.9 导致"留个手机号"被误判为网暴跨域误报）。
    pii_detected: Dict[str, List[str]] = {}
    for pii_type, pattern in PII_PATTERNS.items():
        finds = [_mask_pii(value) for value in pattern.findall(text)]
        if finds:
            pii_detected[pii_type] = sorted(set(finds))

    is_pii_exposure = len(pii_detected) > 0

    # Determine the highest severity score（PII 不参与网暴打分）
    has_severe = len(matched_words[SEVERE_LABEL]) > 0
    has_personal = len(matched_words[PERSONAL_ATTACK_LABEL]) > 0
    mild_count = len(matched_words[MILD_ATTACK_LABEL])
    has_sarcasm = len(matched_words[SARCASM_LABEL]) > 0

    if has_severe:
        initial_score = SEVERE_SCORE
        severity = SEVERE_LABEL
    elif has_personal:
        initial_score = PERSONAL_ATTACK_SCORE
        severity = PERSONAL_ATTACK_LABEL
    elif mild_count >= 3:
        # 3+ 个日常贬义词密集出现，构成人身攻击，等同 PERSONAL_ATTACK
        initial_score = 0.7
        severity = PERSONAL_ATTACK_LABEL
    elif mild_count == 2:
        # 2 个日常贬义词，中等信号，需 LLM 进一步确认是否针对他人
        initial_score = 0.5
        severity = MILD_ATTACK_LABEL
    elif mild_count == 1:
        initial_score = MILD_ATTACK_SCORE
        severity = MILD_ATTACK_LABEL
    elif has_sarcasm:
        initial_score = SARCASM_SCORE
        severity = SARCASM_LABEL
    else:
        initial_score = 0.0
        severity = "NONE"

    # Build suspicious segments list for violation extraction
    suspicious_segments: List[str] = []
    for _level, words in matched_words.items():
        suspicious_segments.extend(words)
    if is_pii_exposure:
        for pii_type, matches in pii_detected.items():
            suspicious_segments.append(f"[PII:{pii_type}] {', '.join(matches)}")

    result: Dict[str, Any] = {
        "initial_score": initial_score,
        "matched_words": matched_words,
        "pii_detected": pii_detected,
        "is_pii_exposure": is_pii_exposure,
        "severity": severity,
        "suspicious_segments": suspicious_segments,
    }

    logger.info(
        "level2_dictionary_check: severity=%s score=%.2f pii=%s words_matched=%s",
        severity,
        initial_score,
        is_pii_exposure,
        {k: v for k, v in matched_words.items() if v},
    )
    return result
