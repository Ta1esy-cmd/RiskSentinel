"""知识图谱事实核查工具 — 多源知识验证"""

import asyncio
import logging
import re
import urllib.parse
from typing import Any

import httpx
from bs4 import BeautifulSoup

from .base import BaseTool

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


class KnowledgeGraphTool(BaseTool):
    name = "knowledge_graph"
    description = (
        "通过多个知识库（百度百科、百度知道、维基百科中文、中国政府网）"
        "进行结构化事实核查。提取实体并交叉验证事实声明的准确性。"
    )
    parameters_schema: dict[str, Any] = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "要验证的事实声明或关键词",
            },
        },
        "required": ["query"],
    }

    async def run(self, query: str) -> str:
        try:
            entities = _extract_entities(query)

            tasks = []
            for entity in entities[:3]:
                tasks.append(_search_baike(entity))
                tasks.append(_search_zhidao(entity))
                tasks.append(_search_wiki(entity))
                tasks.append(_search_govcn(entity))

            results = await asyncio.gather(*tasks, return_exceptions=True)

            output = [f"【知识图谱核查 - {query}】"]
            for r in results:
                if isinstance(r, Exception):
                    continue
                if isinstance(r, dict) and r.get("content"):
                    source = r.get("source", "未知来源")
                    url = r.get("url", "")
                    content = r.get("content", "")
                    output.append(
                        f"[{source}]\n"
                        f"    链接: {url}\n"
                        f"    内容: {content[:300]}"
                    )

            if len(output) <= 1:
                return "未找到相关知识图谱数据"

            return "\n\n".join(output)

        except Exception as e:
            logger.error(f"知识图谱核查出错: {e}")
            return f"知识图谱核查出错: {e}"


# -- 实体提取（启发式，避免递归 LLM 调用） --

def _extract_entities(text: str) -> list[dict]:
    entities = [{"entity": text.strip(), "relation": "查询", "value": ""}]
    cn_words = re.findall(r"[一-鿿]{2,10}", text)
    for w in cn_words[:3]:
        if w not in [e["entity"] for e in entities]:
            entities.append({"entity": w, "relation": "相关", "value": ""})
    return entities


# -- 知识库搜索 --

async def _search_baike(entity: str) -> dict:
    try:
        encoded = urllib.parse.quote(entity)
        url = f"https://baike.baidu.com/item/{encoded}"

        async with httpx.AsyncClient(
            headers=_HEADERS, timeout=12, follow_redirects=True
        ) as client:
            resp = await client.get(url)
            resp.encoding = "utf-8"

        soup = BeautifulSoup(resp.text, "lxml")

        summary_tag = soup.select_one(
            "div.lemma-summary, div.main-content, div.J-lemma-content"
        )
        summary = summary_tag.get_text(strip=True) if summary_tag else ""

        if not summary:
            meta = soup.select_one('meta[name="description"]')
            summary = meta.get("content", "") if meta else ""

        return {
            "source": "百度百科",
            "url": url,
            "content": summary[:500] if summary else "未找到相关词条",
        }
    except Exception as e:
        logger.debug(f"百度百科搜索失败: {e}")
        return {"source": "百度百科", "url": "", "content": ""}


async def _search_zhidao(query: str) -> dict:
    try:
        encoded = urllib.parse.quote(query)
        url = f"https://zhidao.baidu.com/search?word={encoded}"

        async with httpx.AsyncClient(
            headers=_HEADERS, timeout=12, follow_redirects=True
        ) as client:
            resp = await client.get(url)
            resp.encoding = "utf-8"

        soup = BeautifulSoup(resp.text, "lxml")

        results = soup.select("div.list-inner, div.question-title a")
        items = []
        for r in results[:3]:
            text = r.get_text(strip=True)
            if text and len(text) > 5:
                items.append(text)

        return {
            "source": "百度知道",
            "url": url,
            "content": " | ".join(items) if items else "未找到相关问答",
        }
    except Exception as e:
        logger.debug(f"百度知道搜索失败: {e}")
        return {"source": "百度知道", "url": "", "content": ""}


async def _search_wiki(entity: str) -> dict:
    try:
        encoded = urllib.parse.quote(entity)
        api_url = (
            f"https://zh.wikipedia.org/w/api.php?"
            f"action=query&list=search&srsearch={encoded}&"
            f"format=json&srlimit=3&utf8=1"
        )

        async with httpx.AsyncClient(
            headers=_HEADERS, timeout=12, follow_redirects=True
        ) as client:
            resp = await client.get(api_url)
            data = resp.json()

        items = []
        search_results = data.get("query", {}).get("search", [])
        for sr in search_results[:3]:
            snippet = sr.get("snippet", "")
            clean = re.sub(r"<[^>]+>", "", snippet)
            if clean:
                items.append(clean)

        page_url = f"https://zh.wikipedia.org/wiki/{encoded}" if items else ""

        return {
            "source": "维基百科(中文)",
            "url": page_url,
            "content": " | ".join(items) if items else "未找到相关条目",
        }
    except Exception as e:
        logger.debug(f"维基百科搜索失败: {e}")
        return {"source": "维基百科(中文)", "url": "", "content": ""}


async def _search_govcn(query: str) -> dict:
    try:
        encoded = urllib.parse.quote(query)
        url = f"https://sousuo.gov.cn/sousuo/search.shtml?code=&searchWord={encoded}"

        async with httpx.AsyncClient(
            headers=_HEADERS, timeout=12, follow_redirects=True
        ) as client:
            resp = await client.get(url)
            resp.encoding = "utf-8"

        soup = BeautifulSoup(resp.text, "lxml")

        items = []
        for a in soup.select("h3 a, div.list-item a")[:3]:
            text = a.get_text(strip=True)
            if text and len(text) > 5:
                items.append(text)

        return {
            "source": "中国政府网",
            "url": url,
            "content": " | ".join(items) if items else "未找到相关政府信息",
        }
    except Exception as e:
        logger.debug(f"中国政府网搜索失败: {e}")
        return {"source": "中国政府网", "url": "", "content": ""}
