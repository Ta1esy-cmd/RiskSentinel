# -*- coding: utf-8 -*-
"""只触发深度报告（复用已有 task 的 results），追踪章节进度，抓 html+md 存盘。
验证：卡死章 240s 超时→占位继续→报告跑完→md 落盘。"""
import requests, json, time

BASE = "http://127.0.0.1:5055/api/risk"
TID = "f098a809"  # 昨天分析的"美国"任务（100 条 results 已入库）
OUT = "D:/desktop/edition1/bettaFish_all/深度研判报告_美国.md"

md = ""
html = ""
last_chapter_log = 0.0
t0 = time.time()
try:
    with requests.post(f"{BASE}/deep-report/stream",
                       json={"task_id": TID}, stream=True, timeout=3600) as r:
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
            et = ev.get("type")
            dd = ev.get("data", {}) or {}
            if et == "stage":
                print(f"[{time.time()-t0:6.0f}s] stage: {dd.get('message','')}", flush=True)
            elif et == "report_engine":
                msg = dd.get("message") or dd.get("stage") or ""
                # 只打印章节完成 / 占位 / 重试 等关键进度，过滤海量 chapter_chunk
                if ("已完成" in str(msg) or "占位" in str(msg)
                        or "retrying" in str(msg) or "placeholder" in str(msg)
                        or "超时" in str(msg)):
                    print(f"[{time.time()-t0:6.0f}s] [RE] {msg}", flush=True)
            elif et == "html_ready":
                html = dd.get("html", "")
                md = dd.get("md", "")
                print(f"[{time.time()-t0:6.0f}s] html_ready html={len(html)} md={len(md)}", flush=True)
            elif et == "error":
                print(f"[{time.time()-t0:6.0f}s] ERROR: {dd.get('message','')}", flush=True)
            elif et == "done":
                print(f"[{time.time()-t0:6.0f}s] DONE", flush=True)
                break
except Exception as e:
    print(f"EXC: {e}", flush=True)

print(f"=== 总耗时 {time.time()-t0:.0f}s html={len(html)} md={len(md)} ===", flush=True)
if md:
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(md)
    print(f"MD_SAVED -> {OUT} ({len(md)} chars)", flush=True)
elif html:
    with open(OUT + ".html", "w", encoding="utf-8") as f:
        f.write(html)
    print(f"HTML_SAVED (md 空, 走 html) -> {OUT}.html ({len(html)} chars)", flush=True)
else:
    print("BOTH_EMPTY 报告未产出", flush=True)
