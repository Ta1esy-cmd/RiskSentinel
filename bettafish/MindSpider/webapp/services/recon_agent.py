"""Phase 1 reconnaissance agent — analyzes query, crawls sample content, and generates
refined keywords via LLM.

Flow: analyze_query → quick_sample → fetch_sampled_content → synthesize_keywords

Key design: keywords are derived from ACTUAL crawled content, not just the user's
original text. This allows discovering entities (names, places, organizations) that
weren't mentioned in the original query. For example, given "重返狼群纪录片造假质疑",
the system crawls first, then discovers entities like "李微漪" (filmmaker),
"格林" (the wolf), specific critics, etc. from the crawled posts.
"""

import json
import sys
from pathlib import Path
from urllib.parse import quote_plus

from loguru import logger
from openai import OpenAI

_PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from config import settings

# Minimal platform column mapping for querying crawled content from DB.
_PLATFORM_COLUMNS = {
    "xhs": {"table": "xhs_note", "title_col": "title", "content_col": '"desc"'},
    "dy": {"table": "douyin_aweme", "title_col": "title", "content_col": '"desc"'},
    "bili": {"table": "bilibili_video", "title_col": "title", "content_col": '"desc"'},
    "wb": {"table": "weibo_note", "title_col": "content", "content_col": "content"},
    "ks": {"table": "kuaishou_video", "title_col": "title", "content_col": '"desc"'},
    "tieba": {"table": "tieba_note", "title_col": "title", "content_col": '"desc"'},
    "zhihu": {"table": "zhihu_content", "title_col": "title", "content_col": '"desc"'},
}


class ReconAgent:
    """Uses LLM to analyze a query, sample-crawl, fetch actual content from DB,
    and generate refined keywords based on discovered entities."""

    def __init__(self, cookies_map: dict[str, str] | None = None):
        """cookies_map: {platform_short_name: cookie_string} for authenticated crawling."""
        api_key = settings.MINDSPIDER_API_KEY
        base_url = settings.MINDSPIDER_BASE_URL
        model = settings.MINDSPIDER_MODEL_NAME or "deepseek-chat"
        if not api_key:
            raise ValueError("MINDSPIDER_API_KEY not configured in config.py")
        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model
        self._db_engine = None
        self.cookies_map = cookies_map or {}

    def _get_sync_engine(self):
        """Lazy-init a synchronous SQLAlchemy engine for content queries."""
        if self._db_engine is None:
            from sqlalchemy import create_engine

            s = settings
            dialect = (s.DB_DIALECT or "mysql").lower()
            password = quote_plus(s.DB_PASSWORD or "")
            user = s.DB_USER or "root"
            host = s.DB_HOST or "localhost"
            port = s.DB_PORT or (3306 if dialect == "mysql" else 5432)
            db_name = s.DB_NAME or "mindspider"

            if dialect in ("postgresql", "postgres"):
                url = f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db_name}"
            else:
                url = f"mysql+pymysql://{user}:{password}@{host}:{port}/{db_name}"

            self._db_engine = create_engine(url, pool_pre_ping=True)
        return self._db_engine

    def _call_llm(self, system: str, user: str) -> str:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.3,
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content

    def analyze_query(self, topic: str, agent_type: str) -> dict:
        """Step 1: LLM analyzes the user's topic to generate initial understanding + seed keywords."""
        system = (
            "你是一个舆情分析专家。分析用户给出的查询主题，输出结构化JSON。"
            "根据agent_type调整分析侧重点：\n"
            "- public_opinion: 关注公众舆论热点、不同立场\n"
            "- rumor: 关注可疑信息来源、辟谣情况、事实核查\n"
            "- cyberbullying: 关注网络暴力行为、攻击性言论、受害者信息"
        )
        user = (
            f"主题: {topic}\n分析类型: {agent_type}\n\n"
            "请输出JSON: {\"event_summary\": \"事件概述\", "
            "\"key_entities\": [\"实体1\", \"实体2\"], "
            "\"key_topics\": [\"议题1\", \"议题2\"], "
            "\"intent\": \"查询意图描述\", "
            "\"initial_keywords\": [\"搜索词1\", \"搜索词2\", \"搜索词3\"]}"
        )
        raw = self._call_llm(system, user)
        return json.loads(raw)

    def quick_sample(self, platforms: list[str], initial_keywords: list[str], max_per_platform: int = 5) -> list[dict]:
        """Step 2: Quick crawl 1-2 platforms with seed keywords to populate DB with initial content."""
        from .crawl_engine import CrawlEngine, PLATFORM_NAME_MAP

        engine = CrawlEngine()
        samples = []
        for platform in platforms[:2]:
            try:
                short = PLATFORM_NAME_MAP.get(platform, platform)
                cookie = self.cookies_map.get(short, "")
                logger.info(f"ReconAgent quick_sample: {platform} (short={short}), cookie={'yes' if cookie else 'no'}")
                result = engine.crawl_platform(
                    platform=platform,
                    keywords=initial_keywords[:3],
                    login_type="cookie",
                    max_notes=max_per_platform,
                    cookie_string=cookie,
                )
                if result.get("success"):
                    samples.append({
                        "platform": platform,
                        "notes_count": result.get("notes_count", 0),
                        "comments_count": result.get("comments_count", 0),
                    })
                else:
                    logger.warning(f"ReconAgent quick_sample: {platform} crawl failed: {result.get('error', 'unknown')}")
            except Exception as e:
                logger.warning(f"ReconAgent quick_sample failed for {platform}: {e}")
        return samples

    def fetch_sampled_content(self, initial_keywords: list[str], max_per_platform: int = 30) -> list[dict]:
        """Step 3: Query DB for content matching the initial keywords used in quick_sample.

        Returns actual titles and descriptions so the LLM can discover entities
        that weren't in the user's original prompt (person names, place names, etc.).
        """
        engine = self._get_sync_engine()
        from sqlalchemy import text

        results = []

        for plat_short, cols in _PLATFORM_COLUMNS.items():
            table = cols["table"]
            title_col = cols["title_col"]
            content_col = cols["content_col"]

            placeholders = ", ".join(f":kw{i}" for i in range(len(initial_keywords)))
            params = {f"kw{i}": kw for i, kw in enumerate(initial_keywords)}

            sql = text(
                f"SELECT {title_col} AS title, {content_col} AS content, source_keyword "
                f"FROM {table} "
                f"WHERE source_keyword IN ({placeholders}) "
                f"ORDER BY add_ts DESC LIMIT {max_per_platform}"
            )

            try:
                with engine.connect() as conn:
                    rows = conn.execute(sql, params).fetchall()
                for r in rows:
                    title = str(r[0] or "").strip()
                    content = str(r[1] or "").strip()
                    if title or content:
                        results.append({
                            "platform": plat_short,
                            "title": title,
                            "content": content[:300],
                            "keyword": str(r[2] or ""),
                        })
            except Exception as e:
                logger.warning(f"fetch_sampled_content: query failed for {plat_short}/{table}: {e}")

        logger.info(f"fetch_sampled_content: found {len(results)} items across platforms")
        return results

    def synthesize_keywords(self, topic: str, agent_type: str, samples: list[dict], sampled_content: list[dict]) -> dict:
        """Step 4: LLM generates refined keywords based on actual crawled content.

        The LLM sees actual post titles/descriptions and can discover entities
        (person names, animal names, organizations, etc.) that weren't in the
        original user prompt, then generates keywords that include those entities.
        """
        # Build content summary for the LLM
        content_text = ""
        for item in sampled_content[:40]:
            title = item.get("title", "")
            content = item.get("content", "")
            platform = item.get("platform", "")
            if title:
                content_text += f"[{platform}] {title}"
                if content:
                    content_text += f" | {content[:150]}"
                content_text += "\n"

        has_content = bool(content_text.strip())

        system = (
            "你是一个舆情搜索关键词专家。你的任务是基于用户主题和已爬取的实际社交媒体内容，"
            "生成精准的搜索关键词集。\n\n"
            "核心要求：\n"
            "1. 【最重要】从已爬取内容中提取关键实体：人名、机构名、地名、动物名、事件专有名词、网络ID等\n"
            "   这些实体可能完全不在用户的原始描述中，但对搜索至关重要\n"
            "2. 基于发现的实体生成组合关键词，如「实体名+事件」「实体名+争议」等\n"
            "3. 覆盖不同搜索角度：核心人物、争议焦点、平台话题标签、衍生事件\n"
            "4. 每个关键词应该是2-6个词的自然语言短语，适合在社交媒体平台搜索\n"
            "5. 关键词数量控制在10-20个\n"
            "6. 不要简单复述用户原始描述中的词汇，要深入挖掘爬取内容中的信息"
        )

        if has_content:
            user = (
                f"用户主题: {topic}\n"
                f"分析类型: {agent_type}\n"
                f"初步搜索样本统计: {json.dumps(samples, ensure_ascii=False)}\n\n"
                f"===== 已爬取的实际社交媒体内容（标题和摘要）=====\n"
                f"{content_text}\n"
                f"===== 内容结束 =====\n\n"
                "请仔细分析上述内容，提取出用户原始描述中未提及的关键实体（人名、地名、机构名等），"
                "并基于这些实体和事件的核心要素生成搜索关键词。\n\n"
                '请输出JSON: {"discovered_entities": [{"name": "实体名", "type": "人名/地名/机构名等", '
                '"context": "在哪个帖子里发现的"}], '
                '"angles": ["搜索角度1", "搜索角度2"], '
                '"keywords": ["关键词1", "关键词2", ...], '
                '"reasoning": "关键词生成理由，特别是从内容中发现了哪些新实体"}'
            )
        else:
            user = (
                f"主题: {topic}\n分析类型: {agent_type}\n"
                f"初步搜索样本统计: {json.dumps(samples, ensure_ascii=False)}\n"
                "（未能获取到实际爬取内容，仅基于用户主题生成关键词）\n\n"
                '请输出JSON: {"discovered_entities": [], '
                '"angles": ["角度1", "角度2"], '
                '"keywords": ["关键词1", "关键词2", ...], '
                '"reasoning": "关键词生成理由"}'
            )

        raw = self._call_llm(system, user)
        return json.loads(raw)

    def run(self, topic: str, agent_type: str, platforms: list[str]) -> dict:
        """Full Phase 1 pipeline: analyze → quick crawl → fetch content → synthesize keywords."""
        logger.info(f"ReconAgent: starting Phase 1 for '{topic}' (type={agent_type})")

        # Step 1: Analyze user topic, generate seed keywords
        analysis = self.analyze_query(topic, agent_type)
        initial_keywords = analysis.get("initial_keywords", [topic])
        logger.info(f"ReconAgent: seed keywords from analysis: {initial_keywords}")

        # Step 2: Quick crawl 1-2 platforms to populate DB with content
        samples = self.quick_sample(platforms, initial_keywords)
        logger.info(f"ReconAgent: quick_sample results: {samples}")

        # Step 3: Fetch actual crawled content from DB (titles + descriptions)
        sampled_content = self.fetch_sampled_content(initial_keywords)
        logger.info(f"ReconAgent: fetched {len(sampled_content)} content items from DB")

        # Step 4: LLM synthesizes refined keywords based on actual content
        synthesis = self.synthesize_keywords(topic, agent_type, samples, sampled_content)

        result = {
            "analysis": analysis,
            "samples": samples,
            "sampled_content_count": len(sampled_content),
            "synthesis": synthesis,
            "keywords": synthesis.get("keywords", [topic]),
        }
        logger.info(f"ReconAgent: Phase 1 complete, generated {len(result['keywords'])} keywords")
        return result
