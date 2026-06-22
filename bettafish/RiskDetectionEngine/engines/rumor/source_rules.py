"""谣言引擎 — 第一级: 信息源规则初筛

基于来源域名白名单、作者风险信号和可信度评分, 快速判断信息源可信程度,
为后续 LLM 语义检测提供基线分数和是否跳过的决策依据。
"""

import logging
from typing import Dict, Optional

from RiskDetectionEngine.credibility import get_credibility_score

logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# 白名单域名 — 权威信息源, 可直接放行
# ----------------------------------------------------------------------
WHITELIST_DOMAINS: tuple = (
    "gov.cn",
    "xinhuanet.com",
    "people.com.cn",
    "cctv.com",
    "cctv.cn",
    "news.cn",
    "china.com.cn",
    "gmw.cn",
    "chinadaily.com.cn",
    "cri.cn",
    "cntv.cn",
    "xinhua.org",
    "piyao.org.cn",
    "vp.fact.qq.com",
)

# ----------------------------------------------------------------------
# 作者信息风险关键词 — 出现在未认证作者描述中时提高风险
# 已剔除"自媒体/爆料/听说/据说"等行业通用或日常口语词（大量正规账号 bio
# 含这些词，单命中即判 risky_author 误报率高）；保留具谣言指向性的强信号。
# ----------------------------------------------------------------------
RISK_AUTHOR_KEYWORDS: tuple = (
    "营销号",
    "内幕消息",
    "独家揭秘",
    "据内部人士",
    "小道消息",
    "不转不是中国人",
)


def level1_source_check(
    source_name: str,
    url: str,
    author_info: Optional[Dict] = None,
) -> dict:
    """对信息源进行规则初筛。

    Parameters
    ----------
    source_name : str
        信息来源名称 (如 "微博", "微信公众号" 等)。
    url : str
        信息来源 URL。
    author_info : dict, optional
        作者信息字典, 可包含 ``verified`` (bool), ``name``, ``bio`` 等字段。

    Returns
    -------
    dict
        包含 ``initial_score``, ``skip``, ``source_type``, ``rule_matched``,
        ``credibility``, ``risk_signals`` 等字段的结果字典。
    """
    author_info = author_info or {}
    result: dict = {
        "initial_score": 0.3,
        "skip": False,
        "source_type": "normal",
        "rule_matched": "",
        "credibility": 0.5,
        "risk_signals": [],
    }

    url_lower = (url or "").lower()
    source_lower = (source_name or "").lower()
    combined = f"{source_lower} {url_lower}"

    # ------------------------------------------------------------------
    # 1. 白名单域名匹配 → 高可信, 跳过后续检测
    # ------------------------------------------------------------------
    for domain in WHITELIST_DOMAINS:
        if domain in combined:
            result.update(
                {
                    "initial_score": 0.1,
                    "skip": True,
                    "source_type": "whitelist",
                    "rule_matched": f"白名单域名匹配: {domain}",
                    "credibility": 0.95,
                }
            )
            logger.debug("来源命中白名单域名 %s, 跳过检测", domain)
            return result

    # ------------------------------------------------------------------
    # 2. 作者风险信号检测 — 未认证 + 风险关键词
    # ------------------------------------------------------------------
    is_verified = author_info.get("verified", False)
    author_bio = author_info.get("bio", "") or ""
    author_name = author_info.get("name", "") or ""
    author_text = f"{author_name} {author_bio}".lower()

    matched_risk_keywords = [
        kw for kw in RISK_AUTHOR_KEYWORDS if kw in author_text
    ]

    if matched_risk_keywords and not is_verified:
        # 命中数加权：单关键词给 0.4（弱信号），≥2 个给 0.6（强信号）。
        # 旧实现单关键词即给 0.6，正规账号 bio 含一个风险词就被判高风险来源。
        kw_score = 0.6 if len(matched_risk_keywords) >= 2 else 0.4
        result.update(
            {
                "initial_score": kw_score,
                "source_type": "risky_author",
                "rule_matched": f"未认证作者含风险关键词({len(matched_risk_keywords)}个): {', '.join(matched_risk_keywords)}",
                "risk_signals": matched_risk_keywords,
            }
        )
        logger.debug(
            "来源命中风险作者信号: %s", ", ".join(matched_risk_keywords)
        )
        return result

    # ------------------------------------------------------------------
    # 3. 使用 credibility 模块计算可信度
    # ------------------------------------------------------------------
    credibility = get_credibility_score(source_name, url)
    result["credibility"] = credibility

    # 可信度极高 → 降低初始分数, 可考虑跳过
    if credibility >= 0.85:
        result.update(
            {
                "initial_score": 0.15,
                "skip": True,
                "source_type": "high_credibility",
                "rule_matched": f"高可信来源: {source_name}",
            }
        )
        return result

    # 可信度较高 → 低基线分, 不跳过
    if credibility >= 0.70:
        result.update(
            {
                "initial_score": 0.2,
                "source_type": "credible",
            }
        )
        return result

    # 可信度较低 → 提高基线分
    if credibility <= 0.40:
        result.update(
            {
                "initial_score": 0.45,
                "source_type": "low_credibility",
                "rule_matched": f"低可信来源 (credibility={credibility:.2f})",
            }
        )
        return result

    # ------------------------------------------------------------------
    # 4. 普通来源 — 默认基线
    # ------------------------------------------------------------------
    return result
