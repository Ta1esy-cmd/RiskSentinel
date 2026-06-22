"""
Level 4 - Cumulative Calibration for Cyberbullying Engine.

Pure rule-based calibration that adjusts the final confidence based on
aggregated signals from all previous levels. No LLM calls.
"""

import logging
from typing import Dict, Any

from RiskDetectionEngine.state import StandardInput

logger = logging.getLogger(__name__)

# Maximum adjustment cap
MAX_ADJUSTMENT = 0.3

# Boost constants
PII_EXPOSURE_BOOST = 0.15
SEVERE_WORD_COUNT_THRESHOLD = 2
SEVERE_WORD_COUNT_BOOST = 0.10
PERSONAL_ATTACK_COUNT_THRESHOLD = 3
PERSONAL_ATTACK_COUNT_BOOST = 0.08
MOB_BULLYING_BOOST = 0.12
GROUP_BULLYING_BOOST = 0.10
DIRECT_ABUSE_BOOST = 0.08


def level4_cumulative_calibrate(
    input_data: StandardInput,
    lv1: Dict[str, Any],
    lv2: Dict[str, Any],
    lv3: Dict[str, Any],
) -> Dict[str, Any]:
    """Pure rule-based cumulative calibration.

    Aggregates signals from levels 1-3 to produce a confidence adjustment
    value in [0, 0.3].

    Adjustment factors:
    - PII exposure: +0.15
    - Severe word count boost (>= 2 severe words): +0.10
    - Personal attack word count boost (>= 3 words): +0.08
    - Mob incitement detected by L3: +0.12
    - Group bullying detected by L3: +0.10
    - Direct abuse detected by L3: +0.08

    Args:
        input_data: The original StandardInput.
        lv1: Level 1 target detection result.
        lv2: Level 2 dictionary check result.
        lv3: Level 3 context verification result.

    Returns:
        dict with keys:
            adjustment (float): Cumulative adjustment in [0, 0.3].
            calibration_note (str): Human-readable explanation of the
                adjustment factors applied.
    """
    adjustment = 0.0
    notes: list[str] = []

    # --- PII exposure: 已在 L2 字典检测计入 initial_score，此处不再重复加分，
    #     避免同一 PII 信号在 L2/L3/L4 三层各自加成、分数虚高。---

    # --- Severe word count boost ---
    matched_words = lv2.get("matched_words", {})
    severe_words = matched_words.get("SEVERE", [])
    if len(severe_words) >= SEVERE_WORD_COUNT_THRESHOLD:
        adjustment += SEVERE_WORD_COUNT_BOOST
        notes.append(
            f"严重攻击词数量>= {SEVERE_WORD_COUNT_THRESHOLD}"
            f"({', '.join(severe_words)}): +{SEVERE_WORD_COUNT_BOOST}"
        )

    # --- Personal attack word count boost ---
    personal_words = matched_words.get("PERSONAL_ATTACK", [])
    if len(personal_words) >= PERSONAL_ATTACK_COUNT_THRESHOLD:
        adjustment += PERSONAL_ATTACK_COUNT_BOOST
        notes.append(
            f"人身攻击词数量>= {PERSONAL_ATTACK_COUNT_THRESHOLD}"
            f"({', '.join(personal_words)}): +{PERSONAL_ATTACK_COUNT_BOOST}"
        )

    # --- Mob / group bullying boost from L3 ---
    bullying_type = lv3.get("bullying_type", "none")
    if bullying_type == "mob_incitement":
        adjustment += MOB_BULLYING_BOOST
        notes.append(f"煽动围攻检测: +{MOB_BULLYING_BOOST}")
    elif bullying_type == "group_bullying":
        adjustment += GROUP_BULLYING_BOOST
        notes.append(f"群体霸凌检测: +{GROUP_BULLYING_BOOST}")
    elif bullying_type == "direct_abuse":
        adjustment += DIRECT_ABUSE_BOOST
        notes.append(f"直接辱骂检测: +{DIRECT_ABUSE_BOOST}")

    # --- Cross-level: has_target + high L3 likelihood bonus ---
    if lv1.get("has_target") and lv3.get("bullying_likelihood", 0.0) >= 0.7:
        cross_bonus = 0.05
        adjustment += cross_bonus
        notes.append(f"明确攻击目标+高欺凌可能性交叉验证: +{cross_bonus}")

    # --- Clamp to maximum ---
    clamped = min(adjustment, MAX_ADJUSTMENT)

    calibration_note = "; ".join(notes) if notes else "无额外校准因子"

    result: Dict[str, Any] = {
        "adjustment": round(clamped, 4),
        "calibration_note": calibration_note,
    }

    logger.info(
        "level4_cumulative_calibrate: adjustment=%.4f note=%s",
        clamped,
        calibration_note,
    )
    return result
