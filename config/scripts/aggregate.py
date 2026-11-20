#!/usr/bin/env python3
"""Aggregate YCSB results: raw CSV, mean + 95% CI (t, n=10), 3 vs 5 impact, figures."""

import re, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb

RES = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
OUT = RES / "analysis"
OUT.mkdir(exist_ok=True)
DBS = ["redis", "mongodb", "cassandra"]
COL = {"redis": "#D82C20", "mongodb": "#13AA52", "cassandra": "#1287B1"}
WLS = ["a", "b", "c", "d", "e", "x"]
KEEP = {"OVERALL", "READ", "UPDATE", "INSERT", "SCAN"}
METRICS = {
    "Operations": "operations",
    "AverageLatency(us)": "avg",
    "MinLatency(us)": "min",
    "MaxLatency(us)": "max",
    "50thPercentileLatency(us)": "p50",
    "95thPercentileLatency(us)": "p95",
    "99thPercentileLatency(us)": "p99",
}


def parse(path):
    out = {}
    for line in path.read_text().splitlines():
        parts = [p.strip() for p in line.split(",", 2)]
        if len(parts) != 3 or not parts[0].startswith("["):
            continue
        sec, key, val = parts[0].strip("[]"), parts[1], parts[2]
        if sec not in KEEP:
            continue
        d = out.setdefault(sec, {"errors": 0})
        try:
            v = float(val)
        except ValueError:
            continue
        if sec == "OVERALL":
            if key.startswith("RunTime"):
                d["runtime_ms"] = v
            elif key.startswith("Throughput"):
                d["throughput"] = v
        elif key in METRICS:
            d[METRICS[key]] = v
        elif key.startswith("Return=") and key != "Return=OK":
            d["errors"] += v
    return out


rows = []
for d in sorted(RES.iterdir()):
    m = re.fullmatch(r"(redis|mongodb|cassandra)-(\d+)", d.name)
    if not (m and d.is_dir()):
        continue
    db, n = m.group(1), int(m.group(2))
    for f in sorted(d.glob("*_workload*_r*.txt")):
        fm = re.fullmatch(r"(run|load)_workload([a-z])_r(\d+)\.txt", f.name)
        if not fm:
            continue
        phase, wl, rep = fm.group(1), fm.group(2), int(fm.group(3))
        for sec, vals in parse(f).items():
            rows.append(dict(db=db, n=n, phase=phase, wl=wl, rep=rep, op=sec, **vals))

raw = pd.DataFrame(rows)
raw.to_csv(OUT / "raw_results.csv", index=False)
run = raw[raw.phase == "run"]

print("== Completeness: run files per db/n/workload (target 10) ==")
print(
    run[run.op == "OVERALL"]
    .groupby(["db", "n", "wl"])
    .size()
    .unstack("wl")
    .fillna(0)
    .astype(int)
)
print("\nTotal failed operations:", int(run.errors.sum()))

long = run.melt(
    id_vars=["db", "n", "wl", "rep", "op"],
    value_vars=["throughput", "avg", "p95", "p99"],
    var_name="metric",
    value_name="value",
).dropna(subset=["value"])
keys = ["db", "n", "wl", "op", "metric"]
summary = (
    long[long.rep != 1]
    .groupby(keys)["value"]
    .agg(k="count", mean="mean", sd="std")
    .reset_index()
)
summary["ci95"] = stats.t.ppf(0.975, summary.k - 1) * summary.sd / np.sqrt(summary.k)
summary.to_csv(OUT / "summary.csv", index=False)

# 3 vs 5 nodes
p = summary.pivot_table(
    index=["db", "wl", "op", "metric"], columns="n", values=["mean", "ci95"]
)
if 3 in p["mean"].columns and 5 in p["mean"].columns:
    imp = pd.DataFrame({"mean3": p[("mean", 3)], "mean5": p[("mean", 5)]})
    imp["change_pct"] = (imp.mean5 - imp.mean3) / imp.mean3 * 100
    imp["significant"] = (imp.mean5 - imp.mean3).abs() > (
        p[("ci95", 3)] + p[("ci95", 5)]
    )
    imp.reset_index().to_csv(OUT / "replication_impact.csv", index=False)

# JVM warm-up check: is rep 1 an outlier?
print("\n== Rep 1 throughput deviating >20% from the mean of reps 2-10 ==")
thr = run[run.op == "OVERALL"]
flag = False
for key, g in thr.groupby(["db", "n", "wl"]):
    r1, rest = g[g.rep == 1].throughput, g[g.rep != 1].throughput
    if len(r1) and len(rest) and abs(r1.iloc[0] / rest.mean() - 1) > 0.2:
        print(key, f"r01={r1.iloc[0]:.0f} vs mean(rest)={rest.mean():.0f}")
        flag = True
if not flag:
    print("none")


def shade(c, light):
    r = np.array(to_rgb(c))
    return tuple(r + (1 - r) * 0.55) if light else tuple(r)


combos = [(db, n) for db in DBS for n in (3, 5)]
w = 0.8 / len(combos)


def grouped(ax, groups, metric, label_fn):
    t = summary[summary.metric == metric]
    for i, (db, n) in enumerate(combos):
        vals, errs = [], []
        for wl, op in groups:
            s = t[(t.db == db) & (t.n == n) & (t.wl == wl) & (t.op == op)]
            vals.append(s["mean"].iloc[0] if len(s) else np.nan)
            errs.append(s["ci95"].iloc[0] if len(s) else np.nan)
        ax.bar(
            np.arange(len(groups)) + i * w,
            vals,
            w,
            yerr=errs,
            capsize=2,
            color=shade(COL[db], n == 3),
            edgecolor="black",
            linewidth=0.3,
            label=f"{db} {n} nodes",
        )
    ax.set_xticks(np.arange(len(groups)) + w * (len(combos) - 1) / 2)
    ax.set_xticklabels([label_fn(g) for g in groups])
    ax.set_yscale("log")


fig, ax = plt.subplots(figsize=(9, 4))
grouped(ax, [(wl, "OVERALL") for wl in WLS], "throughput", lambda g: g[0].upper())
ax.set_ylabel("Throughput (ops/s, log)")
ax.set_xlabel("Workload")
ax.legend(ncol=3, fontsize=7)
fig.tight_layout()
fig.savefig(OUT / "throughput.pdf")
plt.close(fig)

PAIRS = [
    ("a", "READ"),
    ("a", "UPDATE"),
    ("c", "READ"),
    ("d", "INSERT"),
    ("e", "SCAN"),
    ("x", "READ"),
    ("x", "UPDATE"),
    ("x", "SCAN"),
]
fig, ax = plt.subplots(figsize=(9, 4))
grouped(ax, PAIRS, "avg", lambda g: f"{g[0].upper()} {g[1]}")
ax.set_ylabel("Average latency (us, log)")
ax.legend(ncol=3, fontsize=7)
fig.tight_layout()
fig.savefig(OUT / "latency.pdf")
plt.close(fig)

print("\nWritten to", OUT)
