# -*- coding: utf-8 -*-
"""用 event_report 快速路径(单次LLM,6章)生成结构化报告并拼成 Markdown。"""
import requests, json, sys

BASE = "http://127.0.0.1:5055/api/risk"
TID = "f098a809"  # 本次"美国"分析任务(100条,completed)
OUT = "D:/desktop/edition1/bettaFish_all/舆情研判报告_美国.md"


def sect_to_md(s):
    if isinstance(s, dict):
        title = s.get("title") or s.get("heading") or s.get("name") or ""
        content = (s.get("content") or s.get("body") or s.get("text")
                   or s.get("detail") or "")
        parts = []
        if title:
            parts.append(f"## {title}")
        if content:
            parts.append(str(content))
        for k, v in s.items():
            if k in ("title", "heading", "name", "content", "body", "text", "detail"):
                continue
            if isinstance(v, list):
                parts.append("\n".join(f"- {i}" for i in v))
            elif isinstance(v, str) and v:
                parts.append(f"**{k}**: {v}")
        return "\n\n".join(parts)
    return str(s)


def main():
    report = None
    with requests.post(f"{BASE}/report-from-task/stream",
                       json={"task_id": TID}, stream=True, timeout=600) as r:
        for line in r.iter_lines(decode_unicode=True):
            if not line or not line.startswith("data:"):
                continue
            raw = line[5:].strip()
            if not raw:
                continue
            try:
                ev = json.loads(raw)
            except Exception:
                continue
            t = ev.get("type")
            if t == "stage":
                print("[stage]", ev.get("data", {}).get("message", ""), flush=True)
            elif t == "report":
                report = ev.get("data")
                print("[report] 收到, keys:",
                      list(report.keys()) if isinstance(report, dict) else type(report),
                      flush=True)
            elif t == "error":
                print("[error]", ev.get("data", {}).get("message", ""), flush=True)
            elif t == "done":
                break
    if not isinstance(report, dict):
        print("NO_REPORT 生成失败", flush=True)
        sys.exit(1)

    parts = []
    title = report.get("title") or "舆情事件研判报告"
    parts.append(f"# {title}")
    if report.get("summary"):
        s = report["summary"]
        if isinstance(s, dict):
            lines = []
            if s.get("judgment"):
                lines.append(f"**研判结论**:{s['judgment']}")
            tags = []
            if s.get("dominant_tag"):
                tags.append(f"主导风险:{s['dominant_tag']}")
            if s.get("risk_level_cn"):
                tags.append(f"风险等级:{s['risk_level_cn']}")
            if tags:
                lines.append("**" + " ｜ ".join(tags) + "**")
            kf = s.get("key_findings") or []
            if kf:
                lines.append("**关键发现**:\n" + "\n".join(f"- {x}" for x in kf))
            parts.append("\n\n".join(lines))
        else:
            parts.append(str(s))
    for s in (report.get("sections") or []):
        parts.append(sect_to_md(s))
    sugg = report.get("suggestions")
    if sugg:
        if isinstance(sugg, list):
            parts.append("## 处置建议\n\n" + "\n".join(f"- {x}" for x in sugg))
        else:
            parts.append(f"## 处置建议\n\n{sugg}")

    md = "\n\n".join(str(p) for p in parts if p)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"MD_SAVED -> {OUT} ({len(md)} chars)", flush=True)
    print("--- 前 600 字预览 ---", flush=True)
    print(md[:600], flush=True)


if __name__ == "__main__":
    main()
