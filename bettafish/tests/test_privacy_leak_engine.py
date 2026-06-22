import asyncio
import unittest

from RiskDetectionEngine.engines.privacy_leak.engine import PrivacyLeakDetectionEngine
from RiskDetectionEngine.state import StandardInput


class PrivacyLeakEngineTestCase(unittest.TestCase):
    def run_detect(self, text):
        engine = PrivacyLeakDetectionEngine(llm_client=None, config={"threshold": 0.7})
        data = StandardInput(
            source_id="unit",
            text=text,
            source_table="unit_table",
            platform="unit",
        )
        return asyncio.run(engine.detect(data))

    def test_doxxing_with_phone_and_id_card_triggers_high_risk(self):
        output = self.run_detect(
            "大家人肉他，手机号13812345678，身份证110101199003071234，转发曝光。"
        )

        self.assertTrue(output.triggered)
        self.assertGreaterEqual(output.confidence, 0.9)
        self.assertIn("privacy_leak_likelihood", output.level3_result)

    def test_phone_is_not_counted_as_qq_number(self):
        output = self.run_detect("联系电话13812345678，请尽快处理。")

        pii_hits = output.level1_result["pii_hits"]
        self.assertIn("phone", pii_hits)
        self.assertNotIn("qq", pii_hits)


if __name__ == "__main__":
    unittest.main()
