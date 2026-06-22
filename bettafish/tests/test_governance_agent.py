import unittest

from RiskDetectionEngine.governance_agent import (
    build_governance_package,
    export_governance_report,
)


class GovernanceAgentTestCase(unittest.TestCase):
    def _sample_context(self):
        text = "网传某学校食堂食品100%致癌，大家去冲了这个博主，人肉他，手机号13812345678，转发曝光。"
        detection = {
            "results": [{
                "risk_tags": ["谣言", "网络暴力", "隐私泄露"],
                "dominant_tag": "隐私泄露",
                "overall_harmfulness": 0.97,
            }]
        }
        event_report = {
            "summary": {
                "risk_tags": ["谣言", "网络暴力", "隐私泄露"],
                "dominant_tag": "隐私泄露",
            },
            "timeline": [
                {"phase": "起始曝光", "signal": "网传", "detail": "未经证实信息扩散", "risk": "谣言"},
                {"phase": "情绪放大", "signal": "冲了", "detail": "围攻动员出现", "risk": "网络暴力"},
            ],
            "people": [
                {"name": "被曝光对象", "role": "疑似受害者/攻击目标", "evidence": "出现人肉和手机号"},
            ],
        }
        return text, detection, event_report

    def test_build_governance_package_contains_closed_loop_views(self):
        text, detection, event_report = self._sample_context()
        package = build_governance_package(text, detection, event_report, "测试事件")

        self.assertGreaterEqual(len(package["propagation_graph"]["nodes"]), 5)
        self.assertGreaterEqual(len(package["propagation_graph"]["edges"]), 4)
        self.assertGreaterEqual(len(package["propagation_path"]), 2)
        self.assertEqual(package["coordination_detection"]["risk_level"], "高")
        self.assertGreaterEqual(len(package["knowledge_graph"]["entities"]), 4)
        self.assertTrue(package["review_queue"])
        self.assertTrue(package["disposal_records"])
        self.assertIn("报告导出", package["closed_loop"]["stages"])

    def test_export_governance_report_docx_and_pdf(self):
        text, detection, event_report = self._sample_context()
        package = build_governance_package(text, detection, event_report, "测试事件")

        docx_path = export_governance_report(event_report, package, detection, fmt="docx", topic="测试事件")
        pdf_path = export_governance_report(event_report, package, detection, fmt="pdf", topic="测试事件")

        self.assertTrue(docx_path.exists())
        self.assertGreater(docx_path.stat().st_size, 0)
        self.assertTrue(pdf_path.exists())
        self.assertGreater(pdf_path.stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
