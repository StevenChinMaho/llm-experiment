#!/usr/bin/env python3
"""E5（RQ4）分析：同一批 14 題（e5_questions T1–T12＋E8、H7）× 2 次，無工具 vs 有計算工具。

用法：py -3.13 scripts/analyze_e5.py
輸出：results/processed/e5_summary.md、e5_per_question.csv、results/figures/e5_grid.png
"""
import ast
import csv
import json
import math
import os
import statistics

RAW = "results/raw/e5_svr_20261106"
ARMS = ("notool", "tool")
ARM_NAME = {"notool": "無工具", "tool": "有計算工具"}


def wilson(k, n, z=1.959964):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def mcnemar_exact(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(math.comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def load(arm):
    recs = {}
    for line in open(os.path.join(RAW, f"iq3xxs_b4096_{arm}", "results.jsonl"), encoding="utf-8"):
        r = json.loads(line)
        if r.get("event") == "answer" and not r.get("error"):
            recs[(r["qid"], int(r["rep"]))] = r
    return recs


def calls(r):
    t = r.get("tool_calls") or []
    return ast.literal_eval(t) if isinstance(t, str) else t


def main():
    D = {a: load(a) for a in ARMS}
    assert sorted(D["notool"]) == sorted(D["tool"]) and len(D["tool"]) == 28
    order = [f"T{i}" for i in range(1, 13)] + ["E8", "H7"]
    cats = {q["id"]: q["category"] for q in json.load(open("eval/e5_questions.json", encoding="utf-8"))["questions"]}
    cats.update({"E8": "單位換算", "H7": "無線網路"})

    L = ["資料來源：`results/raw/e5_svr_20261106/`（RTX 3060、IQ3_XXS、思考預算 4,096、context 32,768、b11347）。"
         "14 題 × 2 次＝28 次作答；有工具組可呼叫 calculator（AST 精確計算，不用 eval）。TTA＝到開始輸出最終答案的時間（含工具往返）。", "",
         "| 組別 | 答對 | 答對率 | Wilson 95% CI | 平均 TTA (s) | TTA 中位數 (s) | 平均思考 token | 思考達預算上限 | 平均工具呼叫次數 |",
         "|---|---:|---:|---|---:|---:|---:|---:|---:|"]
    for a in ARMS:
        v = list(D[a].values())
        k = sum(r["correct"] for r in v)
        lo, hi = wilson(k, len(v))
        tta = [r["tta_s"] for r in v]
        think = [r["n_reasoning_chunks"] for r in v]
        hit = sum(1 for r in v if r["n_reasoning_chunks"] >= 0.99 * 4096)
        nc = statistics.mean(len(calls(r)) for r in v) if a == "tool" else 0
        L.append(f"| {ARM_NAME[a]} | {k}/28 | {k/28*100:.1f}% | {lo*100:.1f}～{hi*100:.1f}% | {statistics.mean(tta):.1f} | "
                 f"{statistics.median(tta):.1f} | {statistics.mean(think):.0f} | {hit} | {nc:.2f} |")
    b = sum(1 for k in D["tool"] if D["tool"][k]["correct"] and not D["notool"][k]["correct"])
    c = sum(1 for k in D["tool"] if not D["tool"][k]["correct"] and D["notool"][k]["correct"])
    qb = sum(1 for q in order if sum(D["tool"][(q, r)]["correct"] for r in (1, 2)) > sum(D["notool"][(q, r)]["correct"] for r in (1, 2)))
    qc = sum(1 for q in order if sum(D["tool"][(q, r)]["correct"] for r in (1, 2)) < sum(D["notool"][(q, r)]["correct"] for r in (1, 2)))
    sign_p = 1.0 if qb + qc == 0 else min(1.0, 2 * sum(math.comb(qb + qc, i) for i in range(min(qb, qc) + 1)) / 2 ** (qb + qc))
    wrong = [r for r in D["notool"].values() if not r["correct"]]
    L += ["", f"配對（同題同次重複，28 對）：只有工具組答對 {b} 次、只有無工具組答對 {c} 次，McNemar 精確檢定 p = {mcnemar_exact(b, c):.3g}。"
          f"以題目為單位（同題 2 次合計比較，避免把重複當成獨立樣本）：工具組較好 {qb} 題、較差 {qc} 題，符號檢定 p = {sign_p:.3g}。",
          f"無工具組答錯的 {len(wrong)} 次中，思考達到預算上限的有 {sum(1 for r in wrong if r['n_reasoning_chunks'] >= 0.99 * 4096)} 次。", "",
          "**逐題結果**（✓／✗ 為第 1、2 次重複）：", "",
          "| 題號 | 類型 | 標準答案 | 無工具 | 有工具 | 無工具平均 TTA (s) | 有工具平均 TTA (s) | 工具呼叫次數 | 無工具答錯時的答案 |",
          "|---|---|---:|---|---|---:|---:|---:|---|"]
    rows = []
    for q in order:
        n = [D["notool"][(q, r)] for r in (1, 2)]
        t = [D["tool"][(q, r)] for r in (1, 2)]
        mark = lambda rs: "".join("✓" if r["correct"] else "✗" for r in rs)
        bad = "、".join(str(r["extracted"]) for r in n if not r["correct"]) or "—"
        L.append(f"| {q} | {cats[q]} | {n[0]['gold']} | {mark(n)} | {mark(t)} | {statistics.mean(r['tta_s'] for r in n):.1f} | "
                 f"{statistics.mean(r['tta_s'] for r in t):.1f} | {'、'.join(str(len(calls(r))) for r in t)} | {bad} |")
        for a, rs in (("notool", n), ("tool", t)):
            for r in rs:
                rows.append({"qid": q, "category": cats[q], "arm": a, "rep": r["rep"], "gold": r["gold"], "extracted": r["extracted"],
                             "correct": r["correct"], "tta_s": round(r["tta_s"], 2), "think_tokens": r["n_reasoning_chunks"],
                             "finish_reason": r["finish_reason"], "tool_calls": len(calls(r)) if a == "tool" else 0})
    os.makedirs("results/processed", exist_ok=True)
    open("results/processed/e5_summary.md", "w", encoding="utf-8").write("\n".join(L) + "\n")
    with open("results/processed/e5_per_question.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader(); w.writerows(rows)
    plot(D, order, cats)
    print("\n".join(L))


def plot(D, order, cats):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Microsoft JhengHei", "DejaVu Sans"], "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False})
    TEXT, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
    OK, BAD = "#2a78d6", "#eb6834"
    fig, ax = plt.subplots(figsize=(10, 3.6), dpi=300)
    for xi, q in enumerate(order):
        for yi, (a, rp) in enumerate([("tool", 2), ("tool", 1), ("notool", 2), ("notool", 1)]):
            r = D[a][(q, rp)]
            ok = r["correct"]
            ax.scatter(xi, yi, s=230, marker="o" if ok else "X", color=OK if ok else BAD, edgecolors="white", linewidths=1.2, zorder=3)
            ax.text(xi, yi - 0.38, f"{r['tta_s']:.0f}s", ha="center", va="top", fontsize=6.5, color=MUTED)
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels([f"{q}\n{cats[q]}" for q in order], fontsize=7.5)
    ax.set_yticks(range(4)); ax.set_yticklabels(["有工具 第 2 次", "有工具 第 1 次", "無工具 第 2 次", "無工具 第 1 次"], fontsize=8.5)
    ax.set_ylim(-0.8, 3.5); ax.set_xlim(-0.6, len(order) - 0.4)
    ax.axhline(1.5, color=GRID, lw=1)
    for s in ("left", "bottom"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=0)
    ax.scatter([], [], s=80, marker="o", color=OK, label="答對"); ax.scatter([], [], s=80, marker="X", color=BAD, label="答錯")
    ax.legend(frameon=False, fontsize=8.5, loc="upper right", bbox_to_anchor=(1.0, 1.16), ncol=2)
    ax.set_title("無工具 20/28 → 有計算工具 28/28（IQ3_XXS、RTX 3060、思考預算 4,096；數字為 TTA）", loc="left", fontsize=10, color=TEXT)
    fig.tight_layout()
    fig.savefig("results/figures/e5_grid.png", dpi=300, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
