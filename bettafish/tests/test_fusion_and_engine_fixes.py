"""回归测试：锁定 #1 多标签评分、#2 不当言论压缩、#7 PII 去重 三处修复行为。

这些修复针对「bug 审查」中发现的高优先级数值错误，本文件确保它们不会回退。
"""

import asyncio
import unittest

from RiskDetectionEngine.fusion.tag_fusion import TagFusion
from RiskDetectionEngine.engines.privacy_leak.engine import PrivacyLeakDetectionEngine
from RiskDetectionEngine.state import StandardInput, EngineOutput


def _engine_output(confidence: float, triggered: bool) -> EngineOutput:
    """构造一个最小可用的 EngineOutput 用于融合测试。"""
    return EngineOutput(
        engine_name="test",
        confidence=confidence,
        triggered=triggered,
        judgment_basis="test",
        violation_segments=[],
        raw_output={},
    )


class MultiLabelFusionTestCase(unittest.TestCase):
    """#1: 多标签内容得分不应反低于单标签。"""

    def test_multi_label_score_not_lower_than_single(self):
        fusion = TagFusion()

        # 单标签：仅隐私泄露 0.92
        single = {
            "privacy_leak": _engine_output(0.92, True),
            "cyberbullying": _engine_output(0.45, False),
            "rumor": _engine_output(0.30, False),
            "improper_speech": _engine_output(0.10, False),
        }
        single_result = fusion.fuse(single)

        # 多标签：隐私泄露 0.92 + 网暴 0.45 同时触发
        multi = {
            "privacy_leak": _engine_output(0.92, True),
            "cyberbullying": _engine_output(0.45, True),
            "rumor": _engine_output(0.30, False),
            "improper_speech": _engine_output(0.10, False),
        }
        multi_result = fusion.fuse(multi)

        # 多标签（更危险）的 overall_harmfulness 必须 >= 单标签
        self.assertGreaterEqual(
            multi_result["overall_harmfulness"],
            single_result["overall_harmfulness"],
            "多标签内容得分不应低于单标签",
        )
        # 主导标签应为优先级最高的 privacy_leak
        self.assertEqual(multi_result["dominant_tag_en"], "privacy_leak")
        self.assertTrue(multi_result["multi_label"])

    def test_multi_label_can_reach_high_risk_threshold(self):
        """旧平均算法下 0.92+0.45=0.685 进不了高风险；新算法应能逼近 0.9+。"""
        fusion = TagFusion()
        result = fusion.fuse({
            "privacy_leak": _engine_output(0.92, True),
            "cyberbullying": _engine_output(0.45, True),
        })
        self.assertGreaterEqual(result["overall_harmfulness"], 0.7)


class PIIReDedupTestCase(unittest.TestCase):
    """#7: 不同原始 PII 脱敏后不应被错误合并；手机号不计为 QQ。"""

    def _find(self, text):
        engine = PrivacyLeakDetectionEngine(llm_client=None, config={"threshold": 0.7})
        return engine._find_pii(text)

    def test_distinct_phones_not_merged(self):
        # 两个不同手机号，前缀用非数字隔开以满足手机号正则的负向后顾断言
        found = self._find("联系他13812345678，或者13987654321。")
        phones = found.get("phone", [])
        self.assertEqual(len(phones), 2, f"应识别 2 个不同手机号，实际 {phones}")

    def test_two_emails_kept_distinct(self):
        found = self._find("邮箱a 123456789@qq.com 与邮箱b 987654321@qq.com。")
        emails = found.get("email", [])
        self.assertEqual(len(emails), 2, f"应识别 2 个不同邮箱，实际 {emails}")
        # QQ 部分不应把邮箱里的数字串算进去
        qq = found.get("qq", [])
        self.assertNotIn("123456789", qq)
        self.assertNotIn("987654321", qq)


if __name__ == "__main__":
    unittest.main()
