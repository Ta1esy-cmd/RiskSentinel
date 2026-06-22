"""信息源可信度评分配置"""

# 来源类型 -> 基础可信度分数
SOURCE_CREDIBILITY = {
    # 官方辟谣平台
    "piyao.org.cn": 0.95,
    "中国互联网联合辟谣平台": 0.95,
    # 主流事实核查
    "vp.fact.qq.com": 0.90,
    "腾讯较真": 0.90,
    "腾讯较真查证": 0.90,
    # 国家新闻机构
    "新华社": 0.85,
    "人民日报": 0.85,
    "央视新闻": 0.85,
    "光明日报": 0.85,
    # 主流媒体
    "新浪": 0.75,
    "搜狐": 0.75,
    "网易": 0.75,
    "腾讯新闻": 0.75,
    "澎湃新闻": 0.80,
    "界面新闻": 0.78,
    # 社交媒体 - 已认证
    "weibo_verified": 0.60,
    # 社交媒体 - 普通
    "weibo_general": 0.40,
    # 社交问答
    "知乎": 0.50,
    "zhihu": 0.50,
    # 知识图谱来源
    "baike.baidu.com": 0.85,
    "百度百科": 0.85,
    "zhidao.baidu.com": 0.70,
    "百度知道": 0.70,
    "zh.wikipedia.org": 0.90,
    "维基百科": 0.90,
    "维基百科(中文)": 0.90,
    "gov.cn": 0.95,
    "中国政府网": 0.95,
    "知识图谱": 0.90,
    # 通用网页
    "web_general": 0.45,
}

# 来源类型关键词匹配规则
SOURCE_TYPE_RULES = {
    "official_rumor_platform": {
        "keywords": ["辟谣", "piyao"],
        "base_score": 0.95,
    },
    "fact_check": {
        "keywords": ["较真", "fact.qq", "事实核查"],
        "base_score": 0.90,
    },
    "state_media": {
        "keywords": ["新华社", "人民日报", "央视", "光明日报", "中国日报"],
        "base_score": 0.85,
    },
    "mainstream_media": {
        "keywords": ["新浪", "搜狐", "网易", "腾讯", "澎湃", "界面", "第一财经"],
        "base_score": 0.75,
    },
    "social_verified": {
        "keywords": ["蓝V", "黄V", "官方微博", "认证"],
        "base_score": 0.60,
    },
    "social_general": {
        "keywords": ["微博", "weibo"],
        "base_score": 0.40,
    },
    "qa_platform": {
        "keywords": ["知乎", "zhihu"],
        "base_score": 0.50,
    },
    "knowledge_graph_baike": {
        "keywords": ["百度百科", "baike.baidu"],
        "base_score": 0.85,
    },
    "knowledge_graph_zhidao": {
        "keywords": ["百度知道", "zhidao.baidu"],
        "base_score": 0.70,
    },
    "knowledge_graph_wiki": {
        "keywords": ["维基百科", "wikipedia"],
        "base_score": 0.90,
    },
    "knowledge_graph_gov": {
        "keywords": ["gov.cn", "中国政府网"],
        "base_score": 0.95,
    },
    "knowledge_graph_general": {
        "keywords": ["知识图谱"],
        "base_score": 0.90,
    },
}


def get_credibility_score(source_name: str, url: str = "") -> float:
    """根据来源名称和 URL 计算可信度分数"""
    text = f"{source_name} {url}".lower()

    for rule_type, rule in SOURCE_TYPE_RULES.items():
        for keyword in rule["keywords"]:
            if keyword.lower() in text:
                return rule["base_score"]

    return SOURCE_CREDIBILITY.get("web_general", 0.45)
