"""Enumerate first-stage decisions. Dispatch only against stock actually received."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

DAY = timedelta(days=1)


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    offset_days: int = Field(ge=-365, le=365)
    weight: int = Field(ge=1, le=10000)


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    cases: list[Case] = Field(default_factory=lambda: [
        Case(offset_days=k, weight=w) for k,w in [(-2,20),(0,50),(3,20),(12,10)]
    ], min_length=1, max_length=30)
    objective: Literal["expected_cost", "worst_cost", "max_regret"] = "expected_cost"
    penalty_cents: int | None = Field(None, ge=0, le=100000000)
    expedite_fee_cents: int = Field(35000, ge=0, le=100000000)
    expedite_days: int = Field(2, ge=1, le=365)
    resequence_fee_cents: int = Field(5000, ge=0, le=100000000)
    budget_cents: int | None = Field(None, ge=0, le=1000000000)

    @model_validator(mode="after")
    def distinct(self):
        if len({c.offset_days for c in self.cases}) != len(self.cases):
            raise ValueError("Duplicate arrival offsets")
        return self


def prepare(p, graph):
    status, nodes = graph["status"], graph["nodes"]
    if (status["id"], status["elapsed"], status["next_day"]) != (
            p["run_id"], p["elapsed"], p["forecast_from"]):
        raise ValueError("Prediction and ontology versions differ")
    po = nodes["purchase:" + p["po"]]
    if po["received"] or po["expected"] != p["expected"]:
        raise ValueError("Requires matching open purchase")
    part = po["part"]
    stock = {v["part"]:v["units"] for v in nodes.values() if v["source"] == "inventory"}
    recipes = defaultdict(dict)
    offers = []
    for e in graph["edges"]:
        if e["relation"] == "requires":
            recipes[nodes[e["start"]]["model"]][nodes[e["end"]]["part"]] = e["quantity"]
        if e["relation"] == "offers" and e["part"] == part and e["vendor"] != po["vendor"]:
            offers.append(e)
    orders = []
    for row in p["orders"]:
        item = nodes["order:" + row["order"]]
        if (item["completed"] is not None) != row["observed_completion"] or any(
                item[k] != row[k] for k in ("due","model","units")):
            raise ValueError("Order state differs from prediction")
        if row["observed_completion"]:
            continue
        recipe = recipes[row["model"]]
        if not recipe or not 0 < row["units"] <= p["capacity"]:
            raise ValueError("Missing recipe or order exceeds daily capacity")
        orders.append(dict(key=row["order"], size=row["units"], due=date.fromisoformat(row["due"]),
                           parts={k:q*row["units"] for k,q in recipe.items()}))
    orders.sort(key=lambda o:(o["due"], o["key"]))
    if not orders:
        raise ValueError("No remaining orders")
    return dict(orders=orders, stock=stock, po=po, offers=offers, capacity=p["capacity"],
                start=date.fromisoformat(p["forecast_from"]), eta=date.fromisoformat(p["revised"]))


def dispatch(plant, arrival, backup=None, resequence=False):
    queue = plant["orders"].copy()
    stock = plant["stock"].copy()
    part = plant["po"]["part"]
    receipts = Counter({arrival:plant["po"]["units"]})
    if backup:
        receipts[date.fromisoformat(backup["arrival"])] += backup["units"]
    day = plant["start"]
    limit = max(receipts) + len(queue)*DAY
    completed = {}
    blocked = 0
    while queue:
        if day > limit:
            raise ValueError("Cannot fulfil remaining orders with available supply")
        stock[part] += receipts[day]
        space = plant["capacity"]
        while queue and space:
            selected = None
            # Preserve due-date priority. Only skip an order when it cannot fit.
            for i,o in enumerate(queue):
                if o["size"] <= space and all(stock[k] >= q for k,q in o["parts"].items()):
                    selected = i
                    break
                if not resequence:
                    break
            if selected is None:
                if queue[0]["size"] <= space and stock[part] < queue[0]["parts"].get(part,0):
                    blocked += 1
                break
            chosen = queue.pop(selected)
            for k,q in chosen["parts"].items():
                stock[k] -= q
            space -= chosen["size"]
            completed[chosen["key"]] = day
        day += DAY
    return completed, blocked


def optimize(p, graph, policy):
    plant = prepare(p, graph)
    start, eta, part = plant["start"], plant["eta"], plant["po"]["part"]
    check, blocks = dispatch(plant, eta)
    if (any(check[r["order"]].isoformat() != r["incident"] for r in p["orders"]
            if not r["observed_completion"]) or blocks != p["summary"]["forecast_blocked_days"]):
        raise ValueError("Wait schedule failed Phase 5 parity check")
    penalty = policy.penalty_cents
    origin = "request"
    if penalty is None:
        penalty = p["summary"]["penalty_cents_per_order_day"]
        origin = "prediction"
    if penalty is None:
        penalty, origin = 500, "illustrative"
    gap = max(0, sum(o["parts"].get(part,0) for o in plant["orders"]) - plant["stock"][part])
    excluded, backups = [], [None]
    for offer in plant["offers"]:
        units = max(gap, offer["minimum"])
        if not gap or units > offer["maximum"]:
            excluded.append(dict(strategy=f"backup-{offer['vendor']}", reason="No gap or exceeds maximum"))
            continue
        cost = int((Decimal(str(offer["price"]))*100*units).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        backups.append(dict(vendor=offer["vendor"], name=offer["name"], units=units,
                            arrival=(start+offer["lead_days"]*DAY).isoformat(), cost_cents=cost))
    arrivals = [(eta+c.offset_days*DAY, c.weight) for c in policy.cases]
    if "cases" not in policy.model_fields_set:
        arrivals = [(d,w) for d,w in arrivals if d >= start]
    if min(d for d,_ in arrivals) < start:
        raise ValueError("Arrival precedes forecast. Remove incompatible offsets.")
    total = sum(w for _,w in arrivals)
    rows, waiting_dates = [], {}
    already = sum(max(0,(start-o["due"]).days) for o in plant["orders"])
    for backup in backups:
        for rush in (False, True):
            for reorder in (False, True):
                names = ([f"backup-{backup['vendor']}"] if backup else [])
                if rush:
                    names.append("expedite")
                if reorder:
                    names.append("resequence")
                name = "+".join(names) or "wait"
                fee = ((backup["cost_cents"] if backup else 0) + rush*policy.expedite_fee_cents
                       + reorder*policy.resequence_fee_cents)
                if policy.budget_cents is not None and fee > policy.budget_cents:
                    excluded.append(dict(strategy=name,reason="Above budget",fee_cents=fee))
                    continue
                outcomes = []
                for original, weight in arrivals:
                    actual = min(original, max(start+DAY, original-policy.expedite_days*DAY)) if rush else original
                    dates, blocked = dispatch(plant, actual, backup, reorder)
                    if name == "wait":
                        waiting_dates[original] = dates
                    delta = {key:(d-waiting_dates[original][key]).days for key,d in dates.items()}
                    late = [max(0,(dates[o["key"]]-o["due"]).days) for o in plant["orders"]]
                    remaining = sum(late)-already
                    outcomes.append(dict(supplier_eta=original.isoformat(), effective_eta=actual.isoformat(),
                                         weight=weight, future_late_order_days=remaining,
                                         late_open_orders=sum(v>0 for v in late), blocked_days=blocked,
                                         earlier_orders=sum(v<0 for v in delta.values()),
                                         later_orders=sum(v>0 for v in delta.values()),
                                         schedule=[dict(order=k, completion=d.isoformat(),
                                                        change_days=delta[k]) for k,d in dates.items()],
                                         finish=max(dates.values()).isoformat(),
                                         cost_cents=fee+penalty*remaining))
                rows.append(dict(strategy=name, fee_cents=fee, backup=backup, scenarios=outcomes))
    wait = rows[0]["scenarios"]
    for i, (_,weight) in enumerate(arrivals):
        best = min(row["scenarios"][i]["cost_cents"] for row in rows)
        for row in rows:
            outcome = row["scenarios"][i]
            outcome["regret_cents"] = outcome["cost_cents"]-best
            outcome["saved_order_days"] = wait[i]["future_late_order_days"]-outcome["future_late_order_days"]
    for row in rows:
        scenarios = row["scenarios"]
        def mean(key):
            return sum(s[key]*s["weight"] for s in scenarios)/total
        row.update(expected_cost_cents=mean("cost_cents"),
                   worst_cost_cents=max(s["cost_cents"] for s in scenarios),
                   max_regret_cents=max(s["regret_cents"] for s in scenarios),
                   expected_saved_order_days=mean("saved_order_days"),
                   expected_future_late_order_days=mean("future_late_order_days"),
                   expected_blocked_days=mean("blocked_days"),
                   expected_savings_cents=round(sum((w["cost_cents"]-s["cost_cents"])*s["weight"]
                       for w,s in zip(wait,scenarios))/total, 4))
    rows.sort(key=lambda r:(r[policy.objective+"_cents"],r["expected_cost_cents"],r["fee_cents"],
                            r["strategy"]!="wait",r["strategy"]))
    inputs = policy.model_dump()
    inputs["cases"] = [dict(offset_days=(d-eta).days, weight=w) for d,w in arrivals]
    return dict(prediction_id=p["id"], run_id=p["run_id"], elapsed=p["elapsed"], as_of=p["forecast_from"],
                po=p["po"], penalty_cents=penalty, penalty_source=origin, policy=inputs,
                accrued_open_order_days=already, shortfall=gap, recommendation=rows[0]["strategy"],
                strategies=rows, excluded=excluded)
