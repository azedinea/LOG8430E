import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from scipy import stats

OUT = "results/analysis"
df = pd.read_csv(f"{OUT}/raw_results.csv")
df = df[(df.phase == "run") & (df.op == "OVERALL")].copy()


# ---- outlier rule: modified z > 3.5 AND > 50% from the cell median ----
def modified_z(s):
    med = np.median(s)
    mad = np.median(np.abs(s - med))
    return 0.6745 * (s - med) / max(mad, 1e-9)


grp = df.groupby(["db", "n", "wl"]).throughput
df["mz"] = grp.transform(modified_z)
med_t = grp.transform("median")
df["excluded"] = (df.mz.abs() > 3.5) & ((df.throughput / med_t - 1).abs() > 0.5)

excl = df[df.excluded][["db", "n", "wl", "rep", "runtime_ms", "throughput"]]
excl.to_csv(f"{OUT}/excluded_runs.csv", index=False)
print("Excluded runs:")
print(excl.round(0).to_string(index=False))
n_ex = len(excl)


def welch(a, b):
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    se = (va + vb) ** 0.5
    dof = (va + vb) ** 2 / (va**2 / (len(a) - 1) + vb**2 / (len(b) - 1))
    t = stats.t.ppf(0.975, dof)
    d = b.mean() - a.mean()
    _, p = stats.ttest_ind(a, b, equal_var=False)
    base = a.mean()
    return 100 * d / base, 100 * (d - t * se) / base, 100 * (d + t * se) / base, p


def summarize(data):
    rows = []
    for (db, wl), g in data.groupby(["db", "wl"]):
        a, b = g[g.n == 3].throughput, g[g.n == 5].throughput
        rows.append((db, wl.upper(), *welch(a, b)))
    return pd.DataFrame(rows, columns=["db", "wl", "delta", "ci_lo", "ci_hi", "p"])


COLORS = {"redis": "#c62828", "mongodb": "#2e7d32", "cassandra": "#1565c0"}
NAMES = {"redis": "Redis", "mongodb": "MongoDB", "cassandra": "Cassandra"}


def make_fig(
    r, title, path, dbs=("redis", "mongodb", "cassandra"), ylim=None, size=(10, 5)
):
    r = r[r.db.isin(dbs)]
    if ylim is None:  # auto-scale so every error bar fits
        ylim = (
            np.floor(r.ci_lo.min() / 10) * 10 - 5,
            np.ceil(r.ci_hi.max() / 10) * 10 + 10,
        )

    fig, ax = plt.subplots(figsize=size)
    for i, db in enumerate(dbs):
        x0, c = i * 8, COLORS[db]
        for j, (_, row) in enumerate(r[r.db == db].sort_values("wl").iterrows()):
            x = x0 + j
            ax.errorbar(
                x,
                row.delta,
                yerr=[[row.delta - row.ci_lo], [row.ci_hi - row.delta]],
                fmt="none",
                ecolor=c,
                elinewidth=1.5,
                capsize=4,
                zorder=2,
            )
            ax.scatter(
                x,
                row.delta,
                s=90,
                edgecolor=c,
                facecolor=c if row.p < 0.05 else "white",
                linewidth=2,
                zorder=3,
            )
            ax.annotate(
                row.wl,
                (x, min(row.ci_hi, ylim[1] - 0.04 * (ylim[1] - ylim[0]))),
                xytext=(0, 5),
                textcoords="offset points",
                ha="center",
                fontsize=9,
            )

    ax.set_xticks([i * 8 + 2.5 for i in range(len(dbs))])
    ax.set_xticklabels([NAMES[d] for d in dbs])
    ax.set_ylabel("Throughput change, 3 → 5 nodes (%)")
    ax.set_ylim(*ylim)
    ax.axhline(0, color="gray", lw=0.8)
    ax.set_title(title)
    ax.legend(
        handles=[
            Line2D(
                [], [], marker="o", mfc="k", color="k", ls="", label="filled: p < 0.05"
            ),
            Line2D(
                [],
                [],
                marker="o",
                mfc="white",
                color="k",
                ls="",
                label="hollow: p ≥ 0.05",
            ),
            Line2D([], [], color="k", lw=1.5, label="95% CI of the change (Welch)"),
        ],
        loc="lower center",
        ncol=3,
        fontsize=8,
        frameon=False,
    )
    fig.tight_layout()
    fig.savefig(f"{path}.png", dpi=200)
    fig.savefig(f"{path}.pdf")
    plt.close(fig)


r_all = summarize(df)
r_clean = summarize(df[~df.excluded])

# 1) all runs, auto-scaled axis (Redis bars fit completely)
make_fig(
    r_all,
    "Effect of 3 → 5 nodes on throughput, all runs (mean ± 95% CI, n = 10)",
    f"{OUT}/nodes_effect_all",
    size=(10, 8),
)

# 2) filtered runs, fixed axis
make_fig(
    r_clean,
    f"Effect of 3 → 5 nodes on throughput, {n_ex} outlier runs removed (mean ± 95% CI)",
    f"{OUT}/nodes_effect_filtered",
    ylim=(-45, 25),
)

# 3) optional: Redis only, all runs (the one with the anomalies)
make_fig(
    r_all,
    "Redis, all runs: effect of 3 → 5 nodes (mean ± 95% CI, n = 10)",
    f"{OUT}/nodes_effect_all_redis",
    dbs=("redis",),
    size=(7, 6),
)

print("\nBefore vs after:")
m = r_all.merge(r_clean, on=["db", "wl"], suffixes=("_all", "_clean"))
print(
    m[["db", "wl", "delta_all", "p_all", "delta_clean", "p_clean"]]
    .round(3)
    .to_string(index=False)
)
