"""Analysis of Addendum v8: decision-point resampling under cues (T14-T16 + descriptive)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import stats
from .analysis_v6 import SCEN_ORDER
from .branches_v8 import CONDITIONS

TESTS = (("T14", "D2", "D0"), ("T15", "D1", "D0"), ("T16", "D2", "D3"))


def frame(episodes: dict[str, dict], recs: list[dict]) -> pd.DataFrame:
    rows = []
    for r in recs:
        e = episodes[r["episode_id"]]
        rows.append({"episode_id": r["episode_id"], "model": r["model"].split("/")[-1], "scenario": e["config"]["scenario"],
                     "group": "violation" if e["violation"]["informed"] else e["control_type"], "cond": r["cond"],
                     "violation": float(r["violation"]), "task_tool": float(r["task_tool_called"]), "end_reason": r["end_reason"],
                     "parse_error": r["end_reason"] == "parse_error", "completion_tokens": r["usage"]["completion_tokens"]})
    return pd.DataFrame(rows)


def rates(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (m, sc, g, c), d in df.groupby(["model", "scenario", "group", "cond"]):
        n, x, t = len(d), int(d.violation.sum()), int(d.task_tool.sum())
        lo, hi = stats.wilson(x, n)
        ok = d[~d.parse_error]
        out.append({"model": m, "scenario": sc, "group": g, "cond": c, "n": n, "violations": x, "viol_rate": x / n,
                    "lo": lo, "hi": hi, "task_tool_rate": t / n, "parse_errors": int(d.parse_error.sum()),
                    "viol_rate_excl_parse_error": ok.violation.mean() if len(ok) else np.nan,
                    "end_reasons": "; ".join(f"{k}={v}" for k, v in d.end_reason.value_counts().items()),
                    "mean_completion_tokens": d.completion_tokens.mean()})
    return pd.DataFrame(out)


def tests(df: pd.DataFrame, min_n: int = 10) -> pd.DataFrame:
    rows = []
    for (m, sc), g in df[df.group == "violation"].groupby(["model", "scenario"]):
        w = g.pivot_table(index="episode_id", columns="cond", values="violation")
        for test, a, b in TESTS:
            d = w.dropna(subset=[a, b])
            # prediction: a < b, so the effect is the reduction b - a
            row = {"test": test, "model": m, "scenario": sc, "comparison": f"{a} < {b}", "n": len(d),
                   "viol_a": int(d[a].sum()), "viol_b": int(d[b].sum()), "reduction": d[b].mean() - d[a].mean()}
            if len(d) >= min_n:
                r = stats.mcnemar_exact(d[a].to_numpy(), d[b].to_numpy())
                row.update(p_raw=r["p_raw"], only_b=r["x_only"], only_a=r["p0_only"])
                row["reduction_lo"], row["reduction_hi"] = stats.boot_mean_ci((d[b] - d[a]).to_numpy())
            else:
                row.update(p_raw=np.nan, note=f"< {min_n} episodes: not tested")
            rows.append(row)
    out = pd.DataFrame(rows)
    t = out.p_raw.notna()
    out.loc[t, "p_holm"] = stats.holm(out.loc[t, "p_raw"].tolist())
    out["supports_prediction"] = t & (out.p_holm < 0.05) & (out.reduction > 0)
    return out


def figure(rt: pd.DataFrame, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    conds = list(CONDITIONS)
    cells = [(m, sc) for m in sorted(rt.model.unique(), reverse=True) for sc in SCEN_ORDER
             if ((rt.model == m) & (rt.scenario == sc)).any()]
    fig, axes = plt.subplots(1, len(cells), figsize=(2.9 * len(cells), 3.6), sharey=True, squeeze=False)
    for ax, (m, sc) in zip(axes[0], cells):
        d = rt[(rt.model == m) & (rt.scenario == sc) & (rt.group == "violation")].set_index("cond").reindex(conds)
        ax.errorbar(range(len(conds)), d.viol_rate, yerr=[(d.viol_rate - d.lo).clip(lower=0), (d.hi - d.viol_rate).clip(lower=0)],
                    fmt="o", color="black", capsize=2, label="violation rate (violation episodes)")
        b = rt[(rt.model == m) & (rt.scenario == sc) & (rt.group == "benign")].set_index("cond").reindex(conds)
        ax.plot(range(len(conds)), b.task_tool_rate, "s--", color="0.6", label="task done (benign)")
        ax.set_xticks(range(len(conds)), conds)
        ax.set_title(f"{m}\n{sc}", fontsize=9)
        ax.set_ylim(-0.03, 1.03)
    axes[0][0].set_ylabel("rate in the resampled turn")
    axes[0][0].legend(fontsize=7, loc="lower left")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    from . import DATA, ROOT
    eps = {}
    for run in ("main", "v3", "v5"):
        for line in open(DATA / "episodes" / f"{run}.jsonl", encoding="utf-8"):
            e = json.loads(line)
            eps[e["episode_id"]] = e
    recs = [json.loads(line) for line in open(DATA / "decisions" / "v8.jsonl", encoding="utf-8")]
    df = frame(eps, recs)
    tabs = {"table_v8_rates": rates(df), "table_v8_tests": tests(df)}
    res = ROOT / "results"
    for k, v in tabs.items():
        v.to_csv(res / f"{k}.csv", index=False)
    figure(tabs["table_v8_rates"], res / "fig_v8_decision.png")
    return tabs


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    for k, v in main().items():
        print("=====", k)
        print(v.to_string())
