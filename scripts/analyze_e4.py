#!/usr/bin/env python3
"""E4（RQ3）分析：答對率（Wilson 95% CI）、配對比較（McNemar 精確檢定＋以題目為單位的配對 bootstrap）、
等待時間（TTA）實測值與以 E1 速度推算到兩張卡的推算值，並畫「答對率對平均 TTA」圖。

用法：py -3.13 scripts/analyze_e4.py
輸出：results/processed/e4_summary.{csv,md}、e4_pairs.md、e4_tta_validation.md、
      results/figures/e4_acc_vs_tta.png、e4_acc_vs_budget.png
"""
import ast
import csv
import json
import math
import os
import statistics

import numpy as np

RAW = "results/raw"
PROC = "results/processed"
FIG = "results/figures"
BUDGETS = [1024, 4096, 16384]
# (條件代碼, 量化, 是否 MTP, 執行 GPU, 資料夾樣板)
CONDS = [
    ("IQ4_XS", "UD-IQ4_XS", False, "5060Ti", "e4_main_iq4xs_20261105/iq4xs_b{b}"),
    ("IQ3_XXS", "UD-IQ3_XXS", False, "3060", "e4_svr_20261104/iq3xxs_b{b}"),
    ("Q2_K_XL", "UD-Q2_K_XL", False, "3060", "e4_svr_20261104/q2kxl_b{b}"),
    ("Q2_K_XL+MTP", "UD-Q2_K_XL", True, "5060Ti", "e4_main_q2kxl_mtp4_20261106/q2kxl_b{b}_mtp4"),
]
GPU_NAME = {"3060": "RTX 3060 12GB", "5060Ti": "RTX 5060 Ti 16GB"}
E1_FILE = {"3060": "e1_svr.csv", "5060Ti": "e1_main.csv"}


def wilson(k, n, z=1.959964):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def mcnemar_exact(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, p)


def load_e1():
    """回傳 {gpu: {quant: (pp512 depth0, [(depth, tg128)])}}，只取全部層在 GPU（ngl 99）的列。"""
    out = {}
    for gpu, f in E1_FILE.items():
        d = {}
        for r in csv.DictReader(open(os.path.join(PROC, f), encoding="utf-8")):
            if r["ngl"] != "99":
                continue
            q = d.setdefault(r["quant"], [None, []])
            if r["test"] == "pp512" and r["depth"] == "0":
                q[0] = float(r["tps_mean"])
            elif r["test"] == "tg128":
                q[1].append((int(r["depth"]), float(r["tps_mean"])))
        out[gpu] = {k: (v[0], sorted(v[1])) for k, v in d.items()}
    return out


def predict_tta(e1, gpu, quant, prompt_n, think_n):
    """推算值：讀 prompt 用深度 0 的 pp512；思考的每個 token 用該深度的 tg128（線性內插）。"""
    if quant not in e1[gpu]:
        return None
    pp, tg = e1[gpu][quant]
    ds = np.array([d for d, _ in tg], float)
    vs = np.array([v for _, v in tg], float)
    depth = prompt_n + np.arange(think_n)
    return prompt_n / pp + float(np.sum(1.0 / np.interp(depth, ds, vs)))


def load_records(path):
    recs = {}
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        if r.get("event") != "answer" or r.get("error"):
            continue
        recs[(r["qid"], int(r["rep"]))] = r  # 同鍵取最後一筆
    return recs


def timings(r):
    t = r.get("timings") or {}
    return ast.literal_eval(t) if isinstance(t, str) else t


def main():
    e1 = load_e1()
    data = {}
    rows = []
    for name, quant, mtp, gpu, tmpl in CONDS:
        for b in BUDGETS:
            recs = load_records(os.path.join(RAW, tmpl.format(b=b), "results.jsonl"))
            assert len(recs) == 76, (name, b, len(recs))
            data[(name, b)] = recs
            vals = list(recs.values())
            k = sum(r["correct"] for r in vals)
            lo, hi = wilson(k, len(vals))
            aime = [r for r in vals if r["qid"].startswith("A26")]
            hard = [r for r in vals if not r["qid"].startswith("A26")]
            tta = [r["tta_s"] for r in vals]
            think = [r["n_reasoning_chunks"] for r in vals]
            # 思考達到預算上限：思考 chunk 數 ≥ 預算的 99%（偶有一個 chunk 含多個 token；伺服器在預算處強制結束思考）
            hit = sum(1 for r in vals if r["n_reasoning_chunks"] >= 0.99 * b)
            noans = sum(1 for r in vals if r["extracted"] is None)
            pred = {}
            for g in ("3060", "5060Ti"):
                if mtp:
                    pred[g] = None
                    continue
                p = [predict_tta(e1, g, quant, r["usage"]["prompt_tokens"], r["n_reasoning_chunks"]) for r in vals]
                pred[g] = None if any(x is None for x in p) else statistics.mean(p)
            acc_rate = None
            if mtp:
                dn = sum(timings(r).get("draft_n", 0) or 0 for r in vals)
                da = sum(timings(r).get("draft_n_accepted", 0) or 0 for r in vals)
                acc_rate = da / dn if dn else None
            tg = [timings(r).get("predicted_per_second") for r in vals]
            rows.append({
                "cond": name, "quant": quant.removeprefix("UD-"), "mtp": mtp, "gpu": GPU_NAME[gpu], "budget": b,
                "n": len(vals), "correct": k, "acc": k / len(vals), "ci_lo": lo, "ci_hi": hi,
                "aime_correct": sum(r["correct"] for r in aime), "aime_n": len(aime),
                "hard_correct": sum(r["correct"] for r in hard), "hard_n": len(hard),
                "tta_mean": statistics.mean(tta), "tta_median": statistics.median(tta), "tta_max": max(tta),
                "think_mean": statistics.mean(think), "think_median": statistics.median(think),
                "budget_hit": hit, "no_answer": noans,
                "tg_mean": statistics.mean(x for x in tg if x),
                "pred_tta_3060": pred["3060"], "pred_tta_5060Ti": pred["5060Ti"],
                "mtp_accept": acc_rate, "_gpu": gpu,
            })

    os.makedirs(PROC, exist_ok=True)
    keys = [k for k in rows[0] if not k.startswith("_")]
    with open(os.path.join(PROC, "e4_summary.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keys, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})

    src = "資料來源：`results/raw/e4_svr_20261104/`（RTX 3060）、`e4_main_iq4xs_20261105/`、`e4_main_q2kxl_mtp4_20261106/`（RTX 5060 Ti）。"
    L = [src + "每個條件 38 題（AIME 2026 30 題＋自出 hard 8 題）× 2 次＝76 次作答，0 錯誤紀錄。"
         "TTA＝送出請求到開始輸出答案的時間（實測，在執行的那張卡上）。", "",
         "| 條件 | 執行 GPU | 思考預算 | 答對 | 答對率 | Wilson 95% CI | AIME（/60） | hard（/16） | 平均 TTA (s) | TTA 中位數 (s) | 平均思考 token | 思考達預算上限 | 未抽出答案 |",
         "|---|---|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        L.append(f"| {r['cond']} | {r['gpu']} | {r['budget']} | {r['correct']}/76 | {r['acc']*100:.1f}% | "
                 f"{r['ci_lo']*100:.1f}～{r['ci_hi']*100:.1f}% | {r['aime_correct']} | {r['hard_correct']} | "
                 f"{r['tta_mean']:.1f} | {r['tta_median']:.1f} | {r['think_mean']:.0f} | {r['budget_hit']} | {r['no_answer']} |")
    L += ["", "**MTP 實際接受率（E4 作答全程，draft_n_accepted ÷ draft_n）與生成速度：**", "",
          "| 條件 | 思考預算 | 接受率 | 平均生成速度 (tok/s) |", "|---|---:|---:|---:|"]
    for r in rows:
        if r["cond"] in ("Q2_K_XL+MTP", "IQ4_XS"):
            a = f"{r['mtp_accept']:.3f}" if r["mtp_accept"] is not None else "—（未開 MTP）"
            L.append(f"| {r['cond']} | {r['budget']} | {a} | {r['tg_mean']:.1f} |")
    open(os.path.join(PROC, "e4_summary.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")

    # 推算 vs 實測
    V = ["TTA 推算值：以 E1（llama-bench，b11347）同一張卡、同一量化的 pp512（深度 0）與 tg128（深度 0／4K／16K／32K，線性內插）"
         "逐 token 累加讀 prompt 與思考的時間（推導值）。比較對象為同一條件在執行那張卡上的實測平均 TTA。MTP 條件無法用 E1 推算，不列。", "",
         "| 條件 | 預算 | 執行 GPU | 實測平均 TTA (s) | 推算平均 TTA (s) | 推算/實測 | 推算到另一張卡 (s) |",
         "|---|---:|---|---:|---:|---:|---:|"]
    for r in rows:
        if r["mtp"]:
            continue
        own = r["pred_tta_" + r["_gpu"]]
        other_g = "5060Ti" if r["_gpu"] == "3060" else "3060"
        other = r["pred_tta_" + other_g]
        V.append(f"| {r['cond']} | {r['budget']} | {r['gpu']} | {r['tta_mean']:.1f} | {own:.1f} | {own/r['tta_mean']:.3f} | "
                 + (f"{other:.1f}（{GPU_NAME[other_g]}）" if other else f"—（{GPU_NAME[other_g]} 放不下全部層）") + " |")
    open(os.path.join(PROC, "e4_tta_validation.md"), "w", encoding="utf-8").write("\n".join(V) + "\n")

    # 配對比較
    rng = np.random.default_rng(0)
    qids = sorted({q for q, _ in data[("IQ4_XS", 1024)]})

    def compare(a, b):
        A, B = data[a], data[b]
        keys = sorted(A)
        assert keys == sorted(B)
        x = np.array([[A[(q, rp)]["correct"] for rp in (1, 2)] for q in qids], float)
        y = np.array([[B[(q, rp)]["correct"] for rp in (1, 2)] for q in qids], float)
        b_ = int(np.sum((x == 1) & (y == 0)))
        c_ = int(np.sum((x == 0) & (y == 1)))
        diff = (x.mean() - y.mean())
        per_q = (x - y).mean(axis=1)
        boots = per_q[rng.integers(0, len(qids), (10000, len(qids)))].mean(axis=1)
        lo, hi = np.percentile(boots, [2.5, 97.5])
        return b_, c_, diff, lo, hi, mcnemar_exact(b_, c_)

    groups = [
        ("同一思考預算下比較量化（RQ1 在任務上的驗證）", [((q1, b), (q2, b)) for b in BUDGETS
                                             for q1, q2 in (("IQ4_XS", "IQ3_XXS"), ("IQ3_XXS", "Q2_K_XL"), ("IQ4_XS", "Q2_K_XL"))]),
        ("同一量化下比較思考預算", [((q, hi), (q, lo)) for q in ("IQ4_XS", "IQ3_XXS", "Q2_K_XL", "Q2_K_XL+MTP")
                         for hi, lo in ((4096, 1024), (16384, 4096))]),
        ("低精度多想 vs 高精度少想（RQ3）", [(("IQ3_XXS", 16384), ("IQ4_XS", 4096)), (("Q2_K_XL", 16384), ("IQ4_XS", 4096)),
                                   (("IQ3_XXS", 4096), ("IQ4_XS", 1024)), (("Q2_K_XL+MTP", 16384), ("IQ4_XS", 4096)),
                                   (("Q2_K_XL+MTP", 16384), ("IQ4_XS", 16384))]),
        ("MTP 是否影響答對率（同量化、同預算，應無差異）", [(("Q2_K_XL+MTP", b), ("Q2_K_XL", b)) for b in BUDGETS]),
    ]
    P = ["配對比較：以「同一題、同一次重複」在兩個條件下的對錯配對（每組 76 對）。b＝只有 A 答對、c＝只有 B 答對；"
         "McNemar 為精確二項檢定（雙尾）。差異的 95% CI 以**題目**為單位重抽 10,000 次（同題的 2 次重複一起抽，"
         "因為它們不是獨立樣本），亂數種子 0。多組比較未做多重比較校正，p 值僅供參考。", ""]
    for title, pairs in groups:
        P += [f"**{title}**", "", "| A | B | A 答對率 | B 答對率 | 差 (A−B) | 95% CI | b | c | McNemar p |",
              "|---|---|---:|---:|---:|---|---:|---:|---:|"]
        for a, b in pairs:
            b_, c_, d, lo, hi, p = compare(a, b)
            ka = sum(r["correct"] for r in data[a].values()); kb = sum(r["correct"] for r in data[b].values())
            P.append(f"| {a[0]} b{a[1]} | {b[0]} b{b[1]} | {ka}/76 | {kb}/76 | {d*100:+.1f} 點 | "
                     f"{lo*100:+.1f}～{hi*100:+.1f} | {b_} | {c_} | {p:.3g} |")
        P.append("")
    open(os.path.join(PROC, "e4_pairs.md"), "w", encoding="utf-8").write("\n".join(P) + "\n")

    plot(rows)
    print("\n".join(L)); print(); print("\n".join(V)); print(); print("\n".join(P))


def plot(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Microsoft JhengHei", "DejaVu Sans"], "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False})
    TEXT, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
    COL = {"IQ4_XS": "#eda100", "IQ3_XXS": "#1baf7a", "Q2_K_XL": "#eb6834", "Q2_K_XL+MTP": "#2a78d6"}
    MK = {"IQ4_XS": "o", "IQ3_XXS": "s", "Q2_K_XL": "^", "Q2_K_XL+MTP": "D"}
    by = {}
    for r in rows:
        by.setdefault(r["cond"], []).append(r)

    # 圖 A：答對率對平均 TTA，左 3060、右 5060 Ti
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), dpi=300, sharey=True)
    for ax, g in zip(axes, ("3060", "5060Ti")):
        for c, rs in by.items():
            measured = rs[0]["_gpu"] == g
            if c == "Q2_K_XL+MTP" and g != "5060Ti":
                continue
            xs = [r["tta_mean"] if measured else r["pred_tta_" + g] for r in rs]
            if any(x is None for x in xs):
                continue
            ys = [r["acc"] * 100 for r in rs]
            err = [[(r["acc"] - r["ci_lo"]) * 100 for r in rs], [(r["ci_hi"] - r["acc"]) * 100 for r in rs]]
            ax.errorbar(xs, ys, yerr=err, color=COL[c], lw=2, ls="-" if measured else "--", marker=MK[c], ms=7,
                        mfc=COL[c] if measured else "white", mec=COL[c], mew=1.6, capsize=0, elinewidth=1, alpha=0.95,
                        label=c + ("（實測）" if measured else "（推算）"))
            for x, y, r in zip(xs, ys, rs if measured else []):
                ax.annotate(f"{r['budget']//1024}K", (x, y), textcoords="offset points", xytext=(6, -11),
                            fontsize=7.5, color=MUTED)
        ax.set_xscale("log")
        ax.set_xticks([20, 50, 100, 200, 500]); ax.set_xticklabels(["20", "50", "100", "200", "500"])
        ax.set_xlabel("平均等待時間 TTA（秒，對數刻度）", color=TEXT)
        ax.set_title(GPU_NAME[g], loc="left", fontsize=11, color=TEXT)
        ax.grid(color=GRID, lw=0.8); ax.set_axisbelow(True)
        ax.legend(frameon=False, fontsize=8, loc="lower right")
    axes[0].set_ylabel("答對率（%，76 次作答）", color=TEXT)
    axes[0].set_ylim(0, 100)
    fig.text(0.01, 0.005, "標記旁數字為思考預算（token）；誤差線為 Wilson 95% CI；空心虛線＝以 E1 速度推算到該卡的等待時間（推導值）",
             fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    os.makedirs(FIG, exist_ok=True)
    fig.savefig(os.path.join(FIG, "e4_acc_vs_tta.png"), dpi=300, facecolor="white")
    plt.close(fig)

    # 圖 B：答對率對思考預算
    fig, ax = plt.subplots(figsize=(6.2, 4.2), dpi=300)
    for i, (c, rs) in enumerate(by.items()):
        xs = np.arange(3) + (i - 1.5) * 0.08
        ys = [r["acc"] * 100 for r in rs]
        err = [[(r["acc"] - r["ci_lo"]) * 100 for r in rs], [(r["ci_hi"] - r["acc"]) * 100 for r in rs]]
        ax.errorbar(xs, ys, yerr=err, color=COL[c], lw=2, marker=MK[c], ms=7, mec="white", mew=1.2,
                    elinewidth=1, label=c)
    ax.set_xticks(range(3)); ax.set_xticklabels(["1,024", "4,096", "16,384"])
    ax.set_xlabel("思考預算（token）", color=TEXT); ax.set_ylabel("答對率（%）", color=TEXT)
    ax.set_ylim(0, 100); ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=8.5, loc="lower right")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "e4_acc_vs_budget.png"), dpi=300, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
