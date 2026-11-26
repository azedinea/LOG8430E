import glob
import re
import numpy as np
from scipy import stats

def load(base, n, wl):
    vals, bad = [], 0
    for f in sorted(glob.glob(f"{base}/redis-{n}/run_workload{wl}_r*.txt")):
        txt = open(f).read()
        m = re.search(r"\[OVERALL\], Throughput\(ops/sec\), ([\d.]+)", txt)
        if m:
            vals.append(float(m.group(1)))
        bad += len(re.findall(r"Return=(?!OK)\S+", txt))
    return np.array(vals), bad

SETS = {"original": "results", "rerun": "results_rerun"}
for wl in "ce":
    print(f"\n=== workload {wl.upper()} ===")
    data = {}
    for name, base in SETS.items():
        for n in (3, 5):
            v, bad = load(base, n, wl)
            data[(name, n)] = v
            print(f"{name:8s} {n} nodes: k={len(v):2d} mean={v.mean():9.1f} sd={v.std(ddof=1):8.1f} bad_ops={bad}")
    for name in SETS:
        a, b = data[(name, 3)], data[(name, 5)]
        p = stats.ttest_ind(a, b, equal_var=False).pvalue
        print(f"{name:8s} 3 -> 5: {100*(b.mean()/a.mean()-1):+6.1f}%  p={p:.4f}")
    for n in (3, 5):
        a, b = data[("original", n)], data[("rerun", n)]
        p = stats.ttest_ind(a, b, equal_var=False).pvalue
        print(f"{n} nodes, original vs rerun: {100*(b.mean()/a.mean()-1):+6.1f}%  p={p:.4f}")