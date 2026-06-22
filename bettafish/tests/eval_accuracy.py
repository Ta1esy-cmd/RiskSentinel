# -*- coding: utf-8 -*-
"""四引擎准确率评估（对标摘要痛点 2：漏报率/误报率）。

加载 tests/labeled_dataset.json 标注集，对每条样本跑 demo_agent.analyze_single_text
（纯规则路径，快速、可重复），按标签级计算 precision / recall / F1，并汇总：
- 各标签 P/R/F1（谣言/网络暴力/妄评妄议/隐私泄露）
- macro / micro 平均
- 总体漏报率 = ΣFN / (ΣTP+ΣFN)，误报率 = ΣFP / (ΣTP+ΣFP)，目标 < 15%
- 按 category 分组的命中率（验证 cyberbullying_slang / privacy_slang 等俚语专项）
- 错误样本明细（漏报 missed / 误报 extra）

用法：
    python tests/eval_accuracy.py
结果同时打印到控制台并写入 tests/eval_report.md。
"""
import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path

# Windows 控制台默认 GBK，print 中文会 UnicodeEncodeError，这里切到 utf-8。
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import os
# 允许 `python tests/eval_accuracy.py` 直接运行：把项目根（bettaFish_all）加入 sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from RiskDetectionEngine.demo_agent import analyze_single_text

LABELS = ["谣言", "网络暴力", "妄评妄议", "隐私泄露"]
DATASET = Path(__file__).parent / "labeled_dataset.json"
REPORT = Path(__file__).parent / "eval_report.md"


def load_dataset() -> list:
    return json.loads(DATASET.read_text(encoding="utf-8"))


def predict(text: str) -> dict:
    res = asyncio.run(analyze_single_text(text))
    rec = (res.get("results") or [{}])[0]
    return {
        "risk_tags": list(rec.get("risk_tags") or []),
        "verdict": rec.get("verdict"),
    }


def evaluate(samples, preds):
    stats = {l: {"TP": 0, "FP": 0, "FN": 0} for l in LABELS}
    per_sample = []
    for s, p in zip(samples, preds):
        exp, got = set(s["expected_tags"]), set(p["risk_tags"])
        for l in LABELS:
            if l in exp and l in got:
                stats[l]["TP"] += 1
            elif l not in exp and l in got:
                stats[l]["FP"] += 1
            elif l in exp and l not in got:
                stats[l]["FN"] += 1
        per_sample.append({
            "id": s["id"], "category": s["category"],
            "expected": sorted(exp), "predicted": sorted(got),
            "missed": sorted(exp - got), "extra": sorted(got - exp),
            "exact": exp == got,
        })
    return stats, per_sample


def prf(tp, fp, fn):
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    f = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f


def main():
    samples = load_dataset()
    print(f"加载标注集 {len(samples)} 条，开始评估（rule 路径）...\n")
    preds = []
    for i, s in enumerate(samples, 1):
        try:
            p = predict(s["text"])
        except Exception as e:
            p = {"risk_tags": [], "verdict": "error", "error": str(e)}
        preds.append(p)
        flag = "OK" if set(p["risk_tags"]) == set(s["expected_tags"]) else "MISS"
        print(f"[{i:2d}/{len(samples)}] {flag}  cat={s['category']:<22} exp={s['expected_tags']} got={p['risk_tags']}")

    stats, per_sample = evaluate(samples, preds)

    # 标签级 + macro
    rows = []
    macro_p = macro_r = macro_f = 0.0
    valid_labels = []  # 仅对有正样本(TP+FN>0)的标签算 macro，避免无正样本标签把均值拉到 0
    for l in LABELS:
        tp, fp, fn = stats[l]["TP"], stats[l]["FP"], stats[l]["FN"]
        p, r, f = prf(tp, fp, fn)
        rows.append((l, tp, fp, fn, p, r, f))
        if tp + fn > 0:
            macro_p += p; macro_r += r; macro_f += f
            valid_labels.append(l)
    n = len(valid_labels) if valid_labels else 1
    macro_p, macro_r, macro_f = macro_p / n, macro_r / n, macro_f / n

    # micro
    TP = sum(stats[l]["TP"] for l in LABELS)
    FP = sum(stats[l]["FP"] for l in LABELS)
    FN = sum(stats[l]["FN"] for l in LABELS)
    mi_p, mi_r, mi_f = prf(TP, FP, FN)
    miss_rate = FN / (TP + FN) if (TP + FN) else 0.0   # 漏报率 = 1 - recall
    false_rate = FP / (TP + FP) if (TP + FP) else 0.0  # 误报率 = 1 - precision

    # 按 category 命中率
    cat_total = defaultdict(int)
    cat_hit = defaultdict(int)
    for ps in per_sample:
        cat_total[ps["category"]] += 1
        if ps["exact"]:
            cat_hit[ps["category"]] += 1

    # 错误样本
    errors = [ps for ps in per_sample if not ps["exact"]]

    # ── 写 markdown 报告 ──
    lines = []
    lines.append("# 四引擎准确率评估报告\n")
    lines.append(f"- 样本数：{len(samples)}\n- 评估路径：demo_agent（纯规则）\n")
    lines.append("\n## 标签级 P/R/F1\n")
    lines.append("| 标签 | TP | FP | FN | Precision | Recall | F1 |")
    lines.append("|---|---|---|---|---|---|---|")
    for l, tp, fp, fn, p, r, f in rows:
        lines.append(f"| {l} | {tp} | {fp} | {fn} | {p:.3f} | {r:.3f} | {f:.3f} |")
    lines.append(f"| **macro avg** | — | — | — | **{macro_p:.3f}** | **{macro_r:.3f}** | **{macro_f:.3f}** |")
    lines.append(f"| **micro avg** | {TP} | {FP} | {FN} | **{mi_p:.3f}** | **{mi_r:.3f}** | **{mi_f:.3f}** |")
    lines.append("\n## 漏报 / 误报（对标痛点 2：< 15%）\n")
    lines.append(f"- **漏报率（miss rate）= {miss_rate*100:.1f}%**  (ΣFN/{TP+FN})")
    lines.append(f"- **误报率（false alarm）= {false_rate*100:.1f}%**  (ΣFP/{TP+FP})")
    verdict = "✅ 达标（均 < 15%）" if (miss_rate < 0.15 and false_rate < 0.15) else "⚠️ 未达标，需继续优化"
    lines.append(f"- 结论：{verdict}")
    lines.append("\n## 评估范围说明\n")
    no_pos = [l for l in LABELS if stats[l]["TP"] + stats[l]["FN"] == 0]
    if no_pos:
        lines.append(f"- **{', '.join(no_pos)}** 在本标注集中无正样本：涉政合规类内容受安全限制无法构造真实违规样本，"
                     "其 rule 层定位为红线拦截（compliance_rules），正向召回率需在 LLM 模式下另行评估。")
    lines.append(f"- macro 平均仅基于有正样本的 {len(valid_labels)} 个标签：{', '.join(valid_labels)}")
    lines.append("\n## 按 category 命中率（exact match）\n")
    lines.append("| category | 命中/总数 | 命中率 |")
    lines.append("|---|---|---|")
    for cat in sorted(cat_total):
        lines.append(f"| {cat} | {cat_hit[cat]}/{cat_total[cat]} | {cat_hit[cat]/cat_total[cat]*100:.0f}% |")
    lines.append("\n## 错误样本明细\n")
    if errors:
        lines.append("| id | category | 期望 | 检测 | 漏报 | 误报 |")
        lines.append("|---|---|---|---|---|---|")
        for ps in errors:
            lines.append(f"| {ps['id']} | {ps['category']} | {ps['expected']} | {ps['predicted']} | {ps['missed']} | {ps['extra']} |")
    else:
        lines.append("（无错误，全部 exact match）")

    REPORT.write_text("\n".join(lines), encoding="utf-8")

    print("\n========== 评估结果 ==========")
    print(f"漏报率 = {miss_rate*100:.1f}%   误报率 = {false_rate*100:.1f}%   (目标 < 15%)")
    print(f"macro F1 = {macro_f:.3f}   micro F1 = {mi_f:.3f}")
    print(f"标签级：")
    for l, tp, fp, fn, p, r, f in rows:
        print(f"  {l:<6} P={p:.3f} R={r:.3f} F1={f:.3f}  (TP{tp} FP{fp} FN{fn})")
    print(f"\ncategory 命中率：")
    for cat in sorted(cat_total):
        print(f"  {cat:<22} {cat_hit[cat]}/{cat_total[cat]}")
    print(f"\n错误样本 {len(errors)} 条。完整报告已写入 {REPORT}")


if __name__ == "__main__":
    main()
