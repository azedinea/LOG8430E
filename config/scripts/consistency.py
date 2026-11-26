import glob, re, sys
T = 16
OPS = {"READ", "UPDATE", "INSERT", "SCAN"}
bad = 0; tot = 0
for f in sorted(glob.glob("results*/*-[35]/run_workload*_r*.txt")):
    rt = None; busy = 0.0
    for line in open(f):
        p = [s.strip() for s in line.split(",")]
        if p[0] == "[OVERALL]" and p[1].startswith("RunTime"):
            rt = float(p[2]) / 1000
        m = re.match(r"\[(\w+)\]", p[0])
        if m and m.group(1) in OPS:
            if p[1] == "Operations": n = float(p[2])
            if p[1].startswith("AverageLatency"): busy += n * float(p[2]) / 1e6
    if rt:
        tot += 1
        c = busy / rt
        if c > T * 1.25:
            bad += 1; print(f"{c:6.1f}  {f}")
print(f"{bad} of {tot} runs have implied concurrency > {T}", file=sys.stderr)
