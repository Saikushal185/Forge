# Forge interview guide

[Case study](case-study.md) · [Architecture](architecture.md) · [Demo chapters](demo.md)

## A 60-second explanation

> I built Forge to answer a factory planner’s question. A shipment has slipped. Is it worth paying to expedite it?
>
> I didn’t have a manufacturing customer, so I built a simulated bicycle factory with AdventureWorks product data, a mock ERP and a supplier inbox. I connected the planning application through APIs and saved a snapshot of what it could know at decision time.
>
> The interesting result was the gap between a decision and its outcome. In one scenario, changing the queue moved 11 orders earlier, but every affected order was still late. Adding expedited shipping saved more in that replay. Before arrival, the probabilities and fees favored changing the queue alone.
>
> I tested what happened when the supplier was wrong. The late-order count still looked right, but 38 completion dates were wrong. That changed what I measured. I now check individual dates and cumulative lateness as well as counts.

## A three-minute whiteboard plan

1. **First 30 seconds.** Draw a planner, a supplier message and an ERP PO with different dates. Ask whether the operating objective is avoiding missed deadlines, reducing lateness or protecting the worst case.
2. **Next 45 seconds.** Trace PO → pedal → bicycle model → order. Draw a boundary around the snapshot. Put the hidden receipt date on the simulator side.
3. **Next 45 seconds.** Calculate the marginal value of expediting. The combined action saves 68.4 more expected order-days than resequencing. At $5 per day that justifies up to $342, below the $350 quote.
4. **Next 30 seconds.** Draw pending → approved → executed. Show the lock, stale-day check and transaction. A second execution request returns the same result.
5. **Last 30 seconds.** Explain the wrong-ETA test. Ask what data would let a planner trust the scenario weights.

## Technical trade-offs to defend

### Why simulate the customer?

It makes the same incident repeatable and lets me observe what would happen if the planner waited. I can deliberately change the supplier claim while holding actual delivery fixed. The trade-off is external validity. I have no evidence about user adoption, supplier behavior or realized commercial savings. I would seek a planner for a shadow pilot before building more features.

### Why a linear classifier instead of an LLM?

The task is narrow. Two dates can refer to an old promise, a revised arrival or dispatch. A small local model makes sentence-level decisions easy to inspect and avoids sending email content out of the app. It uses 50 synthetic phrases and strict rules. There is no representative held-out mailbox benchmark. I would test a structured-output LLM on anonymized, labeled messages if coverage proved inadequate. Both approaches would still need PO validation and an abstention path.

**Show** [classifier](../backend/investigate.py) and [negative tests](../tests/integration_agent.py).

### Why store a graph in PostgreSQL?

The day-three graph contains 269 entities and 649 relationships. At that size, retrieving a complete point-in-time document makes investigations easy to reproduce. Storage grows with each snapshot and neighborhood queries scan the edges. I would measure snapshot size, ingest time and query latency before moving to normalized temporal edges or a specialized graph store.

### How do you know the forecast did not see the answer?

The forecast reads a saved report and an exact graph version. It checks the observed prefix and emits dates before the evaluator generates truth. The incorrect-ETA experiment makes leakage easier to detect. The logical separation still shares infrastructure. In production I would use separate database roles, source access controls and timestamped feature availability.

### Why enumerate plans instead of using a solver?

There are three binary choices in the demo, giving eight combinations. I can replay and explain every one. The sequencing rule is greedy, so I cannot claim a global optimum. Multiple lines, setup times, split receipts and priority tiers would justify a constraint solver. I would compare it against the existing heuristic on identical incidents under a fixed planning time budget.

### What if the database fails after inventory is consumed?

The treatment branch, ERP postings and execution event share one transaction. The rollback test deliberately fails the audit write and verifies that no branch remains. Concurrent requests serialize on the decision row. An external ERP call would cross that transaction boundary. I would add an outbox, a stable remote idempotency key, retries and reconciliation for unknown results.

**Show** [execution](../backend/execution.py) and [rollback and concurrency tests](../tests/integration_approval.py).

### How would you handle a client who disagrees with the recommendation?

I would ask which assumption they reject. In this example an $8 change in the rush quote can erase the expected-cost advantage. A planner prioritizing worst-case cost can reasonably choose a different action. I would capture their reason, test it against past incidents and keep the final decision visible in the audit trail.

### What would you harden first?

The reviewer key is local and the audit actor is the host account. That is inadequate for a multi-user deployment. I would start with individual identity, explicit permissions, separation of requester and reviewer, a trusted supplier channel and independently retained audit records. I would also add data freshness monitoring before allowing external writes.

## Claims to keep precise

| Say | Avoid claiming |
| --- | --- |
| “188 open completion dates matched across four correct-ETA simulations.” | General prediction accuracy at a real plant |
| “The simulator measured $10 of savings under illustrative fees.” | Verified business ROI |
| “The engine ranked eight policies under four assumed arrival dates.” | Globally optimal scheduling or learned probabilities |
| “I built and deployed a local prototype.” | A customer rollout or enterprise identity system |

**Résumé bullet**

Built a FastAPI, PostgreSQL and React manufacturing simulator that traces supplier delays to customer orders, evaluates eight recovery policies and executes approved plans on isolated factory copies. Tested forecast sensitivity, transaction rollback and concurrent retries.
