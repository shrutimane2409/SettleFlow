# System design: reliable payment processing

This case study explains the design of the synthetic SettleFlow platform. It is not a claim of operating a real payment network.

## Requirements and boundaries

Accept payments with client retries; preserve financial invariants; isolate unreliable acquirer calls; make failures observable and recoverable. The external acquirer is simulated. Production capacity, regulatory compliance and high availability are not established by this demo.

## Design

```mermaid
flowchart LR
  Client --> API
  API --> DB[(PostgreSQL: payment, ledger, outbox)]
  DB --> Publisher[Outbox publisher]
  Publisher --> Bus[Redpanda / Kafka]
  Bus --> Fraud[Fraud worker]
  Bus --> Settlement[Settlement worker]
  Bus --> Notification[Notification worker]
  Fraud --> DB
  Settlement --> DB
  Settlement --> Acquirer[Simulated acquirer]
  Notification --> DB
  Bus --> DLQ[Dead-letter topic]
```

The design uses an at-least-once transport and seeks exactly-once business effects rather than promising exactly-once delivery. PostgreSQL transactions couple state changes with outbox writes; consumer inbox/event IDs and state checks mitigate duplicates. Client idempotency is scoped per merchant and checks the request hash. Ledger entries balance and are append-only; corrections reverse rather than overwrite history.

## Review scenarios

| Failure | Existing design described in repository | What to verify or extend |
|---|---|---|
| API commits but broker is unavailable | Outbox persists events and backs off | Recovery time and backlog age under network outage |
| Worker crashes after handling | Inbox and state checks protect duplicate delivery | Replay after commit / before offset acknowledgement |
| Acquirer succeeds but API loses response | Simulated acquirer records idempotent operation references | Reconciliation after a prolonged partition |
| Poison event | Retry limit and dead-letter replay | Replaying obsolete events after retention or schema changes |
| Increased payment traffic | Independent workers; optional lag-based KEDA scaling | Measure saturation, lag, DB contention and end-to-end tail latency |

## Decisions and tradeoffs

- A shared relational database simplifies transactional invariants, but couples service schema and creates a shared scaling/failure boundary. Splitting databases would require explicit ownership, consistency and reconciliation protocols.
- Async processing provides isolation and buffering but increases client-visible completion latency and makes status transitions important. Acceptance is not settlement.
- At-least-once delivery requires bounded retries, durable deduplication and a defined retention policy. Deduplication after retention must not be assumed safe without analysis of state and external effects.
- A simulated acquirer with idempotent references illustrates the pattern; a real provider contract and audit process would need validation.

## Evidence and interview practice

See [performance](performance.md) and [synthetic fraud experiment](../ml/README.md). Do not quote capacity or quality before running the relevant measurements.

Explain without notes: why outbox is needed, how to handle a duplicate after a crash, where the ledger invariant is enforced, how to diagnose rising consumer lag, and what would change for a real external acquirer. Then trace one request through code and identify the transaction boundary for each write.
