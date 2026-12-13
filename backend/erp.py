"""Local mock ERP. Each run owns an independent simulated plant."""
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.adventureworks import ROOT, SUPPLIER, PEDAL
from backend.local_pg import dsn
from backend.simulate import scenario, day, tick, PROMISED, DELIVERY


def connect():
    return psycopg.connect(dsn(), row_factory=dict_row, options="-c search_path=forge")


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute((ROOT / "backend" / "erp.sql").read_text())
    yield


app = FastAPI(title="Forge | Apex Cycles ERP", lifespan=lifespan)


class Scenario(BaseModel, extra="forbid"):
    seed: int = Field(42, ge=0, le=2**63-1)
    delay: int = Field(5, ge=0, le=365)


class Advance(BaseModel, extra="forbid"):
    expected_elapsed: int = Field(ge=0, description="Current elapsed value. Stale requests return 409.")
    days: int = Field(1, ge=1, le=420)


def lookup(db, run_id, lock=False):
    query = "SELECT * FROM runs WHERE id=%s" + (" FOR UPDATE" if lock else "")
    row = db.execute(query, (run_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Unknown run")
    return row


def public(row):
    return dict(id=row["id"], elapsed=row["elapsed"], finished=row["finished"],
                next_day=None if row["finished"] else day(row["elapsed"]))


@app.get("/health")
def health():
    with connect() as db:
        db.execute("SELECT 1 FROM runs LIMIT 1")
    return {"status": "ok"}


@app.post("/runs", status_code=201, tags=["Simulator"])
def create(config: Scenario):
    names, bom, suppliers, orders, stock = scenario(config.seed)
    rid = uuid4()
    vendor = next(v for v in suppliers if v["vendor"] == SUPPLIER)
    with connect() as db, db.cursor() as cur:
        cur.execute("INSERT INTO runs(id,seed,delay) VALUES (%s,%s,%s)", (rid, config.seed, config.delay))
        cur.executemany("INSERT INTO inventory VALUES (%s,%s,%s,%s)",
                        [(rid,p,names[p],q) for p,q in stock.items()])
        cur.executemany("INSERT INTO movements VALUES (%s,%s,%s,'OPENING',%s)",
                        [(rid,day(0),p,q) for p,q in stock.items()])
        cur.executemany("INSERT INTO bom VALUES (%s,%s,%s,%s,%s)",
                        [(rid,m,names[m],p,q) for m,parts in bom.items() for p,q in parts.items()])
        cur.executemany("INSERT INTO suppliers VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        [(rid,v["vendor"],v["name"],PEDAL,v["lead_days"],v["price"],
                          v["minimum"],v["maximum"]) for v in suppliers])
        cur.execute("INSERT INTO purchase_orders VALUES (%s,'PO-4821',%s,%s,%s,%s,%s,NULL)",
                    (rid,SUPPLIER,PEDAL,DELIVERY,day(PROMISED-vendor["lead_days"]),day(PROMISED)))
        cur.executemany("INSERT INTO orders VALUES (%s,%s,%s,%s,%s,NULL)",
                        [(rid,o["order"],o["model"],o["units"],o["due"]) for o in orders])
        return public(lookup(db, rid))


@app.get("/runs", tags=["Simulator"])
def runs():
    with connect() as db:
        return [public(r) for r in db.execute("SELECT * FROM runs ORDER BY created DESC")]


@app.get("/runs/{run_id}", tags=["Simulator"])
def status(run_id: UUID):
    with connect() as db:
        return public(lookup(db, run_id))


@app.post("/runs/{run_id}/advance", tags=["Simulator"])
def advance(run_id: UUID, request: Advance):
    """Commit a whole batch or roll back. Stop early when production finishes."""
    with connect() as db, db.cursor() as cur:
        run = lookup(db, run_id, lock=True)
        t = run["elapsed"]
        if t != request.expected_elapsed or run["finished"]:
            raise HTTPException(409, "Run advanced or finished. Read its current status.")
        def read(query):
            return db.execute(query, (run_id,)).fetchall()

        stock = {r["part"]: r["units"] for r in read("SELECT * FROM inventory WHERE run_id=%s")}
        bom = {}
        for r in read("SELECT * FROM bom WHERE run_id=%s ORDER BY part"):
            bom.setdefault(r["model"], {})[r["part"]] = r["quantity"]
        queue = [dict(order=r["order_id"], model=r["model"], units=r["units"], due=r["due"].isoformat())
                 for r in read("SELECT * FROM orders WHERE run_id=%s AND completed IS NULL ORDER BY due,order_id")]
        pending = {o["order"]: o for o in queue}
        moves = []
        finished = False
        for _ in range(request.days):
            done = {}
            log = tick(bom, queue, stock, t, run["delay"], done)
            if log["pedals_received"]:
                cur.execute("UPDATE purchase_orders SET received=%s WHERE run_id=%s AND po='PO-4821'",
                            (day(t), run_id))
                moves.append((run_id,day(t),PEDAL,"PO-4821",log["pedals_received"]))
            for key in done:
                order = pending[key]
                cur.execute("UPDATE orders SET completed=%s WHERE run_id=%s AND order_id=%s",
                            (day(t), run_id, key))
                moves.extend((run_id,day(t),p,key,-q*order["units"])
                             for p,q in bom[order["model"]].items())
            cur.execute("""INSERT INTO production VALUES (%(rid)s,%(date)s,%(pedals_received)s,
                        %(bikes_built)s,%(pedals_remaining)s,%(blocked_part)s,%(open_orders)s,%(overdue)s)""",
                        dict(log, rid=run_id))
            t += 1
            finished = not queue and t > PROMISED + run["delay"]
            if finished:
                break
        if moves:
            cur.executemany("INSERT INTO movements VALUES (%s,%s,%s,%s,%s)", moves)
        cur.executemany("UPDATE inventory SET units=%s WHERE run_id=%s AND part=%s",
                        [(q,run_id,p) for p,q in stock.items()])
        cur.execute("UPDATE runs SET elapsed=%s,finished=%s WHERE id=%s", (t,finished,run_id))
        return public(lookup(db, run_id))


def register_view(resource, query):
    def records(run_id: UUID):
        with connect() as db:
            lookup(db, run_id)
            return db.execute(query, (run_id,)).fetchall()
    app.get("/runs/{run_id}/" + resource, name=resource, tags=["ERP"])(records)


register_view("inventory", "SELECT * FROM inventory WHERE run_id=%s ORDER BY part")
register_view("bom", "SELECT * FROM bom WHERE run_id=%s ORDER BY model,part")
register_view("suppliers", "SELECT * FROM suppliers WHERE run_id=%s ORDER BY vendor")
register_view("orders", "SELECT * FROM orders WHERE run_id=%s ORDER BY due,order_id")
register_view("purchase-orders", "SELECT * FROM purchase_orders WHERE run_id=%s ORDER BY po")
register_view("production", "SELECT * FROM production WHERE run_id=%s ORDER BY date")
register_view("movements", "SELECT * FROM movements WHERE run_id=%s ORDER BY posted,reference,part")
