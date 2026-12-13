"""Build an ERP graph from a single consistent set of public API responses."""
from collections import Counter, defaultdict
from datetime import date
from uuid import UUID

import httpx
from pydantic import BaseModel, ConfigDict, NonNegativeInt, PositiveInt, TypeAdapter


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: UUID


class Component(Record):
    part: PositiveInt
    name: str
    units: NonNegativeInt


class Assembly(Record):
    model: PositiveInt
    name: str
    part: PositiveInt
    quantity: PositiveInt


class Offer(Record):
    vendor: PositiveInt
    name: str
    part: PositiveInt
    lead_days: NonNegativeInt
    price: float
    minimum: PositiveInt
    maximum: PositiveInt


class Purchase(Record):
    po: str
    vendor: PositiveInt
    part: PositiveInt
    units: PositiveInt
    ordered: date
    expected: date
    received: date | None


class Order(Record):
    order_id: str
    model: PositiveInt
    units: PositiveInt
    due: date
    completed: date | None


class Production(Record):
    date: date
    pedals_received: NonNegativeInt
    bikes_built: NonNegativeInt
    pedals_remaining: NonNegativeInt
    blocked_part: PositiveInt | None
    open_orders: NonNegativeInt
    overdue: NonNegativeInt


class Movement(Record):
    posted: date
    part: PositiveInt
    reference: str
    delta: int


class Status(BaseModel):
    id: UUID
    elapsed: NonNegativeInt
    finished: bool
    next_day: date | None


RESOURCES = {"inventory": Component, "bom": Assembly, "suppliers": Offer,
             "purchase-orders": Purchase, "orders": Order, "production": Production,
             "movements": Movement}


class ChangingRun(Exception):
    pass


def extract(client: httpx.Client, rid: UUID):
    def fetch(suffix=""):
        return client.get(f"/runs/{rid}" + suffix).raise_for_status().json()

    for _ in range(3):
        before = Status.model_validate(fetch())
        raw = {key: fetch("/" + key) for key in RESOURCES}
        if before == Status.model_validate(fetch()):
            if before.id != rid:
                raise ValueError("Unexpected ERP run")
            return build(before, raw)
    raise ChangingRun("ERP advanced during three reads. Sync again.")


def build(status, raw):
    nodes, edges = {}, []
    seen = set()

    def rows(resource):
        for row in TypeAdapter(list[RESOURCES[resource]]).validate_python(raw[resource]):
            if row.run_id != status.id:
                raise ValueError("Mixed ERP runs")
            yield row

    def node(key, source, attrs, shared=False):
        value = dict(source=source, **attrs)
        if key in nodes and (not shared or nodes[key] != value):
            raise ValueError(f"Duplicate or conflicting {key}")
        nodes[key] = value

    def edge(a, relation, b, **attrs):
        key = (a, relation, b)
        if a not in nodes or b not in nodes or key in seen:
            raise ValueError(f"Invalid link {key}")
        seen.add(key)
        edges.append(dict(start=a, relation=relation, end=b, **attrs))

    def fields(row):
        return row.model_dump(mode="json", exclude={"run_id"})

    balances = {}
    for c in rows("inventory"):
        node(f"component:{c.part}", "inventory", fields(c))
        balances[c.part] = c.units
    quantities = defaultdict(dict)
    for a in rows("bom"):
        key = f"product:{a.model}"
        node(key, "bom", dict(name=a.name, model=a.model), shared=True)
        edge(key, "requires", f"component:{a.part}", quantity=a.quantity)
        quantities[a.model][a.part] = a.quantity
    for s in rows("suppliers"):
        key = f"supplier:{s.vendor}"
        node(key, "suppliers", dict(name=s.name, vendor=s.vendor), shared=True)
        edge(key, "offers", f"component:{s.part}", **fields(s))

    expected = {}
    for p in rows("purchase-orders"):
        key = f"purchase:{p.po}"
        node(key, "purchase-orders", fields(p))
        supplier, part = f"supplier:{p.vendor}", f"component:{p.part}"
        if (supplier, "offers", part) not in seen:
            raise ValueError("Purchase has no matching supplier offer")
        edge(key, "placed_with", supplier)
        edge(key, "replenishes", part)
        if p.received:
            expected[p.po, p.part] = (p.received, p.units)

    orders = list(rows("orders"))
    for o in orders:
        key = f"order:{o.order_id}"
        node(key, "orders", fields(o))
        edge(key, "requests", f"product:{o.model}")
        if o.completed:
            for part, quantity in quantities[o.model].items():
                expected[o.order_id, part] = (o.completed, -quantity * o.units)

    days = sorted(rows("production"), key=lambda r: r.date)
    if len(days) != status.elapsed or not balances or not orders:
        raise ValueError("Incomplete ERP snapshot")
    for d in days:
        key = f"day:{d.date}"
        node(key, "production", fields(d))
        if d.blocked_part:
            edge(key, "blocked_by", f"component:{d.blocked_part}")
        if d.bikes_built != sum(o.units for o in orders if o.completed == d.date):
            raise ValueError("Production and completed orders disagree")
    if days and days[-1].open_orders != sum(o.completed is None for o in orders):
        raise ValueError("Open order count mismatch")

    ledger = Counter()
    openings = set()
    for m in rows("movements"):
        key = f"movement:{m.reference}:{m.part}"
        node(key, "movements", fields(m))
        edge(key, "changes", f"component:{m.part}")
        ledger[m.part] += m.delta
        if m.reference == "OPENING":
            openings.add(m.part)
        else:
            if expected.pop((m.reference, m.part), None) != (m.posted, m.delta):
                raise ValueError("Unexpected inventory transaction")
            kind = "purchase" if m.delta > 0 else "order"
            edge(key, "references", f"{kind}:{m.reference}")
            edge(key, "posted_on", f"day:{m.posted}")
    if expected or openings != balances.keys() or dict(ledger) != balances:
        raise ValueError("Stock ledger does not reconcile")
    return dict(status=status.model_dump(mode="json"), nodes=nodes, edges=edges,
                counts=dict(Counter(k.split(":")[0] for k in nodes)))


def trace(graph, po):
    """Trace a specific PO through its part, not all parts offered by its vendor."""
    nodes = graph["nodes"]
    purchase = nodes[f"purchase:{po}"]
    part = f"component:{purchase['part']}"
    component = nodes[part]
    requires = {e["start"]: e["quantity"] for e in graph["edges"]
                if e["relation"] == "requires" and e["end"] == part}
    offers = [e for e in graph["edges"] if e["relation"] == "offers" and e["end"] == part]
    orders = []
    for e in graph["edges"]:
        if e["relation"] != "requests" or e["end"] not in requires:
            continue
        order = nodes[e["start"]]
        if order["completed"] is None:
            orders.append(dict(**order, required_units=order["units"] * requires[e["end"]]))
    orders.sort(key=lambda o: (o["due"], o["order_id"]))
    demand = sum(o["required_units"] for o in orders)
    return dict(purchase=purchase, supplier=nodes[f"supplier:{purchase['vendor']}"],
                component=component, offers=offers, open_order_count=len(orders),
                required_units=demand, uncovered_before_receipts=max(0, demand-component["units"]),
                products=[dict(**nodes[k], units_per_bike=q) for k,q in requires.items()],
                open_orders=orders)
