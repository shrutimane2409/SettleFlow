"""Capture bounded, synthetic local Prometheus evidence after a k6 run."""
import argparse
import json
import math
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

PROMETHEUS = "http://127.0.0.1:9090"
MAX_BYTES = 2_000_000

def timestamp(value):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("UTC offset required")
    return dt.timestamp()

def fetch(endpoint, params):
    with urlopen(PROMETHEUS + "/api/v1/" + endpoint + "?" + urlencode(params), timeout=15) as response:
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("Prometheus response too large")
    result = json.loads(payload)
    if result.get("status") != "success" or not isinstance(result.get("data", {}).get("result"), list):
        raise ValueError("Invalid Prometheus response")
    return result["data"]

def series_status(data):
    series = data["result"]
    if not series:
        return "no_series"
    samples = [sample for row in series for sample in
               (row.get("values") or ([row["value"]] if "value" in row else []))]
    if not any(math.isfinite(float(sample[1])) for sample in samples):
        return "no_finite_samples"
    return "available"

def collect(meta, collected_at, get=fetch):
    start, finish = timestamp(meta["started_utc"]), timestamp(meta["finished_utc"])
    # Bound query range to the actual benchmark plus the final scrape grace period.
    end = max(finish, collected_at)
    if not start < finish <= end or end - start > 1800:
        raise ValueError("Invalid or excessive benchmark window")
    window = max(15, math.ceil(end - start))
    queries = {
        "consumer_lag": ("query_range", {
            "query": "sum by (consumer) (settleflow_consumer_lag)",
            "start": start, "end": end, "step": "5s"}),
        "scrape_health": ("query_range", {
            "query": 'up{job="settleflow"}',
            "start": start, "end": end, "step": "5s"}),
        "settlement_p95_estimate": ("query", {
            "query": f"histogram_quantile(0.95, sum by (le) (increase(settleflow_payment_time_to_settle_seconds_bucket[{window}s])))",
            "time": end}),
        "settlement_count_estimate": ("query", {
            "query": f"sum(increase(settleflow_payment_time_to_settle_seconds_count[{window}s]))",
            "time": end}),
        "deadletter_increase_estimate": ("query", {
            "query": f"sum by (consumer) (increase(settleflow_events_dead_lettered_total[{window}s]))",
            "time": end}),
    }
    out = {}
    for name, (endpoint, params) in queries.items():
        try:
            data = get(endpoint, params)
            out[name] = {"status": series_status(data),
                         "query": params["query"], "data": data}
        except (OSError, ValueError, TypeError, KeyError) as exc:
            out[name] = {"status": "unavailable", "query": params["query"], "error_type": type(exc).__name__}
    return {"scope": "disposable local synthetic stack; histogram/counter estimates are scrape-dependent",
            "git_revision": meta.get("git_revision"), "benchmark_status": meta.get("status"),
            "start_epoch": start, "finish_epoch": finish, "collection_epoch": end,
            "queries": out, "limitations": ["missing series are not zero observations",
                "histogram quantiles and counter increases are estimates, not per-payment exact measurements",
                "only compare runs with matching workloads, resources and scrape settings"]}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("loadtest/results"))
    args = parser.parse_args()
    roots = sorted(args.results.glob("run-*/run.json"))
    if not roots:
        print("No completed benchmark metadata; Prometheus evidence unavailable.")
        return 1
    failures = 0
    for path in roots:
        try:
            report = collect(json.loads(path.read_text()), time.time())
        except (OSError, ValueError, TypeError, KeyError) as exc:
            report = {"scope": "synthetic local stack", "status": "unavailable", "error_type": type(exc).__name__}
            failures += 1
        (path.parent / "prometheus.json").write_text(json.dumps(report, indent=2) + "\n")
        if "queries" not in report or any(x["status"] != "available" for x in report["queries"].values()):
            failures += 1
    return 1 if failures else 0

if __name__ == "__main__":
    raise SystemExit(main())
