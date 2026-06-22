"""必应搜索工具 - 无需 API Key"""

import logging
import urllib.parse
from typing import Any

import httpx
from bs4 import BeautifulSoup
from .base import BaseTool

logger = logging.getLogger(__name__)


class BingSearchTool(BaseTool):
    name = "bing_search"
    description = "使用必应(Bing)搜索引擎搜索信息。适合搜索中英文混合内容、国际新闻等，无需API Key。"
    parameters_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "搜索关键词",
            },
            "max_results": {
                "type": "integer",
                "description": "返回结果数量，默认5",
                "default": 5,
            },
        },
        "required": ["query"],
    }

    async def run(self, query: str, max_results: int = 5) -> str:
        """执行必应搜索"""
        try:
            encoded_query = urllib.parse.quote(query)
            url = f"https://www.bing.com/search?q={encoded_query}&count={max_results}&setlang=zh-CN"

            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            }

            async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=True) as client:
                resp = await client.get(url)

            soup = BeautifulSoup(resp.text, "lxml")
            output = [f"【必应搜索 - {query}】"]

            results = soup.select("li.b_algo")
            count = 0

            for item in results:
                if count >= max_results:
                    break

                title_tag = item.select_one("h2 a")
                title = title_tag.get_text(strip=True) if title_tag else ""

                href = title_tag.get("href", "") if title_tag else ""

                abstract_tag = item.select_one(".b_caption p, p")
                abstract = abstract_tag.get_text(strip=True) if abstract_tag else ""

                if title:
                    count += 1
                    output.append(
                        f"[{count}] {title}\n"
                        f"    摘要: {abstract[:200]}\n"
                        f"    链接: {href}"
                    )

            if count == 0:
                output.append("未找到相关结果。")

            return "\n\n".join(output)

        except Exception as e:
            logger.error(f"必应搜索出错: {e}")
            return f"必应搜索出错: {str(e)}"
