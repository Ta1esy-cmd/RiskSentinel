"""Event evolution and people intelligence report agent.

The implementation is deterministic so the competition demo can run without
external LLM or database dependencies. The returned structure is intentionally
close to what a future multi-agent implementation would produce.
"""

from __future__ import annotations

import re
import time
from typing import Dict, Iterable, List


AGENT_STEPS = [
    {
        "agent": "DataSourceAgent",
        "round": 1,
        "stage": "数据归集",
        "message": "读取检测样本、风险标签、平台字段和证据片段，建立事件素材池。",
    },
    {
        "agent": "TimelineAgent",
        "round": 2,
        "stage": "演变分析",
        "message": "按触发词、传播动作和治理节点切分舆情发展阶段。",
    },
    {
        "agent": "PeopleProfilerAgent",
        "round": 3,
        "stage": "人物分析",
        "message": "识别涉事主体、攻击对象、扩散者和潜在受害者，生成画像与子任务。",
    },
    {
        "agent": "RiskSynthesisAgent",
        "round": 4,
        "stage": "综合研判",
        "message": "融合谣言、网暴、隐私泄露等风险结论，形成阶段性危害判断。",
    },
    {
        "agent": "ReportWriterAgent",
        "round": 5,
        "stage": "报告成文",
        "message": "组装事件过程、人物报告、证据来源和处置建议，输出可展示报告。",
    },
]

# 强人物动作词——后面跟着这类动词的 2-4 字片段更可能是人名/主体名。
# 注意：去掉了「被/称/曝光」这类过于宽泛、会捕获任意前缀短语的后缀。
PERSON_ACTION_SUFFIXES = r"(?:回应道|回应称|发表|发布|声称|表示道|爆料道|爆料称|首发)"

# 非人名停用词：抽取出的片段若「等于」或「包含」下列任一子串，一律排除。
# 包含匹配是为了挡住「这件事情」「大家快转」这类由量词/泛指词构成的前缀。
NON_PERSON_TERMS = {
    # 事件/信息类
    "网传", "转发", "曝光", "人肉", "官方", "学校", "食堂", "食品", "评论",
    "网友", "事件", "事情", "视频", "图片", "消息", "内容", "信息", "新闻",
    "谣言", "传言", "爆料", "扩散", "传播", "首发", "首发者",
    # 泛指/指示词
    "大家", "所有人", "这个人", "那个人", "当事人", "这个人", "这个", "那个",
    "这些", "那些", "这种", "那种", "他们", "她们", "我们", "你们", "人们",
    # 动作/动词
    "去冲", "快转", "疯传", "流出", "冲了", "曝光", "围观", "声讨",
    # 实体/敏感词
    "手机", "身份", "证号", "身份证", "博主", "账号", "平台", "媒体",
    # 量词/副词尾
    "一件", "一条", "一个", "已经", "正在", "马上", "立刻", "突然",
}


def build_event_report(text: str, risk_result: dict | None = None, topic: str = "") -> dict:
    risk_result = risk_result or {}
    text = text or ""
    tags = risk_result.get("risk_tags") or []
    engine_scores = (risk_result.get("fusion_detail") or {}).get("engine_scores", {})
    people = _extract_people(text)
    if not people:
        people = _fallback_people(text, tags)

    timeline = _build_timeline(text, tags)
    evolution = _build_evolution(timeline, tags)
    people_reports = [_build_person_report(person, text, tags) for person in people]

    return {
        "title": f"{topic or '单条样本'}舆情演化与人物研判报告",
        "summary": _summary(tags, risk_result),
        "data_sources": _data_sources(risk_result),
        "agent_rounds": AGENT_STEPS,
        "timeline": timeline,
        "evolution": evolution,
        "people": people_reports,
        "subagent_plan": _subagent_plan(people_reports),
        "risk_synthesis": _risk_synthesis(tags, engine_scores, risk_result),
        "governance_plan": _governance_plan(tags),
    }


def stream_event_report(text: str, risk_result: dict | None = None, topic: str = "") -> Iterable[dict]:
    for step in AGENT_STEPS:
        yield {"type": "agent_step", "data": step}
        time.sleep(0.25)
    report = build_event_report(text=text, risk_result=risk_result, topic=topic)
    yield {"type": "report", "data": report}
    yield {"type": "done", "data": {"message": "事件研判报告生成完成"}}


def _summary(tags: List[str], risk_result: dict) -> dict:
    dominant = risk_result.get("dominant_tag") or (tags[0] if tags else "无明显风险")
    harm = float(risk_result.get("overall_harmfulness") or 0.0)
    return {
        "dominant_tag": dominant,
        "risk_tags": tags,
        "overall_harmfulness": round(harm, 4),
        "judgment": "复合型高风险事件" if len(tags) >= 2 or harm >= 0.9 else "一般舆情事件",
        "key_risk": "谣言扩散、围攻动员与隐私泄露交织" if len(tags) >= 2 else dominant,
    }


def _data_sources(risk_result: dict) -> List[dict]:
    return [
        {
            "name": "内容样本",
            "type": "manual_input",
            "used_for": "事件叙事、风险触发词、人物提及",
            "confidence": "high",
        },
        {
            "name": "四维风险检测结果",
            "type": "engine_output",
            "used_for": "谣言、网暴、不当言论、隐私泄露标签融合",
            "confidence": "high" if risk_result else "sample",
        },
        {
            "name": "证据片段",
            "type": "violation_segments",
            "used_for": "攻击语句、PII、动员话术定位",
            "confidence": "high",
        },
        {
            "name": "平台与传播字段",
            "type": "platform_metadata",
            "used_for": "后续接入爬虫后的传播路径复原",
            "confidence": "pending",
        },
    ]


def _is_likely_person_name(name: str) -> bool:
    """判断抽取出的片段是否可能是人名/主体名。

    旧实现只在「全等」时查停用词，无法挡住「这件事情」这种含泛指词的前缀。
    现改为：片段等于、或包含任一停用词子串，即判为非人名。同时排除以
    动词/量词字结尾的片段。
    """
    for term in NON_PERSON_TERMS:
        if term in name:
            return False
    # 以常见动词/量词字结尾的片段多半不是人名
    bad_tail = "了过道着地得个件条种些人者"
    if name and name[-1] in bad_tail:
        return False
    return True


def _extract_people(text: str) -> List[dict]:
    names = sorted(set(re.findall(
        r"[一-龥]{2,4}(?=" + PERSON_ACTION_SUFFIXES + r")", text
    )))
    people = []
    for name in names[:6]:
        if not _is_likely_person_name(name):
            continue
        people.append({
            "name": name,
            "role": "涉事主体",
            "evidence": f"文本中出现“{name}”并伴随事件动作词",
        })
    return people


def _fallback_people(text: str, tags: List[str]) -> List[dict]:
    people = []
    if "博主" in text or "他" in text or "她" in text:
        people.append({
            "name": "被曝光对象",
            "role": "疑似受害者/攻击目标",
            "evidence": "样本中出现人肉、曝光或围攻动员表达",
        })
    if "大家" in text or "转发" in text or "冲了" in text:
        people.append({
            "name": "扩散动员群体",
            "role": "传播放大者",
            "evidence": "样本中出现集体行动或转发扩散表达",
        })
    if "谣言" in tags or "网传" in text:
        people.append({
            "name": "首发/爆料账号",
            "role": "信息源待核查对象",
            "evidence": "样本中存在未经证实的网传或爆料叙事",
        })
    return people


def _build_timeline(text: str, tags: List[str]) -> List[dict]:
    timeline = [
        {
            "phase": "起始曝光",
            "signal": "出现网传、爆料或未经证实断言",
            "detail": "事件以强判断、强情绪或未证实信息进入公众视野。",
            "risk": "谣言" if "谣言" in tags else "关注度上升",
        },
        {
            "phase": "情绪放大",
            "signal": "评论区出现攻击、讽刺、辱骂或站队",
            "detail": "讨论从事实判断转向身份攻击和情绪宣泄。",
            "risk": "网络暴力" if "网络暴力" in tags else "舆论撕裂",
        },
    ]
    if "隐私泄露" in tags or re.search(r"1[3-9]\d{9}|\d{17}[\dXx]", text):
        timeline.append({
            "phase": "隐私外溢",
            "signal": "手机号、身份证号、住址等可识别信息被曝光",
            "detail": "线上舆论可能转化为现实骚扰、精准攻击或二次传播。",
            "risk": "隐私泄露",
        })
    timeline.append({
        "phase": "治理介入",
        "signal": "需要人工复核、脱敏、澄清和平台协同处置",
        "detail": "系统建议进入证据固化、传播限制和权威回应流程。",
        "risk": "处置窗口期",
    })
    return timeline


def _build_evolution(timeline: List[dict], tags: List[str]) -> List[dict]:
    return [
        {
            "name": "事实争议期",
            "description": "公众首先围绕事件真假和责任归属展开讨论。",
            "drivers": ["未经证实信息", "强结论表述", "权威信息缺口"],
        },
        {
            "name": "情绪对抗期",
            "description": "话题从事实核验转入价值判断和群体攻击。",
            "drivers": ["攻击性语言", "围攻动员", "评论区放大"],
        },
        {
            "name": "现实伤害期" if "隐私泄露" in tags else "平台治理期",
            "description": "若出现个人信息暴露，风险会从线上讨论外溢到现实生活。",
            "drivers": ["隐私信息传播", "跨平台搬运", "线下骚扰风险"],
        },
    ]


def _build_person_report(person: dict, text: str, tags: List[str]) -> dict:
    role = person["role"]
    risk_focus = []
    if role.startswith("疑似受害者"):
        risk_focus = ["隐私保护", "网暴防护", "证据留存"]
    elif "传播" in role:
        risk_focus = ["传播路径", "动员话术", "账号协同"]
    else:
        risk_focus = ["身份核验", "信息源可信度", "首发证据"]
    return {
        "name": person["name"],
        "role": role,
        "evidence": person["evidence"],
        "risk_focus": risk_focus,
        "known_info": [
            "当前仅基于样本文本和检测结果生成，不直接断定真实身份。",
            "涉及个人隐私的字段应在报告和展示中默认脱敏。",
        ],
        "next_actions": [
            "核验该主体在原平台的账号主页、发布时间和互动记录。",
            "抽取与该主体相关的评论、转发、截图和二次传播链路。",
            "将主体信息交给独立子 Agent 进行背景资料整理与风险复核。",
        ],
    }


def _subagent_plan(people_reports: List[dict]) -> List[dict]:
    return [
        {
            "subagent_name": f"{item['name']}画像子Agent",
            "target": item["name"],
            "mission": "整理主体相关信息、证据链、风险点和待核验问题",
            "inputs": ["原始样本", "评论/转发记录", "平台账号元数据", "风险检测证据"],
            "outputs": ["人物画像卡", "证据列表", "风险等级", "处置建议"],
        }
        for item in people_reports
    ]


def _risk_synthesis(tags: List[str], engine_scores: Dict[str, dict], risk_result: dict) -> dict:
    engines = []
    for key, label in [
        ("rumor", "谣言"),
        ("cyberbullying", "网络暴力"),
        ("improper_speech", "不当言论"),
        ("privacy_leak", "隐私泄露"),
    ]:
        score = engine_scores.get(key, {})
        engines.append({
            "name": label,
            "confidence": round(float(score.get("confidence") or 0.0), 4),
            "triggered": bool(score.get("triggered")),
        })
    return {
        "engines": engines,
        "dominant_tag": risk_result.get("dominant_tag") or "",
        "compound_risk": len(tags) >= 2,
        "conclusion": "多风险叠加，建议按安全事件响应流程处置。" if len(tags) >= 2 else "建议持续监测并人工复核。",
    }


def _governance_plan(tags: List[str]) -> List[str]:
    actions = ["固化原始内容、账号、时间和互动证据。"]
    if "谣言" in tags:
        actions.append("补充权威信息源核验，准备澄清口径。")
    if "网络暴力" in tags:
        actions.append("标记攻击性评论和动员账号，限制围攻扩散。")
    if "隐私泄露" in tags:
        actions.append("立即脱敏或下架个人信息，阻断二次传播。")
    actions.append("按人物主体创建子 Agent，持续跟踪新增证据。")
    return actions


# ── 基于 LLM 的结构化长文研判报告（方案 B）──
# 复用外部传入的 LLMClient 实例（RiskDetectionAgent.llm），不在本模块自建，
# 避免重复加载配置/重试装饰器，也保持本模块对 LLM 依赖的可选性。

REPORT_SYSTEM_PROMPT = """你是智舆哨兵舆情风险研判系统的资深分析师。请基于提供的多平台舆情检测结果数据，撰写一份专业、全面、数据驱动的舆情风险研判报告。

严格要求：
1. 必须严格基于提供的检测数据（四维评分、风险标签、危害度、处置建议、条目内容），不得编造数据中不存在的事实、人物、数字或事件细节。
2. 语言专业、客观、具体，多用检测数据支撑结论（引用四维评分、条目数量、危害度数值）。
3. 生成恰好 6 个章节，每章 300-500 字，总报告 2500-4000 字。
4. 章节顺序固定为：一、舆情态势总览；二、四维风险深度分析（谣言/网络暴力/不当言论/隐私泄露）；三、高风险内容逐条剖析；四、传播特征与溯源；五、处置策略建议；六、结论与后续监测。
5. 严格以 JSON 返回，schema：
{"title":"报告标题","summary":{"judgment":"一句话核心判断","dominant_tag":"主导风险","risk_level_cn":"风险等级","key_findings":["关键发现1","关键发现2"]},"sections":[{"heading":"章节标题","body":"章节正文"}],"suggestions":["处置建议1","处置建议2"]}
其中 sections 数组必须依次包含前述 6 个章节，每项含 heading 与 body 两个字段。
只返回 JSON，不要任何额外文字、解释或代码块标记。"""


def _to_float(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


def _build_report_material(topic: str, results: list, decision: dict) -> str:
    """把当前任务的检测结果 + 决策组装成喂给 LLM 的结构化素材文本。"""
    results = results or []
    decision = decision or {}
    total = len(results)

    high = [r for r in results if _to_float(r.get("overall_harmfulness")) >= 0.7]
    mid = [r for r in results if 0.4 <= _to_float(r.get("overall_harmfulness")) < 0.7]

    plat: Dict[str, int] = {}
    for r in results:
        p = r.get("platform") or "未知"
        plat[p] = plat.get(p, 0) + 1

    def avg(key):
        vs = [_to_float(r.get(key)) for r in results]
        return round(sum(vs) / len(vs), 3) if vs else 0.0

    hot = sorted(results, key=lambda r: _to_float(r.get("overall_harmfulness")), reverse=True)[:15]

    lines = []
    lines.append(f"# 检测主题：{topic or '未指定'}")
    lines.append("## 检测范围")
    lines.append(f"共检测 {total} 条内容（含正文与评论）。"
                 f"高风险(危害度>=0.7) {len(high)} 条，中风险(0.4-0.7) {len(mid)} 条，"
                 f"低风险 {total - len(high) - len(mid)} 条。")
    lines.append("平台分布：" + (", ".join(f"{k} {v}" for k, v in plat.items()) or "无"))
    lines.append("## 四维综合评分（全体均值）")
    lines.append(f"谣言 {avg('rumor_confidence')} | 网络暴力 {avg('cyberbullying_confidence')} | "
                 f"不当言论 {avg('improper_confidence')} | 隐私泄露 {avg('privacy_leak_confidence')}")
    lines.append("## 决策结论")
    lines.append(f"风险等级：{decision.get('risk_level_cn') or decision.get('risk_level') or '未定'}；"
                 f"判定规则：{decision.get('rule_matched') or '无'}；"
                 f"高风险占比：{decision.get('high_risk_ratio') or '未统计'}")
    lines.append("## 重点条目明细（按危害度降序，最多15条）")
    for i, r in enumerate(hot, 1):
        content = (r.get("content_text") or "")[:200].replace("\n", " ")
        tags = r.get("risk_tags") or []
        lines.append(
            f"{i}. [{r.get('platform') or '未知'}] 危害度 {_to_float(r.get('overall_harmfulness')):.3f} | "
            f"谣言{_to_float(r.get('rumor_confidence')):.2f} 网暴{_to_float(r.get('cyberbullying_confidence')):.2f} "
            f"不当{_to_float(r.get('improper_confidence')):.2f} 隐私{_to_float(r.get('privacy_leak_confidence')):.2f} | "
            f"标签{tags} | 判定{r.get('verdict') or ''}"
        )
        if content:
            lines.append(f"   内容摘录：{content}")
    sugs = decision.get("suggestions") or []
    if sugs:
        lines.append("## 系统决策建议")
        for s in sugs:
            lines.append(f"- {s}")
    return "\n".join(lines)


def _fallback_rule_report(topic: str, results: list, decision: dict, reason: str = "") -> dict:
    """LLM 不可用时的降级：基于统计拼一份基础结构化报告，保证总有输出。"""
    results = results or []
    decision = decision or {}
    total = len(results)
    high = [r for r in results if _to_float(r.get("overall_harmfulness")) >= 0.7]
    avg_harm = round(sum(_to_float(r.get("overall_harmfulness")) for r in results) / total, 3) if total else 0.0
    level = decision.get("risk_level_cn") or decision.get("risk_level") or "未定"

    sections = [
        {"heading": "一、舆情态势总览",
         "body": f"本次共检测 {total} 条内容，其中高风险 {len(high)} 条，平均危害度 {avg_harm}，"
                 f"整体风险等级为「{level}」。当前 LLM 服务不可用，以下为基于检测统计的降级摘要，"
                 f"建议稍后重试以获取完整研判报告。"},
        {"heading": "二、四维风险深度分析",
         "body": "本节需 LLM 对四维评分进行语义解读，当前为降级模式暂略。"
                 "可在 LLM 恢复后重新生成获取完整分析。"},
        {"heading": "六、结论与后续监测",
         "body": f"综合判定：{level}。建议针对 {len(high)} 条高风险内容即时处置，"
                 f"并对该话题持续监测演化趋势。"},
    ]
    return {
        "title": f"{topic or '舆情'}风险研判报告（降级摘要）",
        "summary": {
            "judgment": f"检测 {total} 条，高风险 {len(high)} 条",
            "dominant_tag": decision.get("rule_matched") or "待定",
            "risk_level_cn": level,
            "key_findings": [f"平均危害度 {avg_harm}", f"高风险条目 {len(high)} 条"],
        },
        "sections": sections,
        "suggestions": decision.get("suggestions") or [],
        "generation_mode": "fallback",
        "fallback_reason": reason,
    }


async def build_llm_event_report(topic: str, results: list, decision: dict, llm_client) -> dict:
    """基于 LLM 生成结构化长文研判报告。

    输入为当前任务的真实检测结果列表与决策（调用前已脱敏）。返回固定 schema：
    {title, summary{...}, sections[{heading,body}], suggestions, generation_mode}。
    LLM 调用或解析失败时降级到 _fallback_rule_report，保证总有可用输出。
    """
    material = _build_report_material(topic, results, decision)
    try:
        raw = await llm_client.ainvoke(REPORT_SYSTEM_PROMPT, material, temperature=0.5)
    except Exception as e:  # noqa: BLE001 降级保护，任何 LLM 异常都不能让报告端点 500
        return _fallback_rule_report(topic, results, decision, reason=f"LLM调用失败: {e}")

    parsed = llm_client.parse_json_response(raw) if llm_client is not None else None
    if not parsed or not isinstance(parsed, dict) or not parsed.get("sections"):
        return _fallback_rule_report(topic, results, decision, reason="LLM返回无法解析为报告结构")

    # 规范化输出，保证前端字段稳定
    parsed.setdefault("title", f"{topic or '舆情'}风险研判报告")
    parsed.setdefault("summary", {})
    if not isinstance(parsed.get("summary"), dict):
        parsed["summary"] = {}
    parsed.setdefault("suggestions", decision.get("suggestions") or [])
    if not isinstance(parsed.get("suggestions"), list):
        parsed["suggestions"] = []
    parsed["generation_mode"] = "llm"
    return parsed
