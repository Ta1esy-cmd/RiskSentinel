# -*- coding: utf-8 -*-
"""深度研判报告素材组装 + 章节模板。

把当前分析任务的真实检测结果（四维评分/高风险条目/决策）与采集到的全量内容、
评论（含发布时间/作者/互动数）组织成一份结构化 Markdown 素材，喂给 ReportEngine
的 generate_report(custom_template=...)，生成对标深度研究报告的万字级事件研判报告。

设计要点（对应问题.md）：
- §1 事件内容流按发布时间倒序 + 真实作者/互动 → 解决"缺前因后果/详细发展过程"
- §2 关键人物 + §4 传播节点（真实 user_id/nickname）→ 解决"缺关键人物/图谱无节点"
- 全程不出现 Query/Media/Insight Agent 字样 → 规避 ReportEngine engineQuote 伪溯源
- 单条正文摘录 ≤240 字、总素材 ≤1.5 万字 → 避免撑爆 LLM 上下文
"""
from __future__ import annotations

from collections import defaultdict
from typing import List

from RiskDetectionEngine.db.accessor import (
    fetch_content_by_topic, fetch_comments_by_topic,
)
from RiskDetectionEngine.event_report_agent import _extract_people, _fallback_people
from RiskDetectionEngine.masking import mask_text


# 深度研判报告章节骨架（对标《美以伊战争深度研究报告》形态）。
# 用 `## N.` 确保 ReportEngine.core.template_parser 稳定切片为一级章节。
DEEP_REPORT_TEMPLATE = """\
# {topic} 舆情事件深度研判报告

## 研究范式与数据说明
研究身份：舆情风险研判分析师。分析范式：纵向时间演进 + 横向主体博弈 + 批判性结构分析三轴交叉。数据来源：微博、抖音、B站、小红书、快手、知乎、贴吧七大平台公开内容与评论，叠加谣言、网络暴力、不当言论、隐私泄露四维风险检测引擎输出。声明：本报告所有结论严格基于采集素材与检测数据，不做超出证据的推断；涉及个人信息均已脱敏处理，不构成任何处置的直接依据。

## 综合摘要
用 400-600 字给出：事件性质一句话定性、主导风险维度、整体风险等级、关键时间节点、核心涉事主体、传播规模（内容条数/评论数/平台分布/互动量），以及最紧迫的 3 条处置建议。本节是决策者 30 秒读懂事件全貌的入口，必须引用素材中的真实数字。

## 一、事件背景与前因（深层起源）
- 1.1 事件触发源：首发内容、首发账号、首发平台、首发时间
- 1.2 社会与舆论土壤：事件折射的深层社会议题、为何引发广泛共鸣
- 1.3 早期信号：爆发前是否已有零星讨论、关键助推节点
要求：必须引用素材"事件内容流"中的真实首发条目（时间/作者/平台/内容摘录），不得泛泛而谈。

## 二、事件发展全过程（纵向时间线，本报告核心章节，不少于2500字）
按时间阶段切分事件演进，每阶段必须包含：时间窗、标志性事件或具体行动、关键人物/账号的决策与表态、传播量与互动数变化、新平台扩散、风险形态演化。要像复盘一场具体事件那样给出可追溯的节点。
- 2.1 起始曝光期（首发到首次破圈）
- 2.2 情绪放大与跨平台扩散期
- 2.3 高潮冲突期（若有：具体对抗/动员/澄清反转/人肉等）
- 2.4 治理介入与衰减期
每阶段必须引用素材"事件内容流"中的具体条目（带时间/作者/互动数），呈现真实发展过程。

## 三、关键人物与涉事主体分析
- 3.1 涉事主体画像：基于素材"关键人物与涉事主体"清单，逐个给出角色定位（首发者/放大者/攻击对象/受害者/澄清方）、行为证据、风险聚焦点
- 3.2 主体间博弈关系：谁攻击谁、谁澄清谁、谁动员谁
要求：只写素材中真实出现的昵称或账号标识，严禁杜撰未在素材中出现的人物。

## 四、舆情传播与节点图谱
- 4.1 传播路径复原：首发平台 → 跨平台搬运链 → 关键放大节点
- 4.2 核心传播节点清单：基于素材"传播节点清单"，列出 TOP10 节点（账号/平台/累计互动/发布条数/首发时间），并分析其为何成为关键节点
- 4.3 协同特征：是否存在短时间窗内同步发布、相同话术、楼中楼动员等协同信号
本节所有节点必须可追溯到素材"传播节点清单"中的真实账号。

## 五、四维风险深度研判
- 5.1 谣言维度：触发条目数、均值、最高分样本剖析、谣言叙事模式
- 5.2 网络暴力维度：攻击对象、攻击话术、动员规模
- 5.3 不当言论维度：敏感领域与红线触碰情况
- 5.4 隐私泄露维度：是否出现个人信息外溢、人肉动员、外溢风险
每维度必须引用素材"四维风险检测明细"中的具体高分条目（四维分/标签/内容摘录）。

## 六、高风险内容逐条剖析
从素材高风险条目中选取 5-8 条，逐条给出：平台、发布时间、作者、四维评分、为何高危、判定依据、处置建议。这是事件颗粒度分析的补强。

## 七、处置建议与应对策略
- 7.1 即时处置（24 小时内）：高风险内容下架/脱敏、攻击账号标记、权威澄清口径
- 7.2 中期策略（72 小时）：跨平台协同处置、证据固化、持续跟踪子任务
- 7.3 长期监测：该话题的演化监测、相关主体画像更新
结合素材"决策建议"中的系统建议。

## 八、结论与后续监测展望
给出综合判断、风险演化趋势预测、后续监测重点。

## 附录
- 附录A 关键人物声明摘录（素材中涉事主体的代表性发文摘录）
- 附录B 关键节点代号对照（账号标识 ↔ 昵称 ↔ 平台 对照表）
- 附录C 高风险内容证据摘录
- 附录D 检测明细与数据来源清单（平台/条数/采集时间窗）
"""


def _to_float(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


async def build_deep_report_material(topic: str, task_results: list, decision: dict) -> str:
    """组装深度报告素材 Markdown。

    Args:
        topic: 分析主题（关键词）。
        task_results: 当前任务的四维检测结果列表（每条含 content_text/platform/
            四维 confidence/risk_tags/overall_harmfulness/verdict 等）。
        decision: 决策结果（risk_level/suggestions 等）。
    Returns:
        一条约 1.2-1.5 万字的 Markdown 字符串，作为 ReportEngine reports=[...] 输入。
    """
    topic = topic or "未指定主题"
    contents = await fetch_content_by_topic(topic, limit=200) or []
    comments = await fetch_comments_by_topic(topic, limit=300) or []
    decision = decision or {}

    # 全量文本供人物抽取（复用 event_report_agent 的正则）
    full_text = "\n".join([c.get("content", "") for c in contents[:80]] +
                          [c.get("content", "") for c in comments[:80]])
    people = _extract_people(full_text)
    if not people:
        people = _fallback_people(full_text, [])

    # 传播节点聚合：按 user_id 累计互动/发布数/首发时间/平台
    node_stats = defaultdict(lambda: {"nickname": "", "platforms": set(), "liked": 0, "count": 0, "first_time": 0})
    for c in contents:
        uid = str(c.get("user_id") or "").strip()
        if not uid or uid == "None":
            continue
        ns = node_stats[uid]
        if not ns["nickname"]:
            ns["nickname"] = c.get("author") or ""
        ns["platforms"].add(c.get("platform") or "未知")
        ns["liked"] += c.get("liked", 0)
        ns["count"] += 1
        t = c.get("time", 0)
        if t and (ns["first_time"] == 0 or t < ns["first_time"]):
            ns["first_time"] = t
    top_nodes = sorted(node_stats.items(), key=lambda kv: kv[1]["liked"], reverse=True)[:30]

    # 高风险检测结果（按危害度降序）
    sorted_results = sorted(task_results or [],
                            key=lambda r: _to_float(r.get("overall_harmfulness")), reverse=True)
    high_risk = [r for r in sorted_results if _to_float(r.get("overall_harmfulness")) >= 0.4]

    lines: List[str] = []
    lines.append(f"# 舆情事件研判素材 · {topic}")
    lines.append("")

    # §0 研究元信息
    plat_dist = defaultdict(int)
    for c in contents:
        plat_dist[c.get("platform") or "未知"] += 1
    n_content, n_comment = len(contents), len(comments)
    d_level = decision.get("risk_level_cn") or decision.get("risk_level") or "未定"
    d_rule = decision.get("rule_matched") or "无"
    d_ratio = decision.get("high_risk_ratio")
    avg = lambda key: round(sum(_to_float(r.get(key)) for r in (task_results or [])) / max(len(task_results), 1), 3)
    lines.append("## 0. 研究元信息")
    lines.append(f"- 采集主题：{topic}")
    lines.append(f"- 数据规模：内容 {n_content} 条、评论 {n_comment} 条")
    lines.append(f"- 平台分布：{', '.join(f'{k} {v}' for k, v in plat_dist.items()) or '无'}")
    lines.append(f"- 四维检测均值：谣言 {avg('rumor_confidence')} | 网络暴力 {avg('cyberbullying_confidence')} | "
                 f"不当言论 {avg('improper_confidence')} | 隐私泄露 {avg('privacy_leak_confidence')}")
    lines.append(f"- 决策结论：风险等级「{d_level}」；判定规则：{d_rule}；高风险占比：{d_ratio if d_ratio is not None else '未统计'}")
    lines.append("- 数据说明：本素材为智舆哨兵舆情检测系统自动采集与检测产出，个人信息已脱敏，仅供研判分析。")
    lines.append("")

    # §1 事件内容流（按发布时间倒序）
    lines.append("## 1. 事件内容流（按发布时间倒序）")
    if not contents:
        lines.append("（未采集到内容数据）")
    else:
        for i, c in enumerate(contents[:45], 1):
            plat = c.get("platform") or "未知"
            t_str = c.get("time_str") or "未知时间"
            nick = (c.get("author") or "匿名")[:24]
            uid = str(c.get("user_id") or "")[:24]
            liked = c.get("liked", 0)
            comm = c.get("comment", 0)
            title = (c.get("title") or "").strip()
            body = mask_text((c.get("content") or "")[:240]).replace("\n", " ")
            head = f"{title} —— " if title and title != body[:len(title)] else ""
            lines.append(f"{i}. [{plat}] {t_str} | 作者:{nick}(id:{uid}) | 赞{liked} 评{comm}")
            lines.append(f"   {head}{body}")
    lines.append("")

    # §2 关键人物与涉事主体
    lines.append("## 2. 关键人物与涉事主体")
    if people:
        for p in people:
            lines.append(f"- {p.get('name')}（{p.get('role')}）：{p.get('evidence')}")
    else:
        lines.append("- （正文未识别到明确具名人物，主体以账号昵称为主，见传播节点清单）")
    # 高频 nickname TOP15（按累计互动）
    nick_stats = defaultdict(lambda: {"plat": set(), "liked": 0, "cnt": 0})
    for c in contents:
        nk = (c.get("author") or "").strip()
        if not nk or len(nk) > 24:
            continue
        nick_stats[nk]["plat"].add(c.get("platform") or "未知")
        nick_stats[nk]["liked"] += c.get("liked", 0)
        nick_stats[nk]["cnt"] += 1
    top_nicks = sorted(nick_stats.items(), key=lambda kv: kv[1]["liked"], reverse=True)[:15]
    if top_nicks:
        lines.append("- 高互动账号 TOP15：")
        for nk, st in top_nicks:
            lines.append(f"  · {nk} | 平台:{'/'.join(st['plat'])} | 累计赞{st['liked']} | 发布{st['cnt']}条")
    # 高风险内容发布者
    if high_risk:
        lines.append("- 高风险内容关联账号：")
        for r in high_risk[:8]:
            lines.append(f"  · [{r.get('platform') or '未知'}] 危害度{_to_float(r.get('overall_harmfulness')):.2f} "
                         f"标签{r.get('risk_tags') or []}")
    lines.append("")

    # §3 四维风险检测明细
    lines.append("## 3. 四维风险检测明细")
    lines.append(f"- 高/中风险条目数：{len(high_risk)}（危害度≥0.4）")
    if high_risk:
        lines.append("- 高风险条目逐条：")
        for i, r in enumerate(high_risk[:15], 1):
            ct = mask_text((r.get("content_text") or "")[:160]).replace("\n", " ")
            lines.append(
                f"  {i}. [{r.get('platform') or '未知'}] 危害度{_to_float(r.get('overall_harmfulness')):.2f} | "
                f"谣{_to_float(r.get('rumor_confidence')):.2f} 网暴{_to_float(r.get('cyberbullying_confidence')):.2f} "
                f"不当{_to_float(r.get('improper_confidence')):.2f} 隐私{_to_float(r.get('privacy_leak_confidence')):.2f} | "
                f"标签{r.get('risk_tags') or []} | 判定{r.get('verdict') or ''}"
            )
            if ct:
                lines.append(f"     内容：{ct}")
    lines.append("")

    # §4 传播节点清单（图谱真实节点底座）
    lines.append("## 4. 传播节点清单（账号 | 昵称 | 平台 | 累计互动 | 发布数 | 首发时间）")
    if top_nodes:
        from datetime import datetime
        for uid, ns in top_nodes:
            ft = datetime.fromtimestamp(ns["first_time"]).strftime("%Y-%m-%d") if ns["first_time"] else "未知"
            lines.append(f"- {uid} | {ns['nickname']} | {'/'.join(ns['platforms'])} | "
                         f"累计互动{ns['liked']} | 发布{ns['count']}条 | 首发{ft}")
    else:
        lines.append("（未提取到可用账号节点）")
    lines.append("")

    # §5 评论热点
    lines.append("## 5. 评论热点（按互动降序）")
    top_comments = sorted(comments, key=lambda c: c.get("liked", 0), reverse=True)[:20]
    if top_comments:
        for i, c in enumerate(top_comments, 1):
            ct = mask_text((c.get("content") or "")[:160]).replace("\n", " ")
            lines.append(f"{i}. [{c.get('platform') or '未知'}] {c.get('time_str') or ''} | "
                         f"{(c.get('author') or '匿名')[:20]} | 子评论{c.get('liked', 0)} | {ct}")
    else:
        lines.append("（未采集到评论）")
    lines.append("")

    # §6 决策建议
    lines.append("## 6. 系统决策建议")
    sugs = decision.get("suggestions") or []
    if sugs:
        for s in sugs:
            lines.append(f"- {s}")
    else:
        lines.append("- （系统未生成具体建议）")

    return "\n".join(lines)
