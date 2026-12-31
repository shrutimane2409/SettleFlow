# Performance

## Latest verified result — 31 December 2026

A complete isolated GitHub Actions run at 50 payments/second for 60 seconds accepted **3,000/3,000** synthetic requests with **0% API failures**, **0 dropped iterations**, API p95 **76.22 ms** (p99 **164.28 ms**) and a verified **1.148 s** pipeline drain. The sampled maximum per-consumer lag was 1 message. Estimated settlement p95 was 5.68 s; no dead-letter time series was exported, so the count is unverified.

[Permanent benchmark evidence, tested revision and limitations](benchmarks/2026-12-31-github-actions/README.md) · [GitHub Actions run](https://github.com/shrutimane2409/SettleFlow/actions/runs/52883583510). The raw k6 metrics were preserved in a sanitized summary; generated test credentials are excluded. This is a single synthetic run under recorded runner resources, not a production SLA or directly comparable to the historical laptop measurements below.

## Historical laptop benchmark

Measured with `make load-test` (k6, `loadtest/payments.js`) against the full `docker compose` stack on a single
laptop (Apple Silicon, Docker Desktop): all 14 containers, 1 replica of each service, Postgres and Redpanda on the same machine.

**Workload**: a constant **50 payments/second for 60 s** (3,001 payments) via `POST /api/payments`, spread over 20
merchants (API keys), random amounts of 1–4,999.99 EUR, ~11% from a high-risk country. Each payment goes through
API → outbox → Kafka → fraud scoring → settlement (simulated acquirer: 20–150 ms latency, 10% random timeouts) →
notifications → webhooks.

### Historical results

Historical project-reported run. No raw run artifacts or exact commit/hardware specification are attached to this document, so treat these figures as illustrative local evidence rather than a repeatable production capacity guarantee. For future runs, record the commit, CPU/RAM, Docker resource limits, tool versions, k6 summary and relevant Prometheus metrics; compare runs only under equivalent conditions.

| Metric | Result | Target |
|---|---|---|
| API `POST /api/payments` p95 / p99 | **3.6 ms / 7.5 ms** | p95 < 300 ms |
| API errors | **0 / 3,001** | < 1% |
| Time to settle (created → settled), p50 / p95 | **0.22 s / 1.75 s** | 99% < 10 s |
| Max Kafka consumer lag during the run | **1 message** | |
| Pipeline fully drained after the load stopped | **3.0 s** | |
| Payments dead-lettered | **0** | |

All k6 thresholds passed. The fraud and acquirer outcomes were as expected: 2,718 settled, the rest held for review or declined by the fraud rules.

### What the first load test found (and what was fixed)

The first run passed every API threshold (p95 4.4 ms), but the pipeline **did not keep up**:

| | First run | After fixes |
|---|---|---|
| Max consumer lag | 2,718 | 1 |
| Time to settle p50 / p95 | 75 s / 115 s | 0.22 s / 1.75 s |
| Dead-lettered | 38 healthy payments | 0 |

Three problems, all invisible to the API-only metrics and all fixed:

1. **Consumers processed one message at a time.** Settlement makes an acquirer call (~85 ms average) plus about 8 DB
   round-trips, so one worker topped out around 10 payments/s regardless of partition count.
   **Fix:** each consumer runs one ordered *lane per partition* in parallel (per-payment ordering preserved), and topics
   went from 3 to 12 partitions (grown automatically at startup).
2. **The circuit breaker was flaky.** It could trip after only 4 calls, so the simulator's normal 10% failure rate
   occasionally looked like "50% failing" for a merchant, and the breaker opened.
   **Fix:** at least 20 calls in the sampling window before it can trip.
3. **An open circuit burned all retries.** While the breaker was open (15 s), the consumer retried 5 times in about 6 s
   and dead-lettered healthy payments.
   **Fix:** an open circuit now *pauses* the lane (`Kafka:CircuitOpenWait`, up to `Kafka:MaxCircuitWaits`) without
   counting attempts. Only a sustained outage reaches the DLQ. The 38 affected payments were replayed from the DLQ and settled.

These show up in production as the `ConsumerLagHigh` and `SettlementLatencySLO` alerts and the "Time to settle"
panels. That's why they're monitored separately from API latency.

## Reproduce

```bash
make up
make load-test                    # RATE=50 DURATION=60s
make load-test RATE=100 DURATION=2m  # separate exploratory workload, not the reported run
make load-evidence                 # requires Python 3; writes loadtest/results/run-*/
```

The evidence command records the Git revision and dirty state, Docker version and resources,
workload, exit code and a sanitized k6 JSON summary. Raw k6 setup data, including disposable merchant credentials, is kept outside the published evidence directory and discarded; a missing or malformed summary is not a pass.
It targets the existing local Compose network only; the payment simulator creates synthetic
merchants and payments. Run it against a disposable demo stack, not production. If your local
admin password differs from the demo default, pass it through the `ADMIN_PASSWORD` environment
variable; the tool does not include it in metadata. Review artifacts before publishing them.

The runner captures a bounded subset of Prometheus time series and histogram/counter estimates in `prometheus.json` when the collector is run. Missing series or non-finite samples are explicitly identified; they do not prove zero lag, zero dead letters or a successful settlement measurement. Attach the raw evidence and host details before quoting latency or lag. A passed run additionally requires zero dropped iterations and
a verified pipeline drain.

Watch it live in Grafana → "SettleFlow pipeline" (consumer lag, time to settle) and "SettleFlow SLOs".

Scaling further: throughput scales with partitions × worker replicas (KEDA scales workers on lag in Kubernetes). The
API is stateless behind the HPA, and the outbox publisher is safe to run in every replica (`FOR UPDATE SKIP LOCKED`).

## Reproduce in GitHub Actions

Run **Manual local-stack benchmark** using Actions → Run workflow (main). A same-repository pull request changing the benchmark workflow or collector also runs this isolated synthetic workload; external fork PRs do not. It starts an isolated Docker Compose stack on a hosted runner, runs `make load-evidence RATE=50 DURATION=60s`, uploads sanitized k6 evidence, Prometheus observations and runner resources, then removes the disposable stack. Compare results only against runs with matching configuration and hardware. The Prometheus collection runs after a final scrape grace period and is optional: inspect its raw per-query status separately from k6 thresholds. A successful CI workflow does not imply every metric was available. No fresh benchmark is claimed until the resulting artifact is inspected.



