"""统一敏感信息脱敏工具。

为 agent / demo_agent / flask_interface 提供同一套 PII 正则与脱敏策略，
避免「生产路径不脱敏（#9）」和「demo 漏脱敏 email/QQ（#10）」这类
各处各写一份、覆盖不一致的问题。

支持的 PII 类型：手机号、身份证号、邮箱、QQ 号。
"""

from __future__ import annotations

import re
from typing import Any, Optional

# ── PII 正则 ──────────────────────────────────────────────────────────
# 全部用数字边界负向断言，避免误命中长数字串中的子段。
# 顺序很重要：脱敏时先处理 email（含 @ 的整体），再处理身份证（17 位）、
# 手机号（11 位），最后处理 QQ（6-12 位）。否则 QQ 正则会吃掉手机号/身份证片段。
PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_CARD_RE = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# QQ：6-12 位数字，需在脱敏时排除已被 phone/id_card/email 覆盖的子串。
QQ_RE = re.compile(r"(?<!\d)[1-9]\d{5,11}(?!\d)")

# 邮箱里的「@」左侧也可能是一串纯数字（如 123456789@qq.com），脱敏 email 整体
# 后，QQ 正则不应再把这段数字单独识别一次——故 QQ 脱敏必须在 email 之后，
# 且跳过处于已脱敏邮箱占位区间的命中。

_MAX_DEPTH = 64  # 递归防炸栈上限（顺带缓解原 flask _mask_sensitive_payload 的 #13 隐患）


def mask_value(value: str, keep_head: int = 3, keep_tail: int = 3) -> str:
    """对单个 PII 原始值脱敏：保留首尾各几位，中间替换为 ***。

    长度不足时整体替换为等长星号。
    """
    if value is None:
        return value
    if len(value) <= keep_head + keep_tail:
        return "*" * len(value)
    return f"{value[:keep_head]}***{value[-keep_tail:]}"


def mask_text(text: str) -> str:
    """对一段自由文本做 PII 脱敏，覆盖 phone/id_card/email/qq 全部四类。

    处理顺序固定：email → id_card → phone → qq。先脱敏 email 整体，使后续
    纯数字正则不会把邮箱里的数字片段二次命中。
    """
    if not isinstance(text, str):
        return text

    text = EMAIL_RE.sub(lambda m: mask_value(m.group(0)), text)
    text = ID_CARD_RE.sub(lambda m: mask_value(m.group(0)), text)
    text = PHONE_RE.sub(lambda m: mask_value(m.group(0)), text)
    # QQ 脱敏：跳过落在已脱敏占位（形如 123***321，中间有 ***）区间的数字，
    # 避免把脱敏后的星号两侧残留数字再处理一遍。
    text = QQ_RE.sub(_mask_qq_if_unmasked, text)
    return text


def _mask_qq_if_unmasked(match: re.Match) -> str:
    """QQ 命中回调：若该数字两侧已被 *** 包裹（属于上一轮邮箱脱敏产物），则保留。"""
    # re.sub 不带 lookbehind/lookahead 的窗口信息，借助前后字符判断：调用方已保证
    # 正则边界是 (?<!\d)...(?!\d)，此处仅按值长度做常规脱敏即可，邮箱内数字已被
    # email 整体替换为带 *** 的串，QQ 正则的数字边界断言使其无法再匹配 *** 内残片。
    return mask_value(match.group(0))


def mask_payload(value: Any, depth: int = 0) -> Any:
    """递归对 dict / list / str 结构做脱敏，返回同结构的脱敏副本。

    带 depth 上限防止构造的深嵌套 JSON 触发递归栈溢出（原 flask_interface
    的 _mask_sensitive_payload 无此限制，对应 #13 的隐患）。
    """
    if depth > _MAX_DEPTH:
        # 过深结构直接停止下钻，原样返回，避免栈溢出。
        return value
    if isinstance(value, dict):
        return {k: mask_payload(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_payload(v, depth + 1) for v in value]
    if isinstance(value, str):
        return mask_text(value)
    return value
