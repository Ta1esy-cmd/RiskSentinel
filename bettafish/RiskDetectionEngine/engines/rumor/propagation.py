"""谣言引擎 — 第四级: 传播特征校准

纯规则校准, 不使用 LLM。根据传播数据特征 (转发/评论比)、
事实冲突信号和来源风险进行最终校准, 返回调整分数。
"""

import logging
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


def level4_propagation_calibrate(
    input_data,
    lv1: dict,
    lv2: dict,
    lv3: dict,
) -> dict:
    """基于传播特征和前三级结果进行校准。

    Parameters
    ----------
    input_data : StandardInput
        标准化输入数据, ``metadata`` 字段中可能包含传播统计信息。
    lv1 : dict
        第一级规则初筛结果。
    lv2 : dict
        第二级语义检测结果。
    lv3 : dict
        第三级事实核查结果。

    Returns
    -------
    dict
        包含 ``adjustment`` (0-0.3) 和 ``calibration_note`` 的校准结果。
    """
    adjustment = 0.0
    notes: List[str] = []

    # 从 metadata 中提取传播数据
    metadata = {}
    if hasattr(input_data, "metadata") and isinstance(input_data.metadata, dict):
        metadata = input_data.metadata

    shares = metadata.get("shares", 0) or 0
    comments = metadata.get("comments", 0) or 0
    likes = metadata.get("likes", 0) or 0
    reposts = metadata.get("reposts", 0) or 0

    # ------------------------------------------------------------------
    # 1. 水军特征检测: 高转发低评论 (转发/评论 > 10 且转发 > 100)
    # ------------------------------------------------------------------
    if comments > 0 and shares > 0:
        ratio = shares / comments
        if ratio > 10 and shares > 100:
            water_army_score = 0.15
            adjustment += water_army_score
            notes.append(
                f"水军嫌疑 (转发={shares}, 评论={comments}, 比值={ratio:.1f})"
            )
    elif shares > 500 and comments < 10:
        # 极端情况: 转发很多但几乎无评论
        adjustment += 0.2
        notes.append(
            f"疑似水军刷量 (转发={shares}, 评论={comments})"
        )

    # ------------------------------------------------------------------
    # 2. 事实冲突信号: 已在 L3 经 fact_adjustment 计入融合（engine._fuse_confidence
    #    中 fact_adjustment*0.15），此处不再重复加分，避免同一证据跨级双重计分。
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # 3. 高风险来源加权: lv1 判定为高风险来源
    # ------------------------------------------------------------------
    if isinstance(lv1, dict):
        source_type = lv1.get("source_type", "")
        initial_score = lv1.get("initial_score", 0.3)

        if source_type == "risky_author":
            adjustment += 0.1
            risk_signals = lv1.get("risk_signals", [])
            notes.append(
                f"高风险来源 (来源类型={source_type}, "
                f"风险信号={risk_signals})"
            )
        elif source_type == "low_credibility":
            adjustment += 0.05
            notes.append(f"低可信来源 (初始分={initial_score:.2f})")

    # ------------------------------------------------------------------
    # 4. 语义高危信号: lv2 多维度综合高分
    # ------------------------------------------------------------------
    if isinstance(lv2, dict):
        dimension_scores = lv2.get("dimension_scores", {})
        if isinstance(dimension_scores, dict):
            high_dims = [
                dim for dim, score in dimension_scores.items()
                if isinstance(score, (int, float)) and score >= 0.7
            ]
            if len(high_dims) >= 3:
                adjustment += 0.1
                notes.append(f"多维度高危 ({len(high_dims)}个维度>=0.7: {high_dims})")

    # ------------------------------------------------------------------
    # 5. 煽动性传播指标: 极高的点赞/评论比
    # ------------------------------------------------------------------
    if likes > 10000 and comments > 0:
        like_comment_ratio = likes / comments
        if like_comment_ratio > 50:
            adjustment += 0.05
            notes.append(
                f"高点赞低评论比 (比值={like_comment_ratio:.1f})"
            )

    # ------------------------------------------------------------------
    # 校准上限: 0 ~ 0.3
    # ------------------------------------------------------------------
    adjustment = min(max(adjustment, 0.0), 0.3)

    calibration_note = "; ".join(notes) if notes else "无显著传播风险特征"

    result: dict = {
        "adjustment": round(adjustment, 4),
        "calibration_note": calibration_note,
    }

    logger.debug("传播特征校准结果: adjustment=%.4f, note=%s", adjustment, calibration_note)

    return result
