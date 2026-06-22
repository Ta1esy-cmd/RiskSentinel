"""
Level 4 - Pure rule-based context calibration for improper speech detection.

Adjusts the final risk score based on signals gathered from the
previous three levels.  No LLM calls -- purely deterministic rules.
"""

from typing import List


def level4_context_calibrate(
    input_data,
    lv1: dict,
    lv2: dict,
    lv3: dict,
) -> dict:
    """Apply deterministic calibration adjustments on top of prior levels.

    Parameters
    ----------
    input_data : StandardInput
        The original input data record (used for metadata/context if needed).
    lv1 : dict
        Result from ``level1_compliance_check``.
    lv2 : dict
        Result from ``level2_topic_classify``.
    lv3 : dict
        Result from ``level3_stance_detect``.

    Returns
    -------
    dict with keys:
        adjustment       : float  – Score adjustment in [-0.05, 0.3]
        calibration_note : str    – Human-readable explanation
    """
    adjustments: List[float] = []
    notes: List[str] = []

    # ---- 1. Forced high risk from Level 1 -----------------------------------
    if lv1.get("forced_high_risk"):
        adjustments.append(0.15)
        notes.append("Level-1命中合规红线(+0.15)")

    # ---- 2. Malicious distortion stance from Level 3 ------------------------
    stance = lv3.get("stance", "neutral")
    if stance == "malicious_distortion":
        adjustments.append(0.10)
        notes.append("Level-3检测到恶意歪曲立场(+0.10)")
    elif stance == "negative":
        # Mild adjustment for clearly negative stance as well
        adjustments.append(0.03)
        notes.append("Level-3检测到负面立场(+0.03)")

    # ---- 3. Multiple sensitive areas from Level 1 ---------------------------
    sensitive_areas = lv1.get("sensitive_areas", [])
    if len(sensitive_areas) >= 3:
        adjustments.append(0.05)
        notes.append(f"涉及多个敏感领域({','.join(sensitive_areas[:5])})(+0.05)")
    elif len(sensitive_areas) >= 2:
        adjustments.append(0.03)
        notes.append(f"涉及两个敏感领域({','.join(sensitive_areas[:5])})(+0.03)")

    # ---- 4. High sensitivity + high confidence from Level 2 ------------------
    sensitivity = lv2.get("sensitivity", "low")
    lv2_confidence = lv2.get("confidence", 0.0)
    if sensitivity == "high" and lv2_confidence >= 0.8:
        adjustments.append(0.02)
        notes.append("高敏感度且LLM分类置信度高(+0.02)")

    # ---- 5. Extremism indicators from Level 3 --------------------------------
    extremism_indicators = lv3.get("extremism_indicators", [])
    if extremism_indicators and len(extremism_indicators) >= 1:
        adjustments.append(0.02)
        notes.append(f"检测到极端主义指标({len(extremism_indicators)}个)(+0.02)")

    # ---- 6. Level 3 skip / benign signal -------------------------------------
    if stance == "positive" and lv3.get("confidence", 0.0) >= 0.7:
        adjustments.append(-0.02)
        notes.append("正面立场且置信度高(-0.02)")

    # ---- Aggregate -----------------------------------------------------------
    total_adjustment = sum(adjustments)
    # 允许小幅负向（正面立场 -0.02），让"确信的正面立场"能真正下调分数；
    # 旧 max(0.0,...) 把唯一负向调整截为 0，L4 退化为"只奖不罚"、系统性抬高分数。
    total_adjustment = round(min(0.3, max(-0.05, total_adjustment)), 4)

    if not notes:
        calibration_note = "无校准调整"
    else:
        calibration_note = "; ".join(notes)

    return {
        "adjustment": total_adjustment,
        "calibration_note": calibration_note,
    }
