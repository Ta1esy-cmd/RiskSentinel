"""腾讯较真查证平台工具 - 通过搜索引擎间接获取"""

import logging
import urllib.parse
from typing import Any

import httpx
from bs4 import BeautifulSoup
from .base import BaseTool

logger = logging.getLogger(__name__)


class JiaozhenScraperTool(BaseTool):
    name = "jiaozhen_search"
    description = "在腾讯较真查证平台上搜索事实核查信息。通过搜索引擎间接获取较真平台的结果，稳定可靠。"
    parameters_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "要在较真平台搜索的关键词",
            },
        },
        "required": ["query"],
    }

    async def run(self, query: str) -> str:
        """通过百度 site 搜索间接获取较真平台结果"""
        try:
            site_query = f"site:vp.fact.qq.com {query}"
            encoded = urllib.parse.quote(site_query)
            url = f"https://www.baidu.com/s?wd={encoded}&rn=5&ie=utf-8"

            headers = {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
                "Accept-Language": "zh-CN,zh;q=0.9",
            }

            async with httpx.AsyncClient(headers=headers, timeout=15, follow_redirects=True) as client:
                resp = await client.get(url)
                resp.encoding = "utf-8"

            soup = BeautifulSoup(resp.text, "lxml")
            output = ["【腾讯较真查证 - 搜索结果】"]

            results = soup.select("div.result, div.c-container")
            count = 0

            for item in results:
                title_tag = item.select_one("h3 a, .t a")
                title = title_tag.get_text(strip=True) if title_tag else ""

                abstract_tag = item.select_one(".c-abstract, .c-span-last")
                abstract = abstract_tag.get_text(strip=True) if abstract_tag else ""

                href = title_tag.get("href", "") if title_tag else ""

                if title and "fact.qq.com" in (href + title):
                    count += 1
                    output.append(
                        f"[{count}] {title}\n"
                        f"    摘要: {abstract[:200]}\n"
                        f"    链接: {href}"
                    )

            if count == 0:
                # 尝试直接访问较真首页获取最新内容
                output.append(f"未在较真平台找到与「{query}」直接相关的结果。")
                output.append("可通过 https://vp.fact.qq.com 手动查询。")

            return "\n\n".join(output)

        except Exception as e:
            logger.error(f"较真查证搜索出错: {e}")
            return f"较真查证搜索出错: {str(e)}"
