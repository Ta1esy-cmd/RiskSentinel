"""回归测试：锁定第二优先级三处修复的行为。

- #9 / #10：统一脱敏工具覆盖 phone/id_card/email/qq 四类，
  生产路径（agent）与 demo 路径均不再明文留存 PII。
- #11：网暴 L1/L3 LLM 宕机时，降级为「L2 字典主导」融合，
  明文「去死/傻逼」在故障窗口内仍能检出，不因 skip 被跳过。
"""

import asyncio
import unittest

from RiskDetectionEngine.masking import mask_text, mask_payload, mask_value
from RiskDetectionEngine.engines.cyberbullying.engine import CyberbullyingDetectionEngine
from RiskDetectionEngine.engines.cyberbullying.target_detect import level1_target_detect
from RiskDetectionEngine.state import StandardInput


# ──────────────────────────────────────────────────────────────────────
# 统一脱敏工具
# ──────────────────────────────────────────────────────────────────────
class MaskTextTestCase(unittest.TestCase):
    """mask_text 必须覆盖全部四类 PII。"""

    def test_masks_phone_and_id_card(self):
        out = mask_text("电话13812345678，身份证11010119900307391X")
        self.assertNotIn("13812345678", out)
        self.assertNotIn("11010119900307391X", out)
        self.assertIn("***", out)

    def test_masks_email(self):
        # #10：旧 demo 实现只脱敏 phone/id_card，邮箱明文留存。
        out = mask_text("联系我 user123@example.com 谢谢")
        self.assertNotIn("user123@example.com", out)
        self.assertNotIn("user123@", out)

    def test_masks_qq(self):
        # #10：QQ 明文留存问题。
        out = mask_text("加我QQ 123456789 详聊")
        self.assertNotIn("123456789", out)

    def test_email_numeric_local_part_not_double_counted_as_qq(self):
        # 邮箱 123456789@qq.com：脱敏 email 整体后，QQ 正则不应再把
        # @ 前的数字串单独命中一次（避免输出里出现两处脱敏占位）。
        out = mask_text("123456789@qq.com")
        # @ 两侧都不应残留可识别数字串
        self.assertNotIn("123456789@", out)
        self.assertNotIn("@qq.com", out)

    def test_non_string_passthrough(self):
        self.assertEqual(mask_text(None), None)
        self.assertEqual(mask_text(123), 123)

    def test_short_value_full_mask(self):
        self.assertEqual(mask_value("abc"), "***")
        self.assertEqual(mask_value("ab"), "**")


class MaskPayloadTestCase(unittest.TestCase):
    """mask_payload 递归脱敏结构化数据。"""

    def test_recursive_dict_list(self):
        payload = {
            "text": "手机13812345678",
            "nested": [{"x": "邮箱a@b.com"}],
        }
        out = mask_payload(payload)
        self.assertNotIn("13812345678", out["text"])
        self.assertNotIn("a@b.com", out["nested"][0]["x"])

    def test_depth_limit_prevents_stack_overflow(self):
        # #13 兜底：深嵌套不应炸栈，超过上限后原样返回深层节点。
        deep = "x"
        for _ in range(2000):
            deep = [deep]
        # 不应抛 RecursionError
        mask_payload(deep)


# ──────────────────────────────────────────────────────────────────────
# 网暴降级：LLM 宕机
# ──────────────────────────────────────────────────────────────────────
class _FailingLLM:
    """模拟 LLM 调用始终失败的 client。"""

    async def ainvoke(self, system_prompt, user_prompt, **kwargs):
        raise RuntimeError("simulated LLM outage")

    @staticmethod
    def parse_json_response(text):
        from RiskDetectionEngine.llm.client import LLMClient
        return LLMClient.parse_json_response(text)


class CyberbullyingDegradeTestCase(unittest.TestCase):
    """#11：LLM 宕机时明文攻击词仍应被检出。"""

    def _engine(self):
        return CyberbullyingDetectionEngine(_FailingLLM(), {"threshold": 0.7})

    def _detect(self, text):
        data = StandardInput(
            source_id="t", text=text, source_table="t", platform="t", metadata={}
        )
        return asyncio.run(self._engine().detect(data))

    def test_l1_failure_returns_skip_false(self):
        # 直接验证 level1 在 LLM 异常时不再设置 skip=True（那是 #11 的根因）。
        result = asyncio.run(level1_target_detect(_FailingLLM(), "去死"))
        self.assertFalse(result["skip"], "LLM 失败时应 skip=False，把判定权交给 L2 字典")

    def test_severe_word_detected_without_llm(self):
        # LLM 全程失败：明文「去死」必须仍触发，且 confidence >= 阈值。
        out = self._detect("你去死吧")
        self.assertTrue(out.triggered, "明文「去死」在 LLM 宕机时仍应触发")
        self.assertGreaterEqual(out.confidence, 0.7)

    def test_personal_attack_detected_without_llm(self):
        out = self._detect("你就是个傻逼")
        self.assertTrue(out.triggered, "明文「傻逼」在 LLM 宕机时仍应触发")

    def test_clean_text_not_triggered_without_llm(self):
        # 降级不应引入误报：无攻击词的正常文本仍不触发。
        out = self._detect("今天天气真好，适合散步")
        self.assertFalse(out.triggered)


if __name__ == "__main__":
    unittest.main()
