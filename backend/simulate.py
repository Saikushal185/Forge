"""One plant, one inbound PO, paired daily production runs."""
import argparse
import csv
from datetime import date, timedelta
import json
from random import Random

from backend.adventureworks import ROOT, MODELS, PEDAL, SUPPLIER, catalog

START = date(2027, 1, 4)
CAPACITY = 20
PROMISED = 2  # zero-based day
DELIVERY = 200


def day(offset):
    return (START + timedelta(days=offset)).isoformat()


def orders_for(seed):
    rng = Random(seed)
    return [dict(order=f"SO-{1001+i}", model=rng.choice(MODELS),
                 units=rng.randint(2, 5), due=day(i // 5))
            for i in range(50)]


def tick(bom, queue, stock, t, delay, completed, *, receipt=None, resequence=False):
    if receipt is None:
        receipt = DELIVERY if t == PROMISED + delay else 0
    stock[PEDAL] += receipt
    built = 0
    blocked = None
    while queue:
        index = 0
        if resequence:
            index = next((i for i, candidate in enumerate(queue)
                          if candidate["units"] + built <= CAPACITY and
                          all(stock[p] >= q*candidate["units"]
                              for p,q in bom[candidate["model"]].items())), 0)
        order = queue[index]
        units = order["units"]
        if built + units > CAPACITY:
            break
        parts = bom[order["model"]]
        blocked = next((p for p, q in parts.items() if stock[p] < units * q), None)
        if blocked is not None:
            break
        for p, q in parts.items():
            stock[p] -= q * units
        built += units
        completed[order["order"]] = day(t)
        queue.pop(index)
    return dict(date=day(t), pedals_received=receipt, bikes_built=built,
                      pedals_remaining=stock[PEDAL], blocked_part=blocked,
                      open_orders=len(queue), overdue=sum(o["due"] <= day(t) for o in queue))


def simulate(bom, orders, opening, delay):
    stock = opening.copy()
    queue = sorted(orders, key=lambda o: (o["due"], o["order"]))
    completed, daily = {}, []
    for t in range(PROMISED + delay + len(orders) + 1):
        daily.append(tick(bom, queue, stock, t, delay, completed))
        if not queue and t >= PROMISED + delay:
            return completed, daily
    raise ValueError("Unfulfillable orders. Check capacity and component coverage.")


def compare(orders, baseline, incident):
    results = []
    for o in orders:
        key = o["order"]
        before, after = baseline[key], incident[key]
        due = date.fromisoformat(o["due"])
        extra = (max(due, date.fromisoformat(after)) - max(due, date.fromisoformat(before))).days
        results.append(dict(order=key, due=o["due"], baseline=before, incident=after,
                            added_late_days=extra,
                            slipped=after > before, newly_late=before <= o["due"] < after))
    return results


def table(path, rows):
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def scenario(seed):
    names, bom, suppliers = catalog()
    orders = orders_for(seed)
    opening = {p: 500 for parts in bom.values() for p in parts}
    opening[PEDAL] = 40
    return names, bom, suppliers, orders, opening


def run(seed, delay):
    names, bom, suppliers, orders, opening = scenario(seed)
    supplier = next(v for v in suppliers if v["vendor"] == SUPPLIER)
    folder = ROOT / "runs" / f"seed-{seed}-delay-{delay}"
    customer, truth = folder / "customer", folder / "evaluation"
    for path in (customer, truth):
        path.mkdir(parents=True, exist_ok=True)
    table(customer / "orders.csv", orders)
    table(customer / "inventory.csv", [dict(part=p, name=names[p], units=q)
                                      for p, q in sorted(opening.items())])
    table(customer / "bom.csv", [dict(model=m, name=names[m], part=p, quantity=q)
                                 for m in MODELS for p, q in bom[m].items()])
    table(customer / "pedal_suppliers.csv", suppliers)
    table(customer / "purchase_orders.csv", [dict(po="PO-4821", vendor=SUPPLIER, part=PEDAL,
          units=DELIVERY, ordered=day(PROMISED-supplier["lead_days"]), expected=day(PROMISED))])
    message = (f"From: {supplier['name']} <shipping@vendor1506.example>\n"
               f"Date: {day(0)}\nSubject: PO-4821 delivery update\n\n"
               f"We expect all {DELIVERY} units of {names[PEDAL]} to arrive on "
               f"{day(PROMISED + delay)}. The original delivery date was {day(PROMISED)}.\n")
    (customer / "inbox.txt").write_text(message, encoding="utf-8")

    baseline, normal = simulate(bom, orders, opening, 0)
    incident, disrupted = simulate(bom, orders, opening, delay)
    impact = compare(orders, baseline, incident)
    table(truth / "baseline_daily.csv", normal)
    table(truth / "incident_daily.csv", disrupted)
    table(truth / "impact.csv", impact)
    summary = dict(seed=seed, delay_days=delay, orders=len(orders),
                   baseline_late=sum(r["baseline"] > r["due"] for r in impact),
                   incident_late=sum(r["incident"] > r["due"] for r in impact),
                   newly_late=sum(r["newly_late"] for r in impact),
                   added_late_order_days=sum(r["added_late_days"] for r in impact),
                   slipped=sum(r["slipped"] for r in impact),
                   blocked_days=sum(r["blocked_part"] == PEDAL for r in disrupted))
    report = json.dumps(summary, indent=2)
    (truth / "summary.json").write_text(report + "\n", encoding="utf-8")
    print(report, folder, sep="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--delay", type=int, default=5, help="additional calendar days")
    args = parser.parse_args()
    if not 0 <= args.delay <= 365:
        parser.error("delay must be between 0 and 365 days")
    run(args.seed, args.delay)
