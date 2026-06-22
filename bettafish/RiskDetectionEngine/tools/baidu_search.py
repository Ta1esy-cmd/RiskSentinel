"""百度搜索工具 - 无需 API Key"""

import logging
import re
import urllib.parse
from typing import Any

import httpx
from bs4 import BeautifulSoup
from .base import BaseTool

logger = logging.getLogger(__name__)


class BaiduSearchTool(BaseTool):
    name = "baidu_search"
    description = "使用百度搜索引擎搜索中文互联网上的相关信息。适合搜索中文新闻、百科、论坛讨论等内容，无需API Key。"
    parameters_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "搜索关键词（中文）",
            },
            "max_results": {
                "type": "integer",
                "description": "返回结果数量，默认8",
                "default": 8,
            },
        },
        "required": ["query"],
    }

    async def run(self, query: str, max_results: int = 8) -> str:
        """执行百度搜索"""
        try:
            encoded_query = urllib.parse.quote(query)
            url = f"https://www.baidu.com/s?wd={encoded_query}&rn={max_results}&ie=utf-8"

            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
            }

            async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=True) as client:
                resp = await client.get(url)
                resp.encoding = "utf-8"

            soup = BeautifulSoup(resp.text, "lxml")
            output = [f"【百度搜索 - {query}】"]

            # 解析搜索结果
            results = soup.select("div.result, div.c-container")
            count = 0

            for item in results:
                if count >= max_results:
                    break

                # 提取标题
                title_tag = item.select_one("h3 a, .t a")
                title = title_tag.get_text(strip=True) if title_tag else ""

                # 提取摘要
                abstract_tag = item.select_one(".c-abstract, .c-span-last, .content-right_8Zs40")
                abstract = ""
                if abstract_tag:
                    abstract = abstract_tag.get_text(strip=True)
                else:
                    # 备选：直接取文本
                    all_text = item.get_text(separator=" ", strip=True)
                    abstract = all_text[:200] if len(all_text) > len(title) else ""

                # 提取链接
                href = title_tag.get("href", "") if title_tag else ""

                if title:
                    count += 1
                    output.append(
                        f"[{count}] {title}\n"
                        f"    摘要: {abstract[:200]}\n"
                        f"    链接: {href}"
                    )

            if count == 0:
                output.append("百度搜索未返回结构化结果，尝试备用解析...")

                # 备用解析：直接从页面提取文本链接
                all_links = soup.select("a[href]")
                for a in all_links[:max_results]:
                    text = a.get_text(strip=True)
                    if text and len(text) > 8 and "百度" not in text and "javascript" not in a.get("href", ""):
                        count += 1
                        output.append(f"[{count}] {text}")

            if count == 0:
                output.append("未找到相关结果。")

            return "\n\n".join(output)

        except Exception as e:
            logger.error(f"百度搜索出错: {e}")
            return f"百度搜索出错: {str(e)}"
