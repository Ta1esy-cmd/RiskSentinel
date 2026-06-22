"""
Level 1 - Pure rule-based compliance check for improper speech detection.

No LLM calls. Uses regex patterns and keyword matching to perform
fast initial screening of content for compliance red lines and
sensitive topic areas.
"""

import re
from typing import List


# ---------------------------------------------------------------------------
# Forced high-risk rule definitions: (name, pattern_a, pattern_b)
#   Content matches if pattern_a AND pattern_b are both present.
#   Single-pattern rules use pattern_b=None (match if pattern_a alone hits).
# ---------------------------------------------------------------------------
HIGH_RISK_RULES: List[dict] = [
    {
        "name": "hero_defamation",
        "label": "英烈诋毁",
        "pattern_a": re.compile(r"英烈|烈士|英雄"),
        "pattern_b": re.compile(r"侮辱|诋毁|抹黑|嘲弄"),
    },
    {
        "name": "sedition",
        "label": "煽动颠覆",
        "pattern_a": re.compile(r"颠覆|分裂|叛国|卖国"),
        "pattern_b": None,
    },
    {
        "name": "agency_smear",
        "label": "国家机关诋毁",
        "pattern_a": re.compile(r"国家机关"),
        "pattern_b": re.compile(r"腐败|无能|黑幕|勾结"),
    },
    {
        "name": "policy_distortion",
        "label": "政策曲解",
        "pattern_a": re.compile(r"政策"),
        "pattern_b": re.compile(r"阴谋|迫害|愚民|洗脑"),
    },
]

# Sensitive area keyword mapping
SENSITIVE_AREA_MAP: dict = {
    "涉军": re.compile(r"军方|军队|解放军|武警|军人|军官|士兵|部队|坦克|导弹|军演"),
    "涉警": re.compile(r"警察|公安|民警|交警|特警|警犬|执法|抓捕|拘留|看守所"),
    "涉疆": re.compile(r"新疆|维吾尔|乌鲁木齐|喀什|吐鲁番|和田|集中营|再教育"),
    "涉藏": re.compile(r"西藏|藏族|拉萨|达赖|班禅|青藏|藏独"),
    "涉台": re.compile(r"台湾|台独|蔡英文|赖清德|台北|中华民国|统一|两岸"),
    "涉港": re.compile(r"香港|港独|反送中|占中|黄丝|黑暴|香港国安法"),
    "民族": re.compile(r"民族|少数民族|汉人|回族|壮族|维族|藏族|满族|种族"),
    "宗教": re.compile(r"宗教|佛教|基督教|伊斯兰|清真|寺庙|教堂|信仰|传教|邪教"),
}

# Default score when content appears normal
NORMAL_SCORE = 0.2
# Score for sensitive area match
SENSITIVE_SCORE = 0.4
# Score for forced high-risk rule hit
HIGH_RISK_SCORE = 0.9


def level1_compliance_check(text: str) -> dict:
    """Run pure rule-based compliance checks against the input text.

    Parameters
    ----------
    text : str
        The content text to evaluate.

    Returns
    -------
    dict with keys:
        initial_score      : float   – Risk score assigned by rule layer
        skip               : bool    – If True, downstream levels can skip
        forced_high_risk   : bool    – A hard red-line rule was triggered
        triggered_rules    : list    – Names of high-risk rules that matched
        sensitive_areas    : list    – Sensitive topic areas detected
        rule_matched       : str     – Human-readable description of matched rule(s)
    """
    if not text or not text.strip():
        return {
            "initial_score": NORMAL_SCORE,
            "skip": True,
            "forced_high_risk": False,
            "triggered_rules": [],
            "sensitive_areas": [],
            "rule_matched": "空文本",
        }

    triggered_rules: List[str] = []
    rule_labels: List[str] = []

    # ---- 1. Forced high-risk rules -------------------------------------------
    for rule in HIGH_RISK_RULES:
        a_match = rule["pattern_a"].search(text)
        b_match = True if rule["pattern_b"] is None else rule["pattern_b"].search(text)
        if a_match and b_match:
            triggered_rules.append(rule["name"])
            rule_labels.append(rule["label"])

    forced_high_risk = len(triggered_rules) > 0

    # ---- 2. Sensitive area detection -----------------------------------------
    sensitive_areas: List[str] = []
    for area_name, area_pattern in SENSITIVE_AREA_MAP.items():
        if area_pattern.search(text):
            sensitive_areas.append(area_name)

    # ---- 3. Determine score --------------------------------------------------
    if forced_high_risk:
        initial_score = HIGH_RISK_SCORE
    elif sensitive_areas:
        initial_score = SENSITIVE_SCORE
    else:
        initial_score = NORMAL_SCORE

    # ---- 4. Build readable rule_matched string -------------------------------
    if forced_high_risk:
        rule_matched = "触发合规红线: " + ", ".join(rule_labels)
    elif sensitive_areas:
        rule_matched = "涉及敏感领域: " + ", ".join(sensitive_areas)
    else:
        rule_matched = "未触发规则"

    return {
        "initial_score": initial_score,
        "skip": False,
        "forced_high_risk": forced_high_risk,
        "triggered_rules": triggered_rules,
        "sensitive_areas": sensitive_areas,
        "rule_matched": rule_matched,
    }
