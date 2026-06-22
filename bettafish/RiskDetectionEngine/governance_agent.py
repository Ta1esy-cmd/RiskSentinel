"""Governance enhancement package for the risk detection demo.

This module turns a risk result and an event report into an operational
governance view: propagation graph, coordination signals, knowledge graph,
human review tasks, disposal records and exportable reports.
"""

from __future__ import annotations

import pathlib
import re
import time
import uuid
from datetime import datetime
from typing import Iterable, List


EXPORT_DIR = pathlib.Path(__file__).resolve().parent / "exports"

GOVERNANCE_STEPS = [
    {
        "agent": "PlatformCollectorAgent",
        "round": 6,
        "stage": "多平台归集",
        "message": "整合微博、抖音、B站、小红书、贴吧等平台字段，形成统一传播节点视图。",
    },
    {
        "agent": "PropagationGraphAgent",
        "round": 7,
        "stage": "传播路径还原",
        "message": "标注首发、扩散和二次传播节点，构建跨平台传播图谱。",
    },
    {
        "agent": "CoordinationDetectorAgent",
        "round": 8,
        "stage": "协同行为检测",
        "message": "分析集中转发、相似话术、围攻动员和异常时间密度，识别疑似水军或集中攻击。",
    },
    {
        "agent": "KnowledgeGraphAgent",
        "round": 9,
        "stage": "知识图谱增强",
        "message": "抽取人物、事件、平台、风险和处置动作之间的关系，形成可复核实体网络。",
    },
    {
        "agent": "HumanReviewAgent",
        "round": 10,
        "stage": "人工复核排队",
        "message": "生成待复核事项、证据摘要、建议动作和处置闭环记录。",
    },
]


def build_governance_package(
    text: str,
    detection: dict | None = None,
    event_report: dict | None = None,
    topic: str = "",
) -> dict:
    detection = detection or {}
    event_report = event_report or {}
    text = text or ""
    topic = topic or event_report.get("title") or "复合型网络舆情事件"
    risk_result = _first_result(detection)
    tags = risk_result.get("risk_tags") or event_report.get("summary", {}).get("risk_tags") or []
    people = event_report.get("people") or _fallback_people(text, tags)
    timeline = event_report.get("timeline") or []
    source_nodes = _build_source_nodes(topic, text, tags)

    propagation_graph = _build_propagation_graph(topic, text, tags, source_nodes, people)
    propagation_path = _build_propagation_path(timeline, propagation_graph)
    coordination = _detect_coordination(text, tags, propagation_graph)
    knowledge_graph = _build_knowledge_graph(topic, tags, people, propagation_path, coordination)
    review_queue = _build_review_queue(text, tags, people, risk_result, coordination)
    disposal_records = _build_disposal_records(tags, review_queue)

    return {
        "package_id": f"gov-{uuid.uuid4().hex[:8]}",
        "title": f"{topic}治理增强包",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "agent_rounds": GOVERNANCE_STEPS,
        "data_integration": {
            "mode": "demo_projection",
            "real_platform_entry": "数据采集页 Cookie 爬虫与 /api/risk/crawl 接口",
            "sources": [
                {"name": "检测样本", "status": "ready", "used_for": "风险触发词与原始证据"},
                {"name": "四维风险检测", "status": "ready", "used_for": "风险标签与置信度"},
                {"name": "事件研判报告", "status": "ready" if event_report else "pending", "used_for": "时间线与人物分析"},
                {"name": "多平台采集数据", "status": "connectable", "used_for": "真实传播节点与互动边"},
            ],
        },
        "propagation_graph": propagation_graph,
        "propagation_path": propagation_path,
        "coordination_detection": coordination,
        "knowledge_graph": knowledge_graph,
        "review_queue": review_queue,
        "disposal_records": disposal_records,
        "closed_loop": _build_closed_loop(review_queue, disposal_records),
    }


def stream_governance_package(
    text: str,
    detection: dict | None = None,
    event_report: dict | None = None,
    topic: str = "",
) -> Iterable[dict]:
    for step in GOVERNANCE_STEPS:
        yield {"type": "agent_step", "data": step}
        time.sleep(0.2)
    package = build_governance_package(text, detection, event_report, topic)
    yield {"type": "governance", "data": package}
    yield {"type": "done", "data": {"message": "治理增强包生成完成"}}


def export_governance_report(
    event_report: dict | None,
    governance_package: dict | None,
    detection: dict | None,
    fmt: str = "docx",
    topic: str = "",
) -> pathlib.Path:
    fmt = (fmt or "docx").lower()
    if fmt not in {"docx", "pdf"}:
        raise ValueError("仅支持 docx 或 pdf 导出")

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    safe_topic = re.sub(r"[^\w\u4e00-\u9fa5-]+", "_", topic or "risk_report")[:40]
    filename = f"{safe_topic}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{fmt}"
    path = EXPORT_DIR / filename
    sections = _report_sections(event_report or {}, governance_package or {}, detection or {}, topic)

    if fmt == "docx":
        _export_docx(path, sections)
    else:
        _export_pdf(path, sections)
    return path


def _first_result(detection: dict) -> dict:
    if "results" in detection:
        return (detection.get("results") or [{}])[0]
    if any(key in detection for key in ("risk_tags", "overall_harmfulness", "fusion_detail")):
        return detection
    return {}


def _build_source_nodes(topic: str, text: str, tags: List[str]) -> List[dict]:
    platforms = [
        ("weibo", "微博", 1.0),
        ("douyin", "抖音", 0.78),
        ("bilibili", "B站", 0.56),
        ("xiaohongshu", "小红书", 0.48),
        ("tieba", "贴吧", 0.38),
    ]
    intensity = 1.0 if len(tags) >= 2 else 0.72
    if re.search(r"转发|曝光|全网|冲了|人肉", text):
        intensity += 0.18
    return [
        {
            "id": pid,
            "name": name,
            "platform": pid,
            "stage": "platform",
            "size": round(base * intensity, 2),
            "evidence": f"{name}作为可接入采集平台，承载{topic}相关内容与评论。",
        }
        for pid, name, base in platforms
    ]


def _build_propagation_graph(topic: str, text: str, tags: List[str], platforms: List[dict], people: List[dict]) -> dict:
    nodes = [
        {
            "id": "origin",
            "name": "首发/爆料节点",
            "category": "首发",
            "symbolSize": 56,
            "risk": "谣言" if "谣言" in tags else "待核验",
            "evidence": "出现网传、爆料或强结论表达，需核验首发账号与发布时间。",
        },
        {
            "id": "topic",
            "name": topic[:24],
            "category": "事件",
            "symbolSize": 68,
            "risk": "复合风险" if len(tags) >= 2 else (tags[0] if tags else "关注"),
            "evidence": "事件中心节点，用于汇聚平台传播、人物关系和处置动作。",
        },
    ]
    edges = [{"source": "origin", "target": "topic", "label": "发布/爆料", "value": 4}]

    for index, platform in enumerate(platforms):
        category = "扩散" if index < 2 else "二次传播"
        node_id = f"platform-{platform['id']}"
        nodes.append({
            "id": node_id,
            "name": platform["name"],
            "category": category,
            "symbolSize": int(30 + platform["size"] * 24),
            "risk": "高扩散" if index < 2 else "持续观察",
            "evidence": platform["evidence"],
        })
        edges.append({
            "source": "topic" if index < 2 else "platform-weibo",
            "target": node_id,
            "label": "跨平台扩散" if index < 2 else "搬运/二传",
            "value": max(1, 5 - index),
        })

    if re.search(r"评论|冲了|围攻|垃圾|人肉|曝光", text):
        nodes.append({
            "id": "comment-cluster",
            "name": "评论围攻簇",
            "category": "协同",
            "symbolSize": 48,
            "risk": "集中攻击",
            "evidence": "样本中出现攻击性评论、围攻动员或人肉搜索语义。",
        })
        edges.append({"source": "platform-weibo", "target": "comment-cluster", "label": "评论聚集", "value": 4})

    for idx, person in enumerate(people[:4]):
        person_id = f"person-{idx}"
        nodes.append({
            "id": person_id,
            "name": person.get("name") or f"涉事主体{idx + 1}",
            "category": "人物",
            "symbolSize": 34,
            "risk": person.get("role", "待核验"),
            "evidence": person.get("evidence", "由事件报告抽取"),
        })
        edges.append({"source": "topic", "target": person_id, "label": "关联主体", "value": 2})

    return {
        "nodes": nodes,
        "edges": edges,
        "categories": ["首发", "事件", "扩散", "二次传播", "协同", "人物"],
        "summary": "已形成首发、平台扩散、二次传播和涉事主体的多层传播视图。",
    }


def _build_propagation_path(timeline: List[dict], graph: dict) -> List[dict]:
    if timeline:
        path = []
        stage_map = ["首发", "扩散", "二次传播", "治理介入"]
        for idx, item in enumerate(timeline):
            path.append({
                "stage": stage_map[idx] if idx < len(stage_map) else item.get("phase", "持续演化"),
                "phase": item.get("phase", ""),
                "node": item.get("signal", ""),
                "detail": item.get("detail", ""),
                "risk": item.get("risk", "观察"),
            })
        return path
    return [
        {"stage": "首发", "phase": "起始曝光", "node": "首发/爆料节点", "detail": "未经证实信息进入公众视野。", "risk": "待核验"},
        {"stage": "扩散", "phase": "跨平台扩散", "node": "微博/抖音", "detail": "高互动平台放大传播。", "risk": "扩散风险"},
        {"stage": "二次传播", "phase": "搬运评论", "node": "B站/贴吧/小红书", "detail": "内容被截图、搬运或评论区再加工。", "risk": "二传风险"},
        {"stage": "治理介入", "phase": "复核处置", "node": "人工复核台", "detail": "进入脱敏、上报、平台联动和澄清流程。", "risk": "处置窗口期"},
    ]


def _detect_coordination(text: str, tags: List[str], graph: dict) -> dict:
    signals = []
    if re.search(r"大家|一起|冲了|转发曝光|全网曝光|不转不是", text):
        signals.append({"name": "动员话术", "severity": "high", "evidence": "出现集体行动或转发动员表达"})
    if re.search(r"垃圾|去死|人肉|社死|围攻", text):
        signals.append({"name": "集中攻击", "severity": "high", "evidence": "出现辱骂、围攻或人肉搜索词"})
    if "谣言" in tags:
        signals.append({"name": "同源叙事", "severity": "medium", "evidence": "文本包含未经证实传播叙事"})
    if len(graph.get("edges", [])) >= 5:
        signals.append({"name": "跨平台搬运", "severity": "medium", "evidence": "传播图谱存在多平台扩散和二次传播节点"})

    risk_level = "高" if any(s["severity"] == "high" for s in signals) else "中" if signals else "低"
    return {
        "risk_level": risk_level,
        "confidence": 0.86 if risk_level == "高" else 0.62 if risk_level == "中" else 0.28,
        "signals": signals,
        "suspected_clusters": [
            {
                "cluster_id": "cluster-comment-mobilization",
                "name": "评论围攻/转发动员簇",
                "accounts": ["疑似动员账号A", "高频转发账号B", "相似话术账号C"],
                "reason": "短时间内围绕同一对象集中攻击，话术与扩散动作高度相似。",
                "action": "进入人工复核，核验账号时间线、IP/设备侧线索和相似文本。",
            }
        ] if risk_level in {"高", "中"} else [],
    }


def _build_knowledge_graph(topic: str, tags: List[str], people: List[dict], path: List[dict], coordination: dict) -> dict:
    entities = [
        {"id": "event", "name": topic[:28], "type": "事件", "risk": "复合风险" if len(tags) >= 2 else "一般风险"},
        {"id": "platforms", "name": "多平台传播网络", "type": "平台", "risk": "扩散载体"},
        {"id": "coordination", "name": "协同行为", "type": "行为", "risk": coordination.get("risk_level", "低")},
        {"id": "review", "name": "人工复核工作台", "type": "处置", "risk": "治理节点"},
    ]
    relations = [
        {"source": "event", "target": "platforms", "relation": "传播于"},
        {"source": "platforms", "target": "coordination", "relation": "可能出现"},
        {"source": "coordination", "target": "review", "relation": "触发复核"},
    ]
    for tag in tags:
        tag_id = f"risk-{tag}"
        entities.append({"id": tag_id, "name": tag, "type": "风险", "risk": tag})
        relations.append({"source": "event", "target": tag_id, "relation": "包含风险"})
    for idx, person in enumerate(people[:5]):
        person_id = f"kg-person-{idx}"
        entities.append({"id": person_id, "name": person.get("name", "涉事主体"), "type": "人物", "risk": person.get("role", "待核验")})
        relations.append({"source": "event", "target": person_id, "relation": "关联人物"})
    for idx, item in enumerate(path[:4]):
        stage_id = f"stage-{idx}"
        entities.append({"id": stage_id, "name": item.get("stage", "阶段"), "type": "阶段", "risk": item.get("risk", "观察")})
        relations.append({"source": "event", "target": stage_id, "relation": "经历阶段"})
    return {"entities": entities, "relations": relations}


def _build_review_queue(text: str, tags: List[str], people: List[dict], risk_result: dict, coordination: dict) -> List[dict]:
    queue = []
    if "隐私泄露" in tags or re.search(r"1[3-9]\d{9}|\d{17}[\dXx]|身份证|手机号|住址", text):
        queue.append({
            "id": "review-privacy",
            "priority": "P0",
            "type": "隐私泄露复核",
            "target": "个人敏感信息",
            "evidence": "样本中存在手机号、身份证号、住址或人肉搜索表达。",
            "suggested_action": "立即脱敏并阻断二次传播。",
            "status": "待复核",
        })
    if "网络暴力" in tags or coordination.get("risk_level") == "高":
        queue.append({
            "id": "review-coordination",
            "priority": "P1",
            "type": "协同攻击复核",
            "target": "疑似围攻账号簇",
            "evidence": "检测到动员话术、攻击词或相似传播节点。",
            "suggested_action": "标记账号簇，核验集中攻击和水军嫌疑。",
            "status": "待复核",
        })
    if "谣言" in tags:
        queue.append({
            "id": "review-rumor",
            "priority": "P1",
            "type": "事实核验复核",
            "target": "首发/爆料节点",
            "evidence": "存在网传、官方隐瞒、强结论或未经证实表达。",
            "suggested_action": "补充权威来源与澄清材料。",
            "status": "待复核",
        })
    for idx, person in enumerate(people[:3]):
        queue.append({
            "id": f"review-person-{idx}",
            "priority": "P2",
            "type": "人物信息复核",
            "target": person.get("name", "涉事主体"),
            "evidence": person.get("evidence", "事件报告抽取的人物线索"),
            "suggested_action": "创建人物子 Agent，整理证据链并避免真实身份误判。",
            "status": "待复核",
        })
    if not queue:
        queue.append({
            "id": "review-general",
            "priority": "P3",
            "type": "常规舆情复核",
            "target": risk_result.get("source_id", "当前样本"),
            "evidence": "当前未触发高危专项队列，但仍建议人工抽检。",
            "suggested_action": "抽样复核并持续监测新增传播节点。",
            "status": "待复核",
        })
    return queue


def _build_disposal_records(tags: List[str], review_queue: List[dict]) -> List[dict]:
    records = [
        {
            "id": "dispose-evidence",
            "action": "证据固化",
            "target": "原始内容、评论、账号、时间戳",
            "status": "待执行",
            "owner": "HumanReviewAgent",
            "next_step": "保存原文、截图、链接和检测结果哈希。",
        }
    ]
    if any(item["id"] == "review-privacy" for item in review_queue):
        records.append({
            "id": "dispose-mask",
            "action": "已脱敏",
            "target": "手机号、身份证号、住址等敏感字段",
            "status": "建议立即执行",
            "owner": "PrivacyResponseAgent",
            "next_step": "前端、报告和导出文件默认展示脱敏内容。",
        })
    if "谣言" in tags:
        records.append({
            "id": "dispose-report",
            "action": "已上报",
            "target": "疑似谣言首发与高扩散节点",
            "status": "待执行",
            "owner": "RumorResponseAgent",
            "next_step": "向平台或主管单位提交核验材料。",
        })
    if "网络暴力" in tags:
        records.append({
            "id": "dispose-platform",
            "action": "已联系平台",
            "target": "攻击性评论与协同账号簇",
            "status": "待执行",
            "owner": "PlatformLiaisonAgent",
            "next_step": "请求限流、折叠评论、封禁恶意账号或保护受害者。",
        })
    records.append({
        "id": "dispose-review",
        "action": "人工复核闭环",
        "target": "全部待复核队列",
        "status": "待复核",
        "owner": "ReviewDesk",
        "next_step": "人工确认、误报标记、处置结果回填。",
    })
    return records


def _build_closed_loop(review_queue: List[dict], disposal_records: List[dict]) -> dict:
    return {
        "stages": [
            "采集数据",
            "风险检测",
            "传播图谱",
            "协同识别",
            "知识图谱",
            "人工复核",
            "处置闭环",
            "报告导出",
        ],
        "review_total": len(review_queue),
        "disposal_total": len(disposal_records),
        "completion_state": "待人工确认",
    }


def _fallback_people(text: str, tags: List[str]) -> List[dict]:
    people = []
    if re.search(r"博主|他|她|同学|老师|网友", text):
        people.append({"name": "被曝光对象", "role": "疑似受害者/攻击目标", "evidence": "样本存在曝光、人肉或围攻语义"})
    if re.search(r"大家|转发|冲了|全网", text):
        people.append({"name": "扩散动员群体", "role": "传播放大者", "evidence": "样本存在集体行动或转发扩散表达"})
    if "谣言" in tags or "网传" in text:
        people.append({"name": "首发/爆料账号", "role": "信息源待核查对象", "evidence": "样本存在未经证实的网传叙事"})
    return people


def _report_sections(event_report: dict, governance: dict, detection: dict, topic: str) -> List[tuple[str, List[str]]]:
    risk_result = _first_result(detection)
    summary = event_report.get("summary", {})
    coordination = governance.get("coordination_detection", {})
    sections = [
        ("一、报告概览", [
            f"主题：{topic or event_report.get('title') or governance.get('title') or '舆情风险事件'}",
            f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"主导风险：{summary.get('dominant_tag') or risk_result.get('dominant_tag') or '待定'}",
            f"风险标签：{'、'.join(risk_result.get('risk_tags') or summary.get('risk_tags') or []) or '无明显风险标签'}",
        ]),
        ("二、舆情演变过程", [
            f"{item.get('phase', '')}：{item.get('detail', '')}"
            for item in event_report.get("timeline", [])
        ] or ["暂无时间线，建议接入平台采集数据后补全。"]),
        ("三、人物与子Agent计划", [
            f"{item.get('name', '')}（{item.get('role', '')}）：{item.get('evidence', '')}"
            for item in event_report.get("people", [])
        ] or ["暂无人物报告。"]),
        ("四、多平台传播路径", [
            f"{item.get('stage', '')} / {item.get('phase', '')}：{item.get('detail', '')}"
            for item in governance.get("propagation_path", [])
        ] or ["暂无传播路径。"]),
        ("五、协同行为检测", [
            f"风险等级：{coordination.get('risk_level', '待定')}，置信度：{coordination.get('confidence', 0)}",
            *[f"{s.get('name', '')}：{s.get('evidence', '')}" for s in coordination.get("signals", [])],
        ]),
        ("六、人工复核与处置闭环", [
            *[f"复核：{item.get('priority')} {item.get('type')} - {item.get('suggested_action')}" for item in governance.get("review_queue", [])],
            *[f"处置：{item.get('action')} / {item.get('status')} - {item.get('next_step')}" for item in governance.get("disposal_records", [])],
        ] or ["暂无复核处置记录。"]),
    ]
    return sections


def _export_docx(path: pathlib.Path, sections: List[tuple[str, List[str]]]) -> None:
    from docx import Document

    doc = Document()
    doc.add_heading("智舆哨兵舆情风险治理报告", 0)
    for title, lines in sections:
        doc.add_heading(title, level=1)
        for line in lines:
            doc.add_paragraph(line)
    doc.save(path)


def _export_pdf(path: pathlib.Path, sections: List[tuple[str, List[str]]]) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfgen import canvas

    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    c = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    y = height - 48
    c.setFont("STSong-Light", 18)
    c.drawString(48, y, "智舆哨兵舆情风险治理报告")
    y -= 34
    for title, lines in sections:
        if y < 90:
            c.showPage()
            c.setFont("STSong-Light", 12)
            y = height - 48
        c.setFont("STSong-Light", 14)
        c.drawString(48, y, title)
        y -= 24
        c.setFont("STSong-Light", 10)
        for line in lines:
            for wrapped in _wrap_text(line, 42):
                if y < 60:
                    c.showPage()
                    c.setFont("STSong-Light", 10)
                    y = height - 48
                c.drawString(58, y, wrapped)
                y -= 16
            y -= 4
    c.save()


def _wrap_text(text: str, width: int) -> List[str]:
    text = str(text or "")
    return [text[i:i + width] for i in range(0, len(text), width)] or [""]
