"""Wraps PlatformCrawler for use in Celery tasks."""

import sys
from pathlib import Path
from typing import Optional

from loguru import logger

# Platform name mapping: long name (DB/frontend) -> short name used by MediaCrawler
PLATFORM_NAME_MAP = {
    "bilibili": "bili",
    "douyin": "dy",
    "kuaishou": "ks",
    "xiaohongshu": "xhs",
    "weibo": "wb",
    "tieba": "tieba",
    "zhihu": "zhihu",
}


class CrawlEngine:
    """Wraps MindSpider's PlatformCrawler for Celery task use."""

    def __init__(self):
        # Lazy import to avoid circular deps and heavy init
        self._crawler = None

    @property
    def crawler(self):
        if self._crawler is None:
            # Add MindSpider root to path if not already there
            mindspider_root = str(Path(__file__).resolve().parents[2])
            if mindspider_root not in sys.path:
                sys.path.insert(0, mindspider_root)
            from DeepSentimentCrawling.platform_crawler import PlatformCrawler
            self._crawler = PlatformCrawler()
        return self._crawler

    def crawl_platform(
        self,
        platform: str,
        keywords: list[str],
        login_type: str = "cookie",
        max_notes: int = 50,
        cookie_string: str | None = None,
    ) -> dict:
        """Execute crawl for a single platform.

        Args:
            platform: Long platform name (e.g., 'bilibili', 'douyin')
            keywords: List of search keywords
            login_type: 'qrcode', 'cookie', or 'phone'
            max_notes: Maximum number of items to crawl
            cookie_string: Cookie string from DB for authenticated crawling

        Returns:
            Dict with crawl results from PlatformCrawler
        """
        short_name = PLATFORM_NAME_MAP.get(platform, platform)
        logger.info(f"CrawlEngine: starting crawl for {platform} ({short_name}) with {len(keywords)} keywords, cookies={'yes' if cookie_string else 'no'}")

        result = self.crawler.run_crawler(
            platform=short_name,
            keywords=keywords,
            login_type=login_type,
            max_notes=max_notes,
            cookie_string=cookie_string,
        )

        logger.info(f"CrawlEngine: completed crawl for {platform}, success={result.get('success', False)}")
        return result

    def crawl_multi_platform(
        self,
        platforms: list[str],
        keywords: list[str],
        login_type: str = "cookie",
        max_notes: int = 50,
    ) -> dict[str, dict]:
        """Execute crawl across multiple platforms sequentially.

        Args:
            platforms: List of long platform names
            keywords: List of search keywords
            login_type: Login method
            max_notes: Max items per platform

        Returns:
            Dict mapping platform name -> crawl result dict
        """
        results = {}
        for platform in platforms:
            try:
                results[platform] = self.crawl_platform(
                    platform=platform,
                    keywords=keywords,
                    login_type=login_type,
                    max_notes=max_notes,
                )
            except Exception as e:
                logger.error(f"CrawlEngine: failed for {platform}: {e}")
                results[platform] = {"success": False, "error": str(e), "platform": platform}
        return results
