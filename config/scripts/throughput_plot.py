import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from scipy import stats

OUT = "results/analysis"
df = pd.read_csv(f"{OUT}/raw_results.csv")
df = df[(df.phase == "run") & (df.op == "OVERALL")].copy()


# same exclusion rule as the 3 -> 5 nodes figure
def modified_z(s):
    med = np.median(s)
    mad = np.median(np.abs(s - med))
    return 0.6745 * (s - med) / max(mad, 1e-9)


grp = df.groupby(["db", "n", "wl"]).throughput
df["excluded"] = (grp.transform(modified_z).abs() > 3.5) & (
    (df.throughput / grp.transform("median") - 1).abs() > 0.5
)
clean = df[~df.excluded]

COLORS = {"redis": "#c62828", "mongodb": "#2e7d32", "cassandra": "#1565c0"}
NAMES = {"redis": "Redis", "mongodb": "MongoDB", "cassandra": "Cassandra"}
DBS = ["redis", "mongodb", "cassandra"]
WLS = ["a", "b", "c", "d", "e", "x"]


def mean_ci(s):
    m = s.mean()
    h = stats.t.ppf(0.975, len(s) - 1) * s.std(ddof=1) / len(s) ** 0.5
    return m, h


def make_fig(data, nodes, path, size=(11, 5)):
    fig, ax = plt.subplots(figsize=size)
    k = len(nodes) * len(DBS)
    w = 0.8 / k
    for wi, wl in enumerate(WLS):
        pos = 0
        for db in DBS:
            for n in nodes:
                s = data[(data.db == db) & (data.n == n) & (data.wl == wl)].throughput
                m, h = mean_ci(s)
                x = wi - 0.4 + w * (pos + 0.5)
                ax.bar(
                    x,
                    m,
                    w * 0.95,
                    color=COLORS[db],
                    alpha=1.0 if n == 3 else 0.55,
                    hatch="" if n == 3 else "//",
                    edgecolor=COLORS[db],
                    zorder=2,
                )
                ax.errorbar(
                    x,
                    m,
                    yerr=h,
                    fmt="none",
                    ecolor="k",
                    elinewidth=1,
                    capsize=2,
                    zorder=3,
                )
                pos += 1
    ax.set_yscale("log")
    ax.set_ylim(0, 5e5)
    ax.set_xticks(range(len(WLS)))
    ax.set_xticklabels([f"{w.upper()}" for w in WLS])
    ax.set_xlabel("Workload  (E: 20,000 ops, others: 100,000 ops)")
    ax.set_ylabel("Throughput (ops/s, log scale)")
    ax.grid(axis="y", which="major", alpha=0.3, zorder=0)
    ax.set_title("Throughput by workload and database (mean ± 95% CI, n = 9-10)")
    handles = [Patch(color=COLORS[d], label=NAMES[d]) for d in DBS]
    if len(nodes) == 2:
        handles += [
            Patch(facecolor="gray", label="3 nodes"),
            Patch(facecolor="gray", alpha=0.55, hatch="//", label="5 nodes"),
        ]
    ax.legend(
        handles=handles,
        ncol=len(handles),
        fontsize=8,
        loc="upper center",
        frameon=False,
    )
    fig.tight_layout()
    fig.savefig(f"{path}.png", dpi=200)
    fig.savefig(f"{path}.pdf")
    plt.close(fig)


make_fig(clean, [3], f"{OUT}/throughput_3nodes", size=(9, 5))  # simplest, for the slide
make_fig(clean, [3, 5], f"{OUT}/throughput_3_vs_5", size=(12, 5))  # both sizes

# table of means to check the bars and reuse in the appendix
tab = clean.groupby(["wl", "db", "n"]).throughput.mean().round(0).unstack(["db", "n"])
print(tab.to_string())
