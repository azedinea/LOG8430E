import sys
import pandas as pd
from scipy import stats

skip1 = len(sys.argv) > 1 and sys.argv[1] == "skip1"
df = pd.read_csv("results/analysis/raw_results.csv")
print("phases:", df.phase.unique())
df = df[(df.phase == "run") & (df.op == "OVERALL")]
if skip1:
    df = df[df.rep != 1]

rows = []
for (db, wl), g in df.groupby(["db", "wl"]):
    a = g[g.n == 3].throughput
    b = g[g.n == 5].throughput
    t, p = stats.ttest_ind(a, b, equal_var=False)
    rows.append(
        (db, wl, len(a), len(b), a.mean(), b.mean(), 100 * (b.mean() / a.mean() - 1), p)
    )

out = pd.DataFrame(
    rows, columns=["db", "wl", "n3", "n5", "mean3", "mean5", "delta_pct", "p"]
)
out["p<0.05"] = out.p < 0.05
out["p<0.0083"] = out.p < 0.05 / 6
print(out.round(4).to_string(index=False))
