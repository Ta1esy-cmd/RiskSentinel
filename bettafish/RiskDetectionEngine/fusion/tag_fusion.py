from ..state import EngineOutput

TAG_PRIORITY = {
    "privacy_leak": 4,
    "improper_speech": 3,
    "rumor": 2,
    "cyberbullying": 1,
}

TAG_CN = {
    "rumor": "谣言",
    "cyberbullying": "网络暴力",
    "improper_speech": "妄评妄议",
    "privacy_leak": "隐私泄露",
}


class TagFusion:
    def fuse(self, results: dict, threshold: float = 0.7) -> dict:
        tags = []
        tag_details = []

        for engine_name, result in results.items():
            if result.triggered:
                tags.append(engine_name)
                tag_details.append({
                    "tag": TAG_CN.get(engine_name, engine_name),
                    "tag_en": engine_name,
                    "confidence": round(result.confidence, 4),
                    "judgment_basis": result.judgment_basis[:200]
                })

        dominant_tag = None
        if len(tags) == 1:
            dominant_tag = tags[0]
        elif len(tags) > 1:
            dominant_tag = max(
                tags,
                key=lambda t: (TAG_PRIORITY.get(t, 0), results[t].confidence)
            )

        triggered_results = [results[t] for t in tags]
        # 综合危害性取「主导引擎分」与「所有触发引擎最大分」中较高者，
        # 并对多标签复合风险叠加奖励（每多一个触发引擎 +0.05，上限 1.0）。
        # 旧实现用算术平均，会使多标签（更危险）内容得分反低于单标签，已废弃。
        if triggered_results:
            # 危害性取所有触发引擎的最高分（旧 max(dominant_conf, max_conf) 因主导引擎
            # 必为触发集子集而恒等于 max_conf，主导优先级权重失效，已简化为 max_conf）。
            # 主导引擎仅用于报告归因（dominant_tag），不参与危害性计算。
            max_conf = max(r.confidence for r in triggered_results)
            multi_bonus = 0.05 * (len(triggered_results) - 1)
            overall_harmfulness = min(1.0, max_conf + multi_bonus)
        else:
            overall_harmfulness = 0.0

        all_violations = []
        for r in triggered_results:
            all_violations.extend(r.violation_segments)

        # 透传 improper 红线标记，供决策树 forced_high_risk 分支判定
        # （否则 decision_tree 读 improper_detail.lv1.forced_high_risk 永不命中）。
        improper_res = results.get("improper_speech")
        improper_lv1 = getattr(improper_res, "level1_result", None)
        improper_detail = {"lv1": improper_lv1} if isinstance(improper_lv1, dict) else {}

        return {
            "risk_tags": [TAG_CN[t] for t in tags],
            "risk_tags_en": tags,
            "dominant_tag": TAG_CN.get(dominant_tag, ""),
            "dominant_tag_en": dominant_tag or "",
            "overall_harmfulness": round(overall_harmfulness, 4),
            "tag_details": tag_details,
            "engine_scores": {
                name: {
                    "confidence": round(result.confidence, 4),
                    "triggered": result.triggered,
                    "judgment_basis": result.judgment_basis,
                }
                for name, result in results.items()
            },
            "multi_label": len(tags) >= 2,
            "violation_segments": all_violations,
            "improper_detail": improper_detail,
        }
