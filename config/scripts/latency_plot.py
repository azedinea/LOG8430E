import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import stats

OUT = "results/analysis"
NODES = 3
SHOW_P50 = True
DIV = 1000.0  # YCSB reports microseconds; 1000 -> ms. Set to 1 if your CSV is already in ms.

raw = pd.read_csv(f"{OUT}/raw_results.csv")
raw = raw[raw.phase == "run"].copy()
raw["op"] = raw.op.str.upper()

# same exclusion rule as the other figures, decided on OVERALL throughput
ov = raw[raw.op == "OVERALL"].copy()


def modified_z(s):
    med = np.median(s)
    mad = np.median(np.abs(s - med))
    return 0.6745 * (s - med) / max(mad, 1e-9)


g = ov.groupby(["db", "n", "wl"]).throughput
ov["excluded"] = (g.transform(modified_z).abs() > 3.5) & (
    (ov.throughput / g.transform("median") - 1).abs() > 0.5
)
bad = set(map(tuple, ov[ov.excluded][["db", "n", "wl", "rep"]].values))
raw["excluded"] = [tuple(r) in bad for r in raw[["db", "n", "wl", "rep"]].values]
data = raw[~raw.excluded & (raw.n == NODES)]

PANELS = [
    ("READ", "a", "Read latency (workload A)"),
    ("UPDATE", "a", "Update latency (workload A)"),
    ("SCAN", "e", "Scan latency (workload E)"),
]
DBS = ["redis", "mongodb", "cassandra"]
NAMES = {"redis": "Redis", "mongodb": "MongoDB", "cassandra": "Cassandra"}
COLORS = {"redis": "#c62828", "mongodb": "#2e7d32", "cassandra": "#1565c0"}


def mean_ci(s):
    h = stats.t.ppf(0.975, len(s) - 1) * s.std(ddof=1) / len(s) ** 0.5
    return s.mean(), h


fig, axes = plt.subplots(1, 3, figsize=(12, 4.5), sharey=True)
table = []
for ax, (op, wl, title) in zip(axes, PANELS):
    for i, db in enumerate(DBS):
        d = data[(data.db == db) & (data.op == op) & (data.wl == wl)]
        if d.empty:
            continue
        m99, h99 = mean_ci(d.p99 / DIV)
        m50 = (d.p50 / DIV).mean()
        ax.bar(i, m99, 0.6, color=COLORS[db], zorder=2)
        ax.errorbar(i, m99, yerr=h99, fmt="none", ecolor="k", capsize=4, zorder=3)
        if SHOW_P50:
            ax.scatter(i, m50, color="k", s=40, zorder=4)
        ax.annotate(
            f"{m99:,.1f}",
            (i, m99 + h99),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            fontsize=9,
        )
        table.append((op, wl.upper(), NAMES[db], round(m50, 2), round(m99, 2), len(d)))
    ax.set_yscale("log")
    ax.set_xticks(range(len(DBS)))
    ax.set_xticklabels([NAMES[d] for d in DBS])
    ax.set_title(title, fontsize=11)
    ax.grid(axis="y", alpha=0.3, zorder=0)
axes[0].set_ylabel("Latency (ms, log scale)")

from matplotlib.lines import Line2D

if SHOW_P50:
    axes[2].legend(
        handles=[Line2D([], [], marker="o", color="k", ls="", label="p50 (median)")],
        loc="upper left",
        frameon=False,
        fontsize=9,
    )
fig.suptitle(f"p99 latency by operation ({NODES} nodes, mean ± 95% CI)")
fig.tight_layout()
fig.savefig(f"{OUT}/latency_panels.png", dpi=200)
fig.savefig(f"{OUT}/latency_panels.pdf")

print(
    pd.DataFrame(
        table, columns=["op", "wl", "db", "p50_ms", "p99_ms", "n_runs"]
    ).to_string(index=False)
)
