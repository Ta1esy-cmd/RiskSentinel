import asyncio
import unittest

from RiskDetectionEngine.demo_agent import analyze_single_text


class DemoAgentTestCase(unittest.TestCase):
    def test_mixed_security_sample_returns_multilabel_workflow(self):
        text = (
            "网传某学校食堂食品100%致癌，官方隐瞒，大家去冲了这个博主，"
            "人肉他，手机号13812345678，身份证110101199003071234，"
            "转发曝光，这种人就是垃圾。"
        )
        result = asyncio.run(analyze_single_text(text))
        record = result["results"][0]

        self.assertIn("谣言", record["risk_tags"])
        self.assertIn("网络暴力", record["risk_tags"])
        self.assertIn("隐私泄露", record["risk_tags"])
        self.assertTrue(record["multi_label"])
        self.assertEqual(len(record["workflow_trace"]), 4)
        self.assertEqual(result["decision"]["risk_level"], "high")

    def test_normal_sample_stays_low_risk(self):
        result = asyncio.run(analyze_single_text("今天学校发布了食堂菜单更新通知。"))
        record = result["results"][0]

        self.assertEqual(record["risk_tags"], [])
        self.assertEqual(record["verdict"], "低风险")
        self.assertEqual(result["decision"]["risk_level"], "low")


if __name__ == "__main__":
    unittest.main()
