# Verified synthetic performance run — 31 December 2026

**Result: k6 thresholds passed.** The full disposable Docker Compose stack was built on an isolated GitHub Actions runner. No production payment traffic or live payment credentials were involved.

## Provenance

- [GitHub Actions run 52883583510](https://github.com/shrutimane2409/SettleFlow/actions/runs/52883583510)
- [PR #58](https://github.com/shrutimane2409/SettleFlow/pull/58), head `4c50e26a27b7250ea3a7af24faa1832260d941d8`, base `ebc730ac0d8c9927f524979f8c7b79e835083732`.
- Actual GitHub PR merge-ref revision tested: `ada69922c39f19cd7722af7e596c602e444daf74` (clean checkout). This is not the later squash-merge commit.
- Run window: 02:07:38–02:08:43 UTC; load phase: 60 seconds at a configured arrival rate of 50 payments/second, 20 simulated merchants.
- Host: Linux x86_64, 4 CPUs, 16,758,362,112 bytes RAM (approximately 15.6 GiB); Docker 29.4.2, Compose 5.1.3, k6 1.3.0.

## Results

| Metric | Measurement |
|---|---:|
| Accepted requests (HTTP 202) | 3,000 / 3,000 |
| API failure rate, creation scenario only | 0% |
| API p50 / p95 / p99 | 11.40 / 76.22 / 164.28 ms |
| Dropped iterations | 0 |
| Pipeline drain after workload stopped | 1.148 s |
| Settled payments reported by teardown | 2,699 |
| Settlement p95, Prometheus histogram estimate | 5.68 s |
| Maximum observed consumer lag, per consumer, sampled every 5 s | 1 message |
| Dead-letter increase | Not measured: no exported series |

All configured k6 thresholds passed (creation-scenario p95 < 300 ms, p99 < 800 ms, failure rate < 1%, checks > 99%, zero dropped iterations and successful pipeline drain).

The 3,000 successful API acceptances do not mean 3,000 settlements. The other payment outcomes were not broken down by this run; do not infer their classification from the settlement count. The settlement p95 is a histogram estimate, not individual payment timing or an SLO certification. Prometheus returned no dead-letter series; absence is not evidence that the dead-letter count was zero. Short-lived lag peaks between scrapes may be missed. Runner resources, workload and simulated acquirer behavior differ from historical laptop results; do not interpret this as a like-for-like performance trend, production capacity or real payment throughput.

## Permanent evidence

- [Run metadata](run.json)
- [Sanitized k6 summary](k6-summary.sanitized.json) — original measurement/check metadata preserved; setup data excluded.
- [Prometheus observations](prometheus.json) — original exported data.
- [Artifact provenance and SHA-256 fingerprints](provenance.json)

The original ZIP digest was verified against GitHub's artifact metadata. The archive included generated disposable merchant API keys in the k6 setup data, so it is intentionally not committed. These keys belonged only to the destroyed test environment. The sanitized summary retains the measurement records but omits the entire setup-data object. The ephemeral runner hostname is not published. The Actions artifact may expire; the documented metrics and sanitized evidence are retained here.
