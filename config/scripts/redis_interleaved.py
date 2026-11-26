import glob, os, re
from statistics import mean, median
from scipy import stats
OPS = {"READ", "UPDATE", "INSERT", "SCAN"}
TOL = 1.05

def parse(f):
    rt = tp = None; busy = 0.0; k = 0.0
    for l in open(f):
        p = [s.strip() for s in l.split(",")]
        if len(p) < 3: continue
        if p[0] == "[OVERALL]" and p[1].startswith("RunTime"): rt = float(p[2]) / 1000
        if p[0] == "[OVERALL]" and p[1].startswith("Throughput"): tp = float(p[2])
        m = re.match(r"\[(\w+)\]", p[0])
        if m and m.group(1) in OPS:
            if p[1] == "Operations": k = float(p[2])
            if p[1].startswith("AverageLatency"): busy += k * float(p[2]) / 1e6
    return tp, busy / rt

def cell(root, db, n, wl):
    out = {}
    for f in sorted(glob.glob(f"{root}/{db}-{n}/run_workload{wl}_r*.txt")):
        out[re.search(r"_r(\d+)\.txt", f).group(1)] = parse(f)
    return out

def split(d):
    med = median(c for _, c in d.values())
    good = [t for t, c in d.values() if c <= TOL * med]
    bad = [r for r, (t, c) in d.items() if c > TOL * med]
    return good, bad

print("== flagged in original results/ (relative rule)")
nflag = 0
for d in sorted(glob.glob("results/*-[35]")):
    b = os.path.basename(d)
    if b.startswith("old_"): continue
    db, n = b.rsplit("-", 1)
    for wl in "abcdex":
        _, bad = split(cell("results", db, n, wl))
        if bad: nflag += 1; print(db, n, wl, bad)
print(nflag, "cells with flagged runs")

print("== Redis interleaved (flagged runs excluded)")
print("wl  k3 k5   mean3   mean5  delta%  mdelta%  p        flagged3/flagged5")
for wl, root in [("a","results_rerun2"),("b","results_rerun2"),("c","results_rerun"),
                 ("d","results_rerun2"),("e","results_rerun"),("x","results_rerun2")]:
    a, ba = split(cell(root, "redis", 3, wl)); b, bb = split(cell(root, "redis", 5, wl))
    p = stats.ttest_ind(a, b, equal_var=False).pvalue
    print(f"{wl.upper()}  {len(a):2d} {len(b):2d} {mean(a):7.0f} {mean(b):7.0f} "
          f"{100*(mean(b)/mean(a)-1):6.1f} {100*(median(b)/median(a)-1):7.1f}  {p:.4f}  {ba}/{bb}")
