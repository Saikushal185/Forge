"""Order-based material availability projection from a frozen ontology snapshot."""
from collections import Counter, defaultdict
from datetime import date, timedelta

DAY = timedelta(days=1)
CAPACITY = 20  # Mock plant's published daily limit, whole orders only.


def plan(orders, recipes, opening, start, po, arrival):
    # FIFO allows prefix demand to determine each order's earliest feasible day.
    required = Counter()
    finished, blocked = {}, []
    built = Counter()
    slot = start
    for order in orders:
        units = order["units"]
        if not 0 < units <= CAPACITY or not recipes[order["model"]]:
            raise ValueError("Order exceeds capacity or lacks an assembly recipe")
        if built[slot] + units > CAPACITY:
            slot += DAY
        for part, qty in recipes[order["model"]].items():
            required[part] += qty * units
            if required[part] <= opening[part]:
                continue
            if part != po["part"] or required[part] > opening[part] + po["units"]:
                raise ValueError(f"Insufficient supply for part {part}")
            while slot < arrival:
                blocked.append(slot)
                slot += DAY
        built[slot] += units
        finished[order["order_id"]] = slot
    return finished, blocked, built


def forecast(record, graph, penalty_cents=None):
    status, nodes = graph["status"], graph["nodes"]
    report = record["report"]
    if (record["run_id"] != status["id"] or record["elapsed"] != status["elapsed"]
            or report["outcome"] != "supplier_delay" or not record["incident_id"]):
        raise ValueError("Expected a verified delay and its matching run and snapshot")
    purchases = [n for n in nodes.values() if n["source"] == "purchase-orders"]
    if purchases != [report["erp"]["purchase"]] or purchases[0]["received"]:
        raise ValueError("Requires one matching open purchase order")
    po = purchases[0]
    promised = date.fromisoformat(po["expected"])
    arrival = date.fromisoformat(report["revised_arrival"])
    if not 1 <= (arrival-promised).days <= 365:
        raise ValueError("Delay outside the supported 1–365 day range")
    if penalty_cents is not None and penalty_cents < 0:
        raise ValueError("Negative penalty")

    recipes = defaultdict(dict)
    for e in graph["edges"]:
        if e["relation"] == "requires":
            model, part = nodes[e["start"]]["model"], nodes[e["end"]]["part"]
            recipes[model][part] = e["quantity"]
    opening = {n["part"]: n["delta"] for n in nodes.values() if n.get("reference") == "OPENING"}
    orders = sorted((n for n in nodes.values() if n["source"] == "orders"),
                    key=lambda o: (o["due"], o["order_id"]))
    observations = sorted((n for n in nodes.values() if n["source"] == "production"),
                          key=lambda d: d["date"])
    if status["finished"] or len(observations) != status["elapsed"]:
        raise ValueError("Incomplete or closed snapshot")
    cutoff = date.fromisoformat(status["next_day"])
    start = cutoff - DAY * status["elapsed"]
    if arrival < cutoff:
        raise ValueError("Revised ETA has passed without receipt. Investigate again.")
    args = orders, recipes, opening, start, po
    base, base_blocks, normal = plan(*args, promised)
    revised, blocks, output = plan(*args, arrival)
    for i, actual in enumerate(observations):
        d = start + DAY*i
        if (d.isoformat() != actual["date"] or output[d] != actual["bikes_built"]
                or actual["blocked_part"] != (po["part"] if d in blocks else None)):
            raise ValueError("Observed production conflicts with the plant model")

    rows = []
    for o in orders:
        key = o["order_id"]
        due = date.fromisoformat(o["due"])
        before, after = base[key], revised[key]
        if o["completed"] != (after.isoformat() if after < cutoff else None):
            raise ValueError("Completion history conflicts with the plant model")
        extra = (max(due, after) - max(due, before)).days
        rows.append(dict(order=key, model=o["model"], units=o["units"], due=o["due"],
                         baseline=before.isoformat(), incident=after.isoformat(),
                         observed_completion=after < cutoff, already_overdue=due < cutoff and after >= cutoff,
                         slipped=after > before, newly_late=before <= due < after,
                         added_late_days=extra, delay_days=(after-before).days))
    added = sum(r["added_late_days"] for r in rows)
    daily = []
    for offset in range((max(revised.values()) - start).days + 1):
        d = start + DAY*offset
        daily.append(dict(date=d.isoformat(), observed=d < cutoff, baseline_bikes=normal[d],
                          incident_bikes=output[d], blocked=d in blocks, baseline_blocked=d in base_blocks))
    summary = dict(orders=len(rows), open_orders=sum(not r["observed_completion"] for r in rows),
                   already_overdue=sum(r["already_overdue"] for r in rows),
                   baseline_late=sum(r["baseline"] > r["due"] for r in rows),
                   incident_late=sum(r["incident"] > r["due"] for r in rows),
                   newly_late=sum(r["newly_late"] for r in rows),
                   slipped=sum(r["slipped"] for r in rows), added_late_order_days=added,
                   blocked_days=len(blocks), baseline_blocked_days=len(base_blocks),
                   observed_blocked_days=sum(d < cutoff for d in blocks),
                   forecast_blocked_days=sum(d >= cutoff for d in blocks),
                   zero_output_blocked_days=sum(output[d] == 0 for d in blocks),
                   finish_slip_days=(max(revised.values()) - max(base.values())).days,
                   penalty_cents_per_order_day=penalty_cents,
                   incremental_penalty_cents=None if penalty_cents is None else penalty_cents * added)
    return dict(run_id=record["run_id"], incident_id=record["incident_id"], report_id=record["id"],
                elapsed=status["elapsed"], forecast_from=cutoff.isoformat(), po=po["po"],
                expected=po["expected"], revised=report["revised_arrival"], capacity=CAPACITY,
                summary=summary, orders=rows, daily=daily)
