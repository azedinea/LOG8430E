#!/usr/bin/env python3
"""Extracts YCSB metrics from results/<db>-<nodes>/<phase>_workload<X>_r<NN>.txt.

    python3 scripts/parse-results.py results

Writes:
  results/raw_results.csv         one line per (db, nodes, phase, workload, repetition, operation),
                                  values BEFORE aggregation (appendix table)
  results/summary.csv             mean / stdev / min / max over the repetitions (TP2 guide: average)
  results/replication_impact.csv  3 nodes vs 5 nodes for each db, workload and operation
Standard library only.
"""
import csv
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

DIR_RE = re.compile(r"^(?P<db>[a-z]+)-(?P<nodes>\d+)$")
FILE_RE = re.compile(r"(?P<phase>load|run)_workload(?P<wl>[a-f])_r(?P<rep>\d+)\.txt$")
LINE_RE = re.compile(r"^\[(?P<op>[A-Z\-]+)\],\s*(?P<metric>[^,]+),\s*(?P<value>[-\d.Ee+]+)\s*$")

METRICS = {
    "Operations": "operations",
    "AverageLatency(us)": "avg_us",
    "MinLatency(us)": "min_us",
    "MaxLatency(us)": "max_us",
    "50thPercentileLatency(us)": "p50_us",
    "95thPercentileLatency(us)": "p95_us",
    "99thPercentileLatency(us)": "p99_us",
    "Return=OK": "ok",
    "Return=ERROR": "errors",
    "Return=NOT_FOUND": "not_found",
}
OPS = ("INSERT", "READ", "UPDATE", "SCAN", "READ-MODIFY-WRITE")
RAW_FIELDS = ["db", "nodes", "phase", "workload", "rep", "runtime_ms", "throughput_ops_s",
              "operation"] + list(METRICS.values())


def parse_file(path):
    overall, ops = {}, defaultdict(dict)
    for line in path.read_text(errors="replace").splitlines():
        m = LINE_RE.match(line.strip())
        if not m:
            continue
        op, metric, value = m["op"], m["metric"].strip(), float(m["value"])
        if op == "OVERALL":
            overall[metric] = value
        elif op in OPS and metric in METRICS:
            ops[op][METRICS[metric]] = value
    return overall, ops


def mean(values):
    values = [v for v in values if v is not None]
    return round(statistics.mean(values), 1) if values else ""


def stdev(values):
    values = [v for v in values if v is not None]
    return round(statistics.stdev(values), 1) if len(values) > 1 else ""


def main(root):
    root = Path(root)
    rows = []
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        dm = DIR_RE.match(d.name)
        if not dm:
            continue
        for f in sorted(d.glob("*.txt")):
            m = FILE_RE.search(f.name)
            if not m:
                continue
            overall, ops = parse_file(f)
            if not overall:
                print(f"WARNING: no [OVERALL] section in {f} (failed run?)", file=sys.stderr)
                continue
            for op, values in ops.items():
                rows.append({
                    "db": dm["db"], "nodes": int(dm["nodes"]),
                    "phase": m["phase"], "workload": m["wl"].upper(), "rep": int(m["rep"]),
                    "runtime_ms": overall.get("RunTime(ms)"),
                    "throughput_ops_s": overall.get("Throughput(ops/sec)"),
                    "operation": op, **values,
                })

    with open(root / "raw_results.csv", "w", newline="") as out:
        w = csv.DictWriter(out, fieldnames=RAW_FIELDS)
        w.writeheader()
        w.writerows(rows)

    groups = defaultdict(list)
    for r in rows:
        groups[(r["db"], r["nodes"], r["phase"], r["workload"], r["operation"])].append(r)

    summary = {}
    with open(root / "summary.csv", "w", newline="") as out:
        w = csv.writer(out)
        w.writerow(["db", "nodes", "phase", "workload", "operation", "n_reps",
                    "mean_throughput_ops_s", "stdev_throughput", "min_throughput", "max_throughput",
                    "mean_avg_us", "stdev_avg_us", "mean_p95_us", "mean_p99_us", "total_errors"])
        for key, rs in sorted(groups.items()):
            thr = [r["throughput_ops_s"] for r in rs]
            avg = [r.get("avg_us") for r in rs]
            row = [*key, len(rs), mean(thr), stdev(thr), min(thr), max(thr),
                   mean(avg), stdev(avg), mean(r.get("p95_us") for r in rs),
                   mean(r.get("p99_us") for r in rs),
                   int(sum(r.get("errors", 0) or 0 for r in rs))]
            w.writerow(row)
            summary[key] = {"thr": row[6], "avg": row[10], "p99": row[13]}

    def delta(a, b):
        return round(100.0 * (b - a) / a, 1) if a not in ("", 0) and b != "" else ""

    with open(root / "replication_impact.csv", "w", newline="") as out:
        w = csv.writer(out)
        w.writerow(["db", "phase", "workload", "operation",
                    "throughput_3", "throughput_5", "throughput_delta_pct",
                    "avg_us_3", "avg_us_5", "avg_delta_pct", "p99_us_3", "p99_us_5", "p99_delta_pct"])
        for (db, nodes, phase, wl, op), s3 in sorted(summary.items()):
            if nodes != 3 or (db, 5, phase, wl, op) not in summary:
                continue
            s5 = summary[(db, 5, phase, wl, op)]
            w.writerow([db, phase, wl, op,
                        s3["thr"], s5["thr"], delta(s3["thr"], s5["thr"]),
                        s3["avg"], s5["avg"], delta(s3["avg"], s5["avg"]),
                        s3["p99"], s5["p99"], delta(s3["p99"], s5["p99"])])

    print(f"{len(rows)} raw rows -> {root / 'raw_results.csv'}; "
          f"summary -> {root / 'summary.csv'}; 3 vs 5 -> {root / 'replication_impact.csv'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results")
