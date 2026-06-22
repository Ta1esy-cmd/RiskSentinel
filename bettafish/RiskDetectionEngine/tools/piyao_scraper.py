"""中国互联网联合辟谣平台爬虫工具"""

import logging
from typing import Any

import httpx
from bs4 import BeautifulSoup
from .base import BaseTool

logger = logging.getLogger(__name__)

PIYAO_BASE_URL = "https://www.piyao.org.cn"


class PiyaoScraperTool(BaseTool):
    name = "piyao_search"
    description = "在中国互联网联合辟谣平台上搜索相关辟谣信息。该平台是官方辟谣平台，包含大量已核实的谣言信息。"
    parameters_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "要在辟谣平台搜索的关键词",
            },
        },
        "required": ["query"],
    }

    async def run(self, query: str) -> str:
        """搜索辟谣平台"""
        try:
            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
            }

            # 通过百度 site 搜索间接获取辟谣平台结果
            import urllib.parse
            site_query = f"site:piyao.org.cn {query}"
            encoded = urllib.parse.quote(site_query)
            url = f"https://www.baidu.com/s?wd={encoded}&rn=5&ie=utf-8"

            async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=True) as client:
                resp = await client.get(url)
                resp.encoding = "utf-8"

            soup = BeautifulSoup(resp.text, "lxml")
            output = ["【辟谣平台搜索结果】"]

            results = soup.select("div.result, div.c-container")
            count = 0

            for item in results:
                title_tag = item.select_one("h3 a, .t a")
                title = title_tag.get_text(strip=True) if title_tag else ""

                abstract_tag = item.select_one(".c-abstract, .c-span-last")
                abstract = abstract_tag.get_text(strip=True) if abstract_tag else ""

                href = title_tag.get("href", "") if title_tag else ""

                if title and "piyao.org.cn" in (href + title):
                    count += 1
                    output.append(
                        f"[{count}] {title}\n"
                        f"    摘要: {abstract[:200]}\n"
                        f"    链接: {href}"
                    )

            if count == 0:
                # 直接爬取首页获取最新辟谣
                async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=True) as client:
                    resp2 = await client.get(PIYAO_BASE_URL)
                    resp2.encoding = "utf-8"

                soup2 = BeautifulSoup(resp2.text, "lxml")
                output.append("【辟谣平台 - 最新辟谣信息】")

                articles = soup2.select("a[href]")[:20]
                found = []
                for a in articles:
                    href = a.get("href", "")
                    text = a.get_text(strip=True)
                    if text and len(text) > 5 and query in text:
                        found.append(f"- {text}\n  链接: {PIYAO_BASE_URL}{href}")

                if found:
                    output.extend(found)
                else:
                    output.append(f"未在辟谣平台找到与「{query}」直接相关的辟谣信息。")
                    output.append("请访问 https://www.piyao.org.cn 手动查询。")

            return "\n\n".join(output)

        except Exception as e:
            logger.error(f"辟谣平台搜索出错: {e}")
            return f"辟谣平台搜索出错: {str(e)}"
