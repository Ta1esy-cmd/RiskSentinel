"""Constructs keywords based on agent_type for crawl tasks."""

RUMOR_DERIVATIVE_WORDS = ["辟谣", "假的", "谣言", "真相", "不实", "传闻"]
CYBERBULLYING_DERIVATIVE_WORDS = ["攻击", "辱骂", "网暴", "人肉", "恶意", "诽谤"]


def build_keywords(topic: str, agent_type: str, extra: dict | None = None) -> list[str]:
    """Build search keywords based on agent type.

    Args:
        topic: The main topic/query text
        agent_type: One of 'public_opinion', 'rumor', 'cyberbullying'
        extra: Additional context (e.g., {'target_name': '...'} for cyberbullying)

    Returns:
        List of search keyword strings
    """
    if agent_type == "public_opinion":
        return _build_public_opinion_keywords(topic)
    elif agent_type == "rumor":
        return _build_rumor_keywords(topic)
    elif agent_type == "cyberbullying":
        return _build_cyberbullying_keywords(topic, extra or {})
    else:
        return [topic]


def _build_public_opinion_keywords(topic: str) -> list[str]:
    """Expand topic into multiple search keywords.

    For Phase 0, use simple expansion: topic + related combinations.
    Phase 2 will integrate LLM for intelligent expansion.
    """
    keywords = [topic]
    # Add topic + common suffixes
    suffixes = ["评价", "讨论", "看法", "观点", "分析"]
    for suffix in suffixes:
        keywords.append(f"{topic}{suffix}")
    return keywords


def _build_rumor_keywords(topic: str) -> list[str]:
    """Append rumor-derivative words to topic."""
    keywords = [topic]
    for word in RUMOR_DERIVATIVE_WORDS:
        keywords.append(f"{topic} {word}")
    return keywords


def _build_cyberbullying_keywords(topic: str, extra: dict) -> list[str]:
    """Build keywords for cyberbullying detection.

    extra should contain 'target_name' for the bullying target.
    """
    keywords = [topic]
    target = extra.get("target_name", "")
    if target:
        keywords.append(target)
        for word in CYBERBULLYING_DERIVATIVE_WORDS:
            keywords.append(f"{target} {word}")
    return keywords
