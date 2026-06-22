from ..state import DecisionResult


class RiskDecisionTree:
    def __init__(self, threshold: float = 0.7):
        self.threshold = threshold

    def evaluate_batch(self, all_results: list) -> DecisionResult:
        total = len(all_results)
        if total == 0:
            return self._build("low", "无检测数据", 0, 0.0, {}, {}, [])

        high_risk_items = [r for r in all_results if r.get("overall_harmfulness", 0) >= self.threshold]
        multi_label_items = [r for r in all_results if r.get("multi_label", False)]
        max_harm = max(r.get("overall_harmfulness", 0) for r in all_results)
        high_ratio = len(high_risk_items) / total

        category_summary = {}
        top_platforms = {}
        for r in all_results:
            for tag in r.get("risk_tags_en", []):
                category_summary[tag] = category_summary.get(tag, 0) + 1
            platform = r.get("platform", "unknown")
            if r.get("overall_harmfulness", 0) >= self.threshold:
                top_platforms[platform] = top_platforms.get(platform, 0) + 1

        level, rule = self._apply_rules(max_harm, high_ratio, multi_label_items, all_results)

        return self._build(level, rule, len(high_risk_items), high_ratio,
                           category_summary, top_platforms)

    def _apply_rules(self, max_harm, ratio, multi_items, all_results):
        """批级风险定级。

        旧实现阈值过低（high 占比门槛 5%、单条多标签即 high、有 1 条触发即
        medium），会把单条噪音放大成整批升级。现提高门槛并加数量/占比门限：
        - high：单条≥0.9 / 高风险占比≥15% / 多标签≥3条或占比≥10% / 触发红线
        - medium：单条≥0.7 且占比≥5% / 占比≥5% / 触发标签≥2条
        """
        total = len(all_results) if all_results else 1
        multi_ratio = len(multi_items) / total

        # --- high：需强证据 ---
        if max_harm >= 0.9:
            return "high", f"单条内容危害性 {max_harm:.2f} >= 0.9"
        if ratio >= 0.15:
            return "high", f"高风险内容占比 {ratio:.1%} >= 15%"
        if len(multi_items) >= 3 or multi_ratio >= 0.10:
            return "high", f"发现 {len(multi_items)} 条多标签风险内容(占比 {multi_ratio:.1%})"
        for r in all_results:
            detail = r.get("improper_detail", {})
            lv1 = detail.get("lv1", {}) if isinstance(detail, dict) else {}
            if lv1.get("forced_high_risk"):
                return "high", "触发法律法规禁止性内容"

        # --- medium：需一定占比或数量，去掉"1条即升级" ---
        if max_harm >= 0.7 and ratio >= 0.08:
            return "medium", f"单条危害性 {max_harm:.2f} 且高风险占比 {ratio:.1%}"
        if ratio >= 0.08:
            return "medium", f"高风险内容占比 {ratio:.1%} >= 8%"
        triggered = [r for r in all_results if r.get("risk_tags_en")]
        if len(triggered) >= 2:
            return "medium", f"发现 {len(triggered)} 条内容触发风险标签"

        return "low", "全量数据未达到风险升级阈值"

    def _build(self, level, rule, high_count, high_ratio,
               category_summary, top_platforms):
        color_map = {"high": "red", "medium": "yellow", "low": "green"}
        cn_map = {"high": "高风险", "medium": "中风险", "low": "低风险"}
        report_map = {"high": "full", "medium": "brief", "low": "summary"}
        trigger_map = {"high": True, "medium": True, "low": False}

        return DecisionResult(
            risk_level=level,
            risk_level_cn=cn_map[level],
            risk_color=color_map[level],
            trigger_report=trigger_map[level],
            report_type=report_map[level],
            rule_matched=rule,
            high_risk_count=high_count,
            high_risk_ratio=round(high_ratio, 4),
            category_summary=category_summary,
            top_platforms=top_platforms,
            suggestions=self._suggestions(level, category_summary)
        )

    def _suggestions(self, level, categories):
        s = []
        if level == "high":
            s.append("建议立即启动舆情应急预案，成立专项处置小组")
            s.append("对高风险内容进行溯源，联系平台进行内容管控")
            s.append("准备官方回应声明，通过权威渠道发布")
        elif level == "medium":
            s.append("建议持续关注舆情发展态势，做好升级预案")
            s.append("对触发风险的内容进行人工复核")

        if categories.get("rumor", 0) > 0:
            s.append("检测到疑似谣言内容，建议通过辟谣平台发布澄清信息")
        if categories.get("cyberbullying", 0) > 0:
            s.append("检测到网络暴力内容，建议对受害者进行保护并处置施暴账号")
        if categories.get("improper_speech", 0) > 0:
            s.append("检测到不当言论内容，建议上报主管部门审核")
        if categories.get("privacy_leak", 0) > 0:
            s.append("检测到隐私泄露或人肉搜索风险，建议立即脱敏、固化证据并限制二次传播")
        return s
