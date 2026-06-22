"""谣言引擎 — 第三级: 事实核查与证据比对

利用多源搜索工具 (辟谣平台、较真查证、知识图谱、百度搜索) 收集相关证据,
然后让 LLM 比对原文与证据之间的冲突, 判定是否存在事实矛盾。
"""

import asyncio
import logging
from typing import Dict, List, Optional

from RiskDetectionEngine.tools.registry import ToolRegistry

logger = logging.getLogger(__name__)

# ----------------------------------------------------------------------
# 用于事实核查的工具名称列表 (按优先级排序)
# ----------------------------------------------------------------------
FACT_CHECK_TOOLS: List[str] = [
    "piyao_search",       # 中国互联网联合辟谣平台
    "jiaozhen_search",    # 腾讯较真查证
    "knowledge_graph",    # 知识图谱 (百度百科/维基/中国政府网)
    "baidu_search",       # 百度通用搜索
]

# ----------------------------------------------------------------------
# LLM 提示词
# ----------------------------------------------------------------------
FACT_VERIFY_SYSTEM_PROMPT = (
    "你是一个专业的事实核查分析师。你的任务是比对原始文本与搜索到的证据资料,"
    "判断原始文本中是否存在事实性错误或矛盾。\n\n"
    "你需要:\n"
    "1. 仔细阅读原始文本和所有证据资料\n"
    "2. 找出原始文本中与证据矛盾的具体片段\n"
    "3. 给出事实冲突判定和调整分数\n\n"
    "你必须严格以如下 JSON 格式返回结果 (不要输出任何其他内容):\n"
    "```json\n"
    "{\n"
    '  "fact_conflict": true或false,\n'
    '  "conflict_segments": ["冲突片段1", "冲突片段2"],\n'
    '  "adjustment": -0.3到+0.3之间的浮点数,\n'
    '  "evidence_summary": "证据摘要 (不超过 300 字)"\n'
    "}\n"
    "```\n\n"
    "adjustment 说明:\n"
    "- 正值: 证据支持原文存在事实冲突, 增加谣言可能性 (最大 +0.3)\n"
    "- 负值: 证据支持原文内容属实, 降低谣言可能性 (最小 -0.3)\n"
    "- 零值: 证据不足以判断"
)


async def level3_fact_verify(
    llm_client,
    text: str,
    lv1: dict,
    lv2: dict,
    tools_registry: ToolRegistry,
) -> dict:
    """利用搜索工具收集证据并让 LLM 进行事实比对。

    Parameters
    ----------
    llm_client : LLMClient
        LLM 客户端实例。
    text : str
        原始待检测文本。
    lv1 : dict
        第一级规则初筛结果。
    lv2 : dict
        第二级语义检测结果。
    tools_registry : ToolRegistry
        工具注册表, 用于获取搜索工具实例。

    Returns
    -------
    dict
        包含 ``fact_conflict``, ``conflict_segments``, ``adjustment``,
        ``evidence_summary`` 等字段。
    """
    # 默认结果 (工具/LLM 均失败时使用)
    default_result: dict = {
        "fact_conflict": False,
        "conflict_segments": [],
        "adjustment": 0.0,
        "evidence_summary": "事实核查未能获取有效证据",
    }

    # ------------------------------------------------------------------
    # 1. 从 lv2 结果中提取关键查询词
    # ------------------------------------------------------------------
    suspicious_segments = lv2.get("suspicious_segments", []) if isinstance(lv2, dict) else []
    query_keywords = _extract_queries(text, suspicious_segments)

    # ------------------------------------------------------------------
    # 2. 并行调用搜索工具收集证据
    # ------------------------------------------------------------------
    evidence_blocks: List[str] = []

    try:
        evidence_blocks = await _gather_evidence(query_keywords, tools_registry)
    except Exception as e:
        logger.error("证据收集阶段异常: %s", e, exc_info=True)

    if not evidence_blocks:
        logger.info("事实核查未收集到任何证据, 跳过比对")
        return default_result

    # ------------------------------------------------------------------
    # 3. 让 LLM 比对原文与证据
    # ------------------------------------------------------------------
    evidence_text = "\n\n---\n\n".join(evidence_blocks)

    # 限制证据长度, 防止超出上下文窗口
    if len(evidence_text) > 6000:
        evidence_text = evidence_text[:6000] + "\n\n...(证据已截断)"

    user_prompt = (
        f"请比对以下原始文本与搜索到的证据资料。\n\n"
        f"## 原始文本\n{text}\n\n"
        f"## 第二级检测结果摘要\n"
        f"- 谣言可能性: {lv2.get('is_rumor_likelihood', 0.0) if isinstance(lv2, dict) else 0.0}\n"
        f"- 可疑片段: {suspicious_segments}\n\n"
        f"## 搜索到的证据资料\n{evidence_text}\n\n"
        f"请严格按照系统提示中要求的 JSON 格式返回比对结果。"
    )

    try:
        raw_text = await llm_client.ainvoke(
            FACT_VERIFY_SYSTEM_PROMPT, user_prompt
        )
        if not raw_text:
            logger.warning("事实核查 LLM 返回空响应")
            return default_result

        parsed = llm_client.parse_json_response(raw_text)
        if not parsed or not isinstance(parsed, dict):
            logger.warning("事实核查结果 JSON 解析失败")
            return default_result

        result = {
            "fact_conflict": bool(parsed.get("fact_conflict", False)),
            "conflict_segments": parsed.get("conflict_segments", []),
            "adjustment": _clamp_float(
                parsed.get("adjustment", 0.0), -0.3, 0.3
            ),
            "evidence_summary": parsed.get("evidence_summary", ""),
        }

        return result

    except Exception as e:
        logger.error("事实核查 LLM 比对异常: %s", e, exc_info=True)
        return default_result


# ----------------------------------------------------------------------
# 辅助函数
# ------------------------------------------------------------------

def _extract_queries(text: str, suspicious_segments: list) -> List[str]:
    """从原文和可疑片段中提取查询关键词。

    Returns
    -------
    list[str]
        去重后的查询词列表 (最多 5 条)。
    """
    queries: List[str] = []

    # 从可疑片段中提取前 3 条作为查询
    for seg in suspicious_segments[:3]:
        seg_text = str(seg).strip()
        if seg_text and len(seg_text) >= 4:
            queries.append(seg_text)

    # 如果从可疑片段提取不足, 用原文补充
    if len(queries) < 2 and text:
        # 截取原文关键部分
        core = text.strip()[:100]
        if core:
            queries.append(core)

    # 去重并限制数量
    seen = set()
    unique = []
    for q in queries:
        if q not in seen:
            seen.add(q)
            unique.append(q)

    return unique[:5]


async def _gather_evidence(
    queries: List[str],
    tools_registry: ToolRegistry,
) -> List[str]:
    """并行调用所有搜索工具收集证据。

    Parameters
    ----------
    queries : list[str]
        查询关键词列表。
    tools_registry : ToolRegistry
        工具注册表。

    Returns
    -------
    list[str]
        各工具返回的证据文本列表。
    """
    tasks = []

    for tool_name in FACT_CHECK_TOOLS:
        tool = tools_registry.get(tool_name)
        if tool is None:
            logger.debug("工具 %s 未注册, 跳过", tool_name)
            continue

        # 对每个查询调用该工具
        for query in queries[:2]:  # 每个工具最多 2 个查询, 控制总量
            tasks.append(_safe_run_tool(tool, query))

    if not tasks:
        return []

    results = await asyncio.gather(*tasks, return_exceptions=True)

    evidence: List[str] = []
    for r in results:
        if isinstance(r, Exception):
            logger.debug("工具调用异常: %s", r)
            continue
        if isinstance(r, str) and r.strip():
            evidence.append(r.strip())

    return evidence


async def _safe_run_tool(tool, query: str) -> str:
    """安全执行单个工具调用, 异常不会中断整体流程。"""
    try:
        return await tool.run(query=query)
    except Exception as e:
        logger.warning("工具 %s 执行失败 (query=%s): %s", tool.name, query[:50], e)
        raise


def _clamp_float(value, low: float, high: float) -> float:
    """将浮点数限制在 [low, high] 范围内。"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return low
    return min(max(v, low), high)
