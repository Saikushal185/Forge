# How a supplier claim reaches the factory

[Forge](../README.md) · [Case study](case-study.md) · [Operations guide](operations.md)

The same run ID follows the factory through six FastAPI applications. In the private deployment, [deploy.py](../backend/deploy.py) mounts them under one origin and serves the compiled React bundle. They share a Python process and a local PostgreSQL instance by default. The development launcher can run them on separate ports.

```mermaid
flowchart LR
  subgraph Factory["Simulated customer"]
    A[AdventureWorks catalog] --> E[ERP and daily simulator]
    M[Supplier message]
  end
  subgraph Application["Forge"]
    E -->|Seven HTTP resources| G[Versioned graph]
    M --> I[Investigation]
    G -->|PO evidence| I
    I -->|Incident and elapsed day| F[Impact forecast]
    G -->|Pinned snapshot| F
    F -->|Saved prediction| R[Recovery ranking]
    G -->|Inventory and offers| R
    R -->|Frozen choice| H[Approval]
  end
  H -->|Authorized action| B[Factory copy]
  E -->|Same starting state| B
  E --> W[Wait replay]
  B --> O[Outcome comparison]
  W --> O
  F -->|Saved dates| V[Offline evaluator]
  E -.->|Ground truth| V
```

## Interfaces and ownership

| Boundary | Key operation under `/api` | Durable state |
| --- | --- | --- |
| [ERP](../backend/erp.py) | `POST /erp/runs/{id}/advance` | Inventory, BOM, orders, receipts, movements and production in `forge` |
| [Ontology](../backend/forge_api.py) | `POST /graph/runs/{id}/sync` | `forge_graph.snapshots` keyed by run and elapsed day |
| [Investigation](../backend/agent_api.py) | `POST /agent/runs/{id}/investigate` | `forge_agent.reports` keyed by run, day and message hash |
| [Impact](../backend/impact_api.py) | `POST /impact/runs/{id}/incidents/{incident}/predict` | `forge_impact.predictions` keyed by a deterministic prediction ID |
| [Recovery](../backend/recovery_api.py) | `POST /recovery/predictions/{id}/optimize` | `forge_recovery.evaluations` identified by forecast and policy |
| [Approval](../backend/approval_api.py) | `POST /approval/requests/{id}/{action}` | Immutable proposal and event rows in the ERP transaction |

The [dashboard](../dashboard/main.jsx) shares the run and selected investigation between views. Refresh reads the latest inventory. Historical projections retain their original elapsed day. The interface exposes a separate control for advancing the simulated clock.

## 1. Read a consistent plant state

[The connector](../backend/ontology.py) reads status before and after fetching inventory, assemblies, suppliers, sales orders, purchase orders, production and movements. If status changes, it retries up to three total attempts. It reconciles ledger deltas against inventory, validates referenced entities, and checks daily output against completed orders before publishing JSONB.

This works because the mock ERP serializes advances on one run row and commits each batch atomically. In-place source corrections that leave the version unchanged would break that assumption. A different payload at an existing version is rejected. A real connector needs a source revision, consistent export or change stream.

```mermaid
flowchart LR
  PO[PO-4821] -->|placed with| S[Vendor 1506]
  S -->|offers| C[Component 935]
  PO -->|replenishes| C
  P[Model 980] -->|requires one per bike| C
  O[Sales order] -->|requests| P
  D[Production day] -->|blocked by| C
  T[Movement] -->|changes| C
```

A dependency edge establishes exposure. To establish lateness, the engine needs inventory, dates and production capacity.

## 2. Separate evidence from inference

[The mail parser](../backend/investigate.py) assigns a role to each sentence containing an ISO date. Its training set consists of [synthetic phrases](../backend/mail_roles.json). The SVM margin measures score separation. It is not a calibrated probability. The extraction rules require one PO and a matching quantity and part. A dispatch date alone cannot establish arrival.

A delay report carries the source quotes, matched PO, original date, revised date, run ID and exact graph version. The planner has no input for the simulator's private delay. [Impact](../backend/impact.py) reconstructs the on-time and reported schedules using cumulative demand, then checks the observed prefix. [Validation](../scripts/validate_impact.py) runs separately after prediction persistence. Shared database credentials make this a logical boundary, not a security isolation guarantee.

## 3. Rank actions before observing the delivery

[Recovery](../backend/recovery.py) starts from the remaining inventory and queue. First it checks that waiting reproduces the impact forecast. Each candidate commits to the same action for every arrival scenario. During dispatch, only receipts available that day can be used.

For order *i*, let *d* be its deadline, *t* the decision day and *c* its completion day. The future penalty basis is `max(0, c − max(t, d))` in days. Sum this over open orders, multiply by the penalty and add intervention fees once. The ranking minimizes one of three quantities.

- Expected cost weights scenario costs by their normalized weights.
- Worst cost uses the largest scenario cost.
- Maximum regret uses the largest difference from the cheapest feasible action in each scenario.

The immediate budget constrains fees. Whole-order dispatch enforces the daily capacity. Resequencing picks the first order that fits. The planner enumerates a small menu of actions and does not search every ordering.

## 4. Execute exactly once per approved request

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Rejected: Key and note
    Pending --> Approved: Key and note, current run
    Approved --> Executed: Lock, replay, commit
    Approved --> Approved: Transaction rollback
    Executed --> Executed: Retry returns saved outcome
```

[Approval](../backend/approval_api.py) reads the saved evaluation server-side. It freezes fees, selected strategy, evidence IDs and elapsed day. A reviewer key and a reason are required for approval or rejection. Execution is a separate request. Staleness blocks approval and execution.

[Execution](../backend/execution.py) locks the decision and parent run, copies ERP records, and runs the factory twice. Waiting is computed in memory. The treatment branch persists orders, stock movements, PO receipts and daily production. Both use the same underlying arrival before intervention. Execution and its audit event commit together. Concurrent retries return the existing result. A rejected request needs a new submission.

Database triggers block ordinary edits to history. A privileged database administrator still controls the audit store. The Windows account identifies the local process, so the demo cannot establish individual reviewer identity. In a shared deployment, separate identities, authorization at every boundary and an independent audit sink would be necessary.

## Tests that protect these assumptions

- [Snapshot tests](../tests/integration_graph.py) cover concurrent source changes, corrupt inventory and historical reads.
- [Agent tests](../tests/integration_agent.py) cover contradictory messages, duplicate mail and already received orders.
- [Forecast tests](../tests/integration_impact.py) verify date-level predictions and exercise an incorrect supplier ETA.
- [Recovery tests](../tests/integration_recovery.py) check all schedules for material availability and capacity.
- [Approval tests](../tests/integration_approval.py) force rollback, concurrent execution, stale state and a substantially incorrect ETA.
