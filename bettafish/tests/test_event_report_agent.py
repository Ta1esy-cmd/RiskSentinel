import unittest

from RiskDetectionEngine.event_report_agent import build_event_report, stream_event_report


class EventReportAgentTestCase(unittest.TestCase):
    def test_build_event_report_contains_evolution_people_and_subagents(self):
        risk_result = {
            "risk_tags": ["谣言", "网络暴力", "隐私泄露"],
            "dominant_tag": "隐私泄露",
            "overall_harmfulness": 0.97,
            "fusion_detail": {
                "engine_scores": {
                    "rumor": {"confidence": 0.91, "triggered": True},
                    "cyberbullying": {"confidence": 1.0, "triggered": True},
                    "privacy_leak": {"confidence": 1.0, "triggered": True},
                }
            },
        }
        report = build_event_report(
            text="网传食品100%致癌，大家去冲了这个博主，人肉他，手机号13812345678，转发曝光。",
            risk_result=risk_result,
            topic="测试事件",
        )

        self.assertGreaterEqual(len(report["timeline"]), 3)
        self.assertGreaterEqual(len(report["people"]), 1)
        self.assertNotIn("转发", [item["name"] for item in report["people"]])
        self.assertEqual(len(report["subagent_plan"]), len(report["people"]))
        self.assertEqual(len(report["agent_rounds"]), 5)
        self.assertTrue(report["risk_synthesis"]["compound_risk"])

    def test_stream_event_report_ends_with_report_and_done(self):
        events = list(stream_event_report("网传事件，大家转发曝光。", {}, "测试事件"))

        self.assertEqual(events[-2]["type"], "report")
        self.assertEqual(events[-1]["type"], "done")
        self.assertTrue(any(event["type"] == "agent_step" for event in events))


if __name__ == "__main__":
    unittest.main()
