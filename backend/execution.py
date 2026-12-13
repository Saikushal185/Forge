"""Run a saved recovery policy on a transactional copy of an ERP plant."""
from datetime import date
from uuid import uuid4

from fastapi import HTTPException
from backend.simulate import tick, START, PROMISED, PEDAL, day


COPY = {
    "inventory":"part,name,units",
    "bom":"model,name,part,quantity",
    "suppliers":"vendor,name,part,lead_days,price,minimum,maximum",
    "purchase_orders":"po,vendor,part,units,ordered,expected,received",
    "orders":"order_id,model,units,due,completed",
    "movements":"posted,part,reference,delta",
    "production":"date,pedals_received,bikes_built,pedals_remaining,blocked_part,open_orders,overdue",
}


def execute(db, run, plan):
    source, t = run["id"], run["elapsed"]
    def rows(table):
        return db.execute(f"SELECT * FROM {table} WHERE run_id=%s", (source,)).fetchall()

    inventory = {r["part"]:r["units"] for r in rows("inventory")}
    bom = {}
    for item in rows("bom"):
        bom.setdefault(item["model"], {})[item["part"]] = item["quantity"]
    orders = sorted([dict(order=r["order_id"], model=r["model"], units=r["units"],
                          due=r["due"].isoformat()) for r in rows("orders") if not r["completed"]],
                    key=lambda r:(r["due"], r["order"]))
    pending = {o["order"]:o for o in orders}
    pos = rows("purchase_orders")
    if len(pos) != 1 or pos[0]["po"] != plan["po"] or pos[0]["received"] or not orders:
        raise HTTPException(409, "Purchase or order state changed")
    po = pos[0]
    # The private simulated arrival is consulted only at execution, never during planning.
    original = PROMISED + run["delay"]
    expedited = min(original, max(t+1, original-plan["expedite_days"]))
    if original < t:
        raise HTTPException(409, "Supplier arrival already passed")
    backup = plan["backup"]
    branch = uuid4()
    db.execute("INSERT INTO runs(id,seed,delay,elapsed) VALUES (%s,%s,%s,%s)",
               (branch, run["seed"], run["delay"], t))
    for table,cols in COPY.items():
        db.execute(f"INSERT INTO {table}(run_id,{cols}) SELECT %s,{cols} FROM {table} WHERE run_id=%s",
                   (branch,source))
    receipts = [(expedited,po["po"],po["units"])]
    if backup:
        arrival = date.fromisoformat(backup["arrival"])
        backup_id = "PO-BACKUP-" + str(backup["vendor"])
        db.execute("INSERT INTO purchase_orders VALUES (%s,%s,%s,%s,%s,%s,%s,NULL)",
                   (branch,backup_id,backup["vendor"],PEDAL,backup["units"],day(t),arrival))
        receipts.append(((arrival-START).days,backup_id,backup["units"]))

    def replay(intervene):
        queue, stock, complete = orders.copy(), inventory.copy(), {}
        shipments = receipts if intervene else [(original,po["po"],po["units"])]
        last = max(d for d,_,_ in shipments)
        logs, movements = [], []
        for current in range(t, last+len(orders)+2):
            count = 0
            for when,ref,units in shipments:
                if current == when:
                    count += units
                    movements.append((branch,day(current),PEDAL,ref,units))
            finished = {}
            log = tick(bom,queue,stock,current,run["delay"],finished,receipt=count,
                       resequence=intervene and plan["resequence"])
            logs.append(log)
            complete.update(finished)
            for key in finished:
                order = pending[key]
                movements.extend((branch,day(current),part,key,-qty*order["units"])
                                 for part,qty in bom[order["model"]].items())
            if not queue and current >= last:
                break
        if queue:
            raise HTTPException(409, "Unable to finish with available materials")

        if intervene:
            with db.cursor() as cur:
                cur.executemany("UPDATE purchase_orders SET received=%s WHERE run_id=%s AND po=%s",
                                [(day(d),branch,ref) for d,ref,_ in shipments])
                cur.executemany("UPDATE orders SET completed=%s WHERE run_id=%s AND order_id=%s",
                                [(d,branch,key) for key,d in complete.items()])
                cur.executemany("UPDATE inventory SET units=%s WHERE run_id=%s AND part=%s",
                                [(q,branch,k) for k,q in stock.items()])
                cur.executemany("INSERT INTO movements VALUES (%s,%s,%s,%s,%s)",movements)
                cur.executemany("""INSERT INTO production VALUES (%(rid)s,%(date)s,%(pedals_received)s,
                    %(bikes_built)s,%(pedals_remaining)s,%(blocked_part)s,%(open_orders)s,%(overdue)s)""",
                    [dict(log,rid=branch) for log in logs])
                cur.execute("UPDATE runs SET elapsed=%s,finished=true WHERE id=%s",(current+1,branch))
        late = [(date.fromisoformat(d)-date.fromisoformat(max(day(t),pending[k]["due"]))).days
                for k,d in complete.items()]
        future = sum(max(0,v) for v in late)
        return dict(finish=max(complete.values()),future_late_order_days=future,
                    late_orders=sum(d>pending[k]["due"] for k,d in complete.items()),
                    blocked_days=sum(bool(log["blocked_part"]) for log in logs),
                    cost_cents=future*plan["penalty_cents"]+(plan["fee_cents"] if intervene else 0)),complete

    wait, baseline = replay(False)
    actual, treated = replay(True)
    return dict(branch_id=str(branch), wait=wait, actual=actual,
                original_arrival=day(original), effective_arrival=day(expedited),
                saved_order_days=wait["future_late_order_days"]-actual["future_late_order_days"],
                savings_cents=wait["cost_cents"]-actual["cost_cents"],
                earlier=sum(treated[k]<baseline[k] for k in treated),
                later=sum(treated[k]>baseline[k] for k in treated),
                orders=[dict(order=k,wait=baseline[k],actual=treated[k]) for k in baseline])
