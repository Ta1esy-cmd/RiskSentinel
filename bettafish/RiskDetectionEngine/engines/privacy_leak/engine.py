"""Privacy leak / doxxing detection engine.

This engine is intentionally deterministic for the first pass. It detects
personally identifiable information, doxxing intent, and mass-exposure cues
without relying on an LLM call, so it can serve as a stable security baseline.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from RiskDetectionEngine.engines.base import BaseDetectionEngine
from RiskDetectionEngine.engines.common.slang_dict import DOXXING_SLANG
from RiskDetectionEngine.state import StandardInput


PII_PATTERNS = {
    "phone": re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)"),
    "id_card": re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"),
    "email": re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    # QQ 要求前置关键词（qq/扣扣/q群/加群/企鹅），避免任意 6-12 位数字
    # （订单号/金额/帖子ID/时间戳）被误判为 QQ 号推高 PII 计数。
    "qq": re.compile(r"(?i)(?:qq|扣扣|q群|加群|企鹅)[：:\s]*[1-9]\d{5,11}"),
}

ADDRESS_HINTS = [
    "住址", "地址", "家住", "家庭住址", "门牌号", "小区", "楼栋", "单元",
    "宿舍", "寝室", "办公室", "工位", "公司地址", "学校地址",
]

DOXXING_PHRASES = [
    "人肉", "开盒", "盒武器", "扒出来", "扒一扒", "曝光他", "曝光她",
    "曝光出来", "挂出来", "发出来", "把他找出来", "把她找出来",
    "谁有他地址", "谁有她地址", "求地址", "求电话", "找到他家",
    "找到她家", "全网曝光", "扩散一下", "转发曝光",
]
DOXXING_PHRASES += DOXXING_SLANG  # 合并开盒/社死黑话变体（降变形表达漏报）

MASS_TARGET_PHRASES = [
    "一起去", "都去", "大家去", "集体打", "集体举报", "冲了他",
    "冲了她", "让他社死", "让她社死", "别让他好过", "别让她好过",
]


def _mask_value(value: str) -> str:
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:3]}***{value[-3:]}"


class PrivacyLeakDetectionEngine(BaseDetectionEngine):
    """Detect privacy leakage, doxxing attempts, and exposure mobilization."""

    @property
    def engine_name(self) -> str:
        return "privacy_leak"

    async def level1_rule_filter(self, data: StandardInput) -> Dict[str, Any]:
        text = data.text or ""
        pii_hits = self._find_pii(text)
        doxxing_hits = [kw for kw in DOXXING_PHRASES if kw in text]
        address_hits = [kw for kw in ADDRESS_HINTS if kw in text]

        initial_score = 0.0
        if pii_hits:
            initial_score = max(initial_score, 0.45)
        if doxxing_hits:
            initial_score = max(initial_score, 0.35)
        if address_hits:
            initial_score = max(initial_score, 0.25)

        skip = not pii_hits and not doxxing_hits and not address_hits
        return {
            "skip": skip,
            "initial_score": initial_score,
            "pii_hits": pii_hits,
            "doxxing_phrases": doxxing_hits,
            "address_hints": address_hits,
        }

    async def level2_llm_detect(
        self,
        data: StandardInput,
        lv1: Dict[str, Any],
    ) -> Dict[str, Any]:
        text = data.text or ""
        pii_hits = lv1.get("pii_hits", {})
        doxxing_hits = lv1.get("doxxing_phrases", [])
        mass_hits = [kw for kw in MASS_TARGET_PHRASES if kw in text]

        exact_pii_count = sum(len(values) for values in pii_hits.values())
        initial_score = float(lv1.get("initial_score", 0.0))
        if exact_pii_count >= 2:
            initial_score = max(initial_score, 0.65)
        if exact_pii_count and doxxing_hits:
            initial_score = max(initial_score, 0.8)
        if mass_hits and (exact_pii_count or doxxing_hits):
            initial_score = max(initial_score, 0.75)

        severity = "none"
        if initial_score >= 0.8:
            severity = "high"
        elif initial_score >= 0.55:
            severity = "medium"
        elif initial_score > 0:
            severity = "low"

        return {
            "initial_score": min(initial_score, 1.0),
            "severity": severity,
            "pii_types": list(pii_hits.keys()),
            "exact_pii_count": exact_pii_count,
            "doxxing_phrases": doxxing_hits,
            "mass_target_phrases": mass_hits,
            "suspicious_segments": self._build_segments(pii_hits, doxxing_hits, mass_hits),
        }

    async def level3_context_verify(
        self,
        data: StandardInput,
        lv1: Dict[str, Any],
        lv2: Dict[str, Any],
    ) -> Dict[str, Any]:
        has_pii = bool(lv1.get("pii_hits"))
        has_doxxing = bool(lv2.get("doxxing_phrases"))
        has_mobilization = bool(lv2.get("mass_target_phrases"))

        likelihood = 0.0
        context_type = "none"
        if has_pii and has_doxxing:
            # LV2 反映 PII+人肉的"强度信号"(initial_score)，此处反映"人肉意图
            # 确认"——两个维度互补（强度 vs 意图），不视为重复计分。
            likelihood = 0.9
            context_type = "pii_with_doxxing_intent"
        elif has_pii and has_mobilization:
            likelihood = 0.82
            context_type = "pii_with_mob_mobilization"
        elif has_pii:
            likelihood = 0.62
            context_type = "direct_pii_exposure"
        elif has_doxxing:
            likelihood = 0.5
            context_type = "doxxing_intent"

        return {
            "privacy_leak_likelihood": likelihood,
            "context_type": context_type,
            "suspicious_segments": lv2.get("suspicious_segments", []),
            "reasoning": self._reasoning(context_type, lv1, lv2),
        }

    def level4_calibration(
        self,
        data: StandardInput,
        lv1: Dict[str, Any],
        lv2: Dict[str, Any],
        lv3: Dict[str, Any],
    ) -> Dict[str, Any]:
        adjustment = 0.0
        notes: List[str] = []

        pii_types = lv2.get("pii_types", [])
        if "id_card" in pii_types:
            adjustment += 0.12
            notes.append("身份证号属于高敏个人信息(+0.12)")
        if "phone" in pii_types:
            adjustment += 0.08
            notes.append("手机号可直接触达个人(+0.08)")
        if lv2.get("mass_target_phrases"):
            adjustment += 0.08
            notes.append("存在围攻/扩散动员语义(+0.08)")
        if lv2.get("exact_pii_count", 0) >= 3:
            adjustment += 0.06
            notes.append("同一内容暴露多项个人信息(+0.06)")

        return {
            "adjustment": round(min(adjustment, 0.3), 4),
            "calibration_note": "; ".join(notes) if notes else "无额外隐私泄露校准因子",
        }

    def _fuse_confidence(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> float:
        rule_score = float(lv1.get("initial_score", 0.0))
        pii_score = float(lv2.get("initial_score", 0.0))
        context_score = float(lv3.get("privacy_leak_likelihood", 0.0))
        calibration_adj = float(lv4.get("adjustment", 0.0))
        # 纯加权和，权重和 = 0.15+0.45+0.3+0.1 = 1.0
        # （旧实现权重和虽为 1.0，但 calibration 裸加可突破上限；现并入加权）
        fused = (
            rule_score * 0.15
            + pii_score * 0.45
            + context_score * 0.3
            + calibration_adj * 0.1
        )
        # 纯人肉/开盒动员（如"开盒""扒皮""送花圈""社死动员"）即使尚未暴露
        # 实际 PII，也构成隐私侵害风险——人肉动员本身就是现实威胁，漏报后果
        # 严重，故保底高于阈值 0.65 触发。此类误报的真正根源是 slang 词表中的
        # 歧义词（如"底裤/翻旧账"），由词表清洗（B 类）解决，而非降低 floor。
        has_doxxing = bool(lv2.get("doxxing_phrases"))
        has_pii = bool(lv1.get("pii_hits"))
        if has_doxxing and not has_pii:
            fused = max(fused, 0.72)
        return max(0.0, min(1.0, fused))

    def _build_judgment(self, lv1: dict, lv2: dict, lv3: dict, lv4: dict) -> str:
        parts: List[str] = []
        pii_hits = lv1.get("pii_hits", {})
        if pii_hits:
            parts.append(f"[L1] 检测到个人信息类型: {', '.join(pii_hits.keys())}")
        if lv2.get("doxxing_phrases"):
            parts.append(f"[L2] 人肉/曝光意图: {', '.join(lv2['doxxing_phrases'][:5])}")
        if lv2.get("mass_target_phrases"):
            parts.append(f"[L2] 扩散动员语义: {', '.join(lv2['mass_target_phrases'][:5])}")
        if lv3.get("context_type") and lv3.get("context_type") != "none":
            parts.append(f"[L3] 上下文类型: {lv3['context_type']}")
        if lv4.get("calibration_note"):
            parts.append(f"[L4] {lv4['calibration_note']}")
        return "; ".join(parts) if parts else "未发现明显隐私泄露风险"

    def _find_pii(self, text: str) -> Dict[str, List[str]]:
        found: Dict[str, List[str]] = {}
        raw_hits = {
            pii_type: pattern.findall(text)
            for pii_type, pattern in PII_PATTERNS.items()
        }
        phone_values = set(raw_hits.get("phone", []))
        id_values = set(raw_hits.get("id_card", []))
        email_values = set(raw_hits.get("email", []))

        for pii_type, values in raw_hits.items():
            if pii_type == "qq":
                # QQ 正则范围宽（6-12 位数字），会误命中手机号、身份证号、
                # 以及邮箱中的纯数字部分（如 123456789@qq.com）。先排除这些
                # 已被更高优先级模式分类的原始值，避免同一 PII 被重复计数。
                values = [
                    value for value in values
                    if value not in phone_values
                    and value not in id_values
                    and not any(value in email or email.startswith(value) for email in email_values)
                ]
            # 在「原始值」层面去重后再脱敏——旧实现对脱敏后的字符串去重，
            # 首尾三位相同的两个不同号码会被错误合并，导致 exact_pii_count 偏低、
            # 触发阈值（≥2/≥3）判定失真。
            unique_raw = sorted(set(values))
            if unique_raw:
                found[pii_type] = [_mask_value(v) for v in unique_raw]
        return found

    def _build_segments(
        self,
        pii_hits: Dict[str, List[str]],
        doxxing_hits: List[str],
        mass_hits: List[str],
    ) -> List[Dict[str, Any]]:
        segments: List[Dict[str, Any]] = []
        for pii_type, values in pii_hits.items():
            segments.append({"source": "privacy_pattern", "type": pii_type, "values": values})
        for phrase in doxxing_hits:
            segments.append({"source": "doxxing_phrase", "text": phrase})
        for phrase in mass_hits:
            segments.append({"source": "mobilization_phrase", "text": phrase})
        return segments

    @staticmethod
    def _reasoning(context_type: str, lv1: Dict[str, Any], lv2: Dict[str, Any]) -> str:
        if context_type == "pii_with_doxxing_intent":
            return "内容同时包含个人信息和人肉/曝光意图，具备现实伤害风险。"
        if context_type == "pii_with_mob_mobilization":
            return "内容包含个人信息且伴随扩散或围攻动员，可能诱发二次传播。"
        if context_type == "direct_pii_exposure":
            return "内容直接暴露可识别个人的信息，需要脱敏和人工复核。"
        if context_type == "doxxing_intent":
            return "内容存在人肉或曝光意图，但未识别到明确个人信息。"
        return "未发现足以构成隐私泄露的上下文。"
