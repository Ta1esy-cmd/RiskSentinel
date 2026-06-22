"""
Report Engine text processing utilities — shared sensitivity helpers.
"""

# Sensitivity mapping for fallback desensitization (only used after Content Risk errors)
_DESENSITIZE_MAP = {
    "网络暴力": "网络不当言论",
    "网暴": "网络不当行为",
    "人身攻击": "人身不当言论",
    "侮辱": "不当评价",
    "辱骂": "激烈批评",
    "谩骂": "激烈批评",
    "造谣": "传播不实信息",
    "诽谤": "传播不实信息",
    "霸凌": "排挤行为",
    "欺凌": "排挤行为",
    "死亡威胁": "严重威胁",
    "去死": "受到严重攻击",
    "逼死": "受到严重压力",
    "自杀": "极端行为",
}


def desensitize_text(text: str) -> str:
    """Replace high-risk keywords with softer equivalents. Only used as fallback after Content Risk errors."""
    for src, dst in _DESENSITIZE_MAP.items():
        text = text.replace(src, dst)
    return text
