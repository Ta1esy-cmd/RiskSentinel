# -*- coding: utf-8 -*-
"""性能实测:触发分析(计时)→ 触发深度报告 → 抓 MD 存文件。
后台运行,stdout 实时 flush。"""
import requests, time, json, sys

BASE = "http://127.0.0.1:5055/api/risk"
OUT = "D:/desktop/edition1/bettaFish_all/深度研判报告_姜萍.md"


def status_list():
    d = requests.get(f"{BASE}/status", timeout=15).json()
    return d.get("data") or []


def main():
    # ---------- 1. 触发分析 ----------
    before = {t["task_id"] for t in status_list() if isinstance(t, dict)}
    ta = time.time()
    r = requests.post(f"{BASE}/analyze",
                      json={"topic": "姜萍", "max_items": 50, "include_comments": True},
                      timeout=30)
    print("analyze resp:", r.status_code, r.text[:120], flush=True)
    try:
        _j = r.json()
    except Exception:
        _j = {}
    if r.status_code != 200 or _j.get("code") != 200:
        print("ANALYZE_TRIGGER_FAILED, 退出", flush=True)
        sys.exit(1)

    tid = None
    for _ in range(90):  # 最多 ~12 分钟
        time.sleep(8)
        cur = None
        for t in status_list():
            if isinstance(t, dict) and t.get("task_id") not in before:
                cur = t
                break
        if not cur:
            print(f"[analyze {time.time()-ta:6.1f}s] 新任务尚未出现，等待...", flush=True)
            continue
        if cur:
            st = cur.get("status")
            pi = cur.get("processed_items")
            ti = cur.get("total_items")
            print(f"[analyze {time.time()-ta:6.1f}s] {cur.get('task_id')} {st} "
                  f"{pi}/{ti} risk={cur.get('risk_level')}", flush=True)
            if st == "completed" and (pi or 0) > 0:
                tid = cur.get("task_id")
                print(f"=== ANALYZE DONE {time.time()-ta:.1f}s ===", flush=True)
                print(json.dumps({k: cur.get(k) for k in
                                  ['task_id', 'total_items', 'risk_level',
                                   'risk_level_cn', 'decision_rule']},
                                 ensure_ascii=False), flush=True)
                break
    if not tid:
        print("ANALYZE_TIMEOUT_OR_FAIL", flush=True)
        sys.exit(1)

    # ---------- 2. 触发深度报告 + 抓 md ----------
    tr = time.time()
    print(f"\n--- 触发深度报告 task={tid} ---", flush=True)
    md = ""
    html = ""
    try:
        with requests.post(f"{BASE}/deep-report/stream",
                           json={"task_id": tid}, stream=True, timeout=3600) as resp:
            for line in resp.iter_lines(decode_unicode=True):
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
                if et == "stage":
                    print(f"[report {time.time()-tr:6.1f}s] "
                          f"{ev.get('data', {}).get('message', '')}", flush=True)
                elif et == "report_engine":
                    dd = ev.get('data', {})
                    print(f"[report {time.time()-tr:6.1f}s] [RE] "
                          f"{dd.get('message') or dd.get('stage') or ''}", flush=True)
                elif et == "html_ready":
                    html = ev.get('data', {}).get('html', '')
                    md = ev.get('data', {}).get('md', '')
                    print(f"[report {time.time()-tr:6.1f}s] html_ready "
                          f"html_len={len(html)} md_len={len(md)}", flush=True)
                elif et == "error":
                    print(f"[report {time.time()-tr:6.1f}s] ERROR "
                          f"{ev.get('data', {}).get('message', '')}", flush=True)
                elif et == "done":
                    break
    except Exception as e:
        print("report exc:", e, flush=True)

    print(f"=== REPORT DONE {time.time()-tr:.1f}s "
          f"html={len(html)} md={len(md)} ===", flush=True)

    # ---------- 3. 存 md ----------
    if not md:
        # 端点 md 为空时，从最新 ir 兜底渲染（MarkdownRenderer，质量优于 HTML strip）
        try:
            import glob as _glob, os as _os
            from ReportEngine.renderers import MarkdownRenderer
            cands = sorted(_glob.glob("final_reports/ir/*.json"),
                           key=_os.path.getmtime, reverse=True)
            if cands:
                with open(cands[0], encoding="utf-8") as f:
                    doc_ir = json.load(f)
                md = MarkdownRenderer().render(doc_ir, ir_file_path=cands[0]) or ""
                print(f"MD 从 ir 兜底渲染: {len(md)} 字 ({cands[0]})", flush=True)
        except Exception as e:
            print("ir 兜底渲染失败:", e, flush=True)

    if md:
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(md)
        print(f"MD_SAVED -> {OUT} ({len(md)} chars)", flush=True)
    else:
        print("MD_EMPTY (md_renderer 未产出, 检查服务日志)", flush=True)
        if html:
            with open(OUT + ".html", "w", encoding="utf-8") as f:
                f.write(html)
            print(f"HTML_SAVED -> {OUT}.html ({len(html)} chars)", flush=True)


if __name__ == "__main__":
    main()
