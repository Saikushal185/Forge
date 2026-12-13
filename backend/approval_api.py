"""Approval state is derived from append-only events, serialized on the source run."""
from contextlib import asynccontextmanager
import getpass
import secrets
from typing import Literal
from uuid import uuid4, UUID

from fastapi import FastAPI, HTTPException, Header
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from backend import erp
from backend import recovery_api
from backend.execution import execute
from backend.local_pg import HOME

KEY = HOME.parent / "reviewer.key"


@asynccontextmanager
async def lifespan(app):
    KEY.parent.mkdir(parents=True, exist_ok=True)
    if not KEY.exists():
        with KEY.open("x") as f:
            f.write(secrets.token_urlsafe(24))
    with erp.connect() as db:
        db.execute("""
        CREATE TABLE IF NOT EXISTS decisions (
            id uuid PRIMARY KEY, run_id uuid REFERENCES runs NOT NULL,
            evaluation uuid NOT NULL, plan jsonb NOT NULL, created timestamptz DEFAULT now()
        );
        CREATE TABLE IF NOT EXISTS audit (
            seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, request_id uuid REFERENCES decisions NOT NULL,
            event text NOT NULL, actor text NOT NULL, reason text NOT NULL, outcome jsonb,
            recorded timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(request_id,event)
        );
        CREATE OR REPLACE FUNCTION prevent_history_edits() RETURNS trigger LANGUAGE plpgsql AS
        $$ BEGIN RAISE EXCEPTION 'Forge approval history is append-only'; END $$;
        CREATE OR REPLACE TRIGGER keep_decisions BEFORE UPDATE OR DELETE OR TRUNCATE ON decisions
            FOR EACH STATEMENT EXECUTE FUNCTION prevent_history_edits();
        CREATE OR REPLACE TRIGGER keep_audit BEFORE UPDATE OR DELETE OR TRUNCATE ON audit
            FOR EACH STATEMENT EXECUTE FUNCTION prevent_history_edits();
        """)
    yield


app = FastAPI(title="Forge | Approvals and execution", lifespan=lifespan)


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=2,max_length=500)


class Proposal(Note):
    evaluation: UUID
    strategy: str


def history(db, key):
    request = db.execute("SELECT * FROM decisions WHERE id=%s",(key,)).fetchone()
    if not request:
        raise HTTPException(404,"Request not found")
    events = db.execute("SELECT * FROM audit WHERE request_id=%s ORDER BY seq",(key,)).fetchall()
    return dict(request,events=events,status=events[-1]["event"])


def append(db,key,event,reason,result=None):
    db.execute("INSERT INTO audit(request_id,event,actor,reason,outcome) VALUES (%s,%s,%s,%s,%s)",
               (key,event,getpass.getuser(),reason,Jsonb(result) if result else None))
    return history(db,key)


def current(db,run_id,elapsed):
    run = erp.lookup(db,run_id,lock=True)
    if run["elapsed"] != elapsed or run["finished"]:
        raise HTTPException(409,"Stale plan. Reinvestigate the current run before approval or execution.")
    return run


@app.get("/runs/{run_id}/requests")
def requests(run_id: UUID):
    with erp.connect() as db:
        ids = db.execute("SELECT id FROM decisions WHERE run_id=%s ORDER BY created DESC",(run_id,)).fetchall()
        return [history(db,r["id"]) for r in ids]


@app.post("/runs/{run_id}/requests")
def propose(run_id: UUID, body: Proposal):
    result = recovery_api.load(body.evaluation)
    row = next((s for s in result["strategies"] if s["strategy"]==body.strategy),None)
    if not row or result["run_id"] != str(run_id):
        raise HTTPException(409,"Select a feasible strategy from this run")
    parts = row["strategy"].split("+")
    plan = dict(strategy=body.strategy,elapsed=result["elapsed"],po=result["po"],
                prediction_id=result["prediction_id"],backup=row["backup"],
                fee_cents=row["fee_cents"],penalty_cents=result["penalty_cents"],
                expected_savings_cents=row["expected_savings_cents"],
                expected_saved_order_days=row["expected_saved_order_days"],
                resequence="resequence" in parts,
                expedite_days=result["policy"]["expedite_days"] if "expedite" in parts else 0)
    with erp.connect() as db:
        current(db,run_id,plan["elapsed"])
        prior = db.execute("""SELECT id FROM decisions WHERE run_id=%s AND evaluation=%s
                              AND plan->>'strategy'=%s ORDER BY created DESC LIMIT 1""",
                           (run_id,body.evaluation,body.strategy)).fetchone()
        if prior:
            item = history(db,prior["id"])
            if item["status"] != "rejected":
                return item
        key = uuid4()
        db.execute("INSERT INTO decisions(id,run_id,evaluation,plan) VALUES (%s,%s,%s,%s)",
                   (key,run_id,body.evaluation,Jsonb(plan)))
        return append(db,key,"pending",body.reason)


@app.post("/requests/{key}/{action}")
def transition(key: UUID, action: Literal["approve","reject","execute"], body: Note,
               x_reviewer_key: str = Header(default="")):
    if action != "execute":
        token = KEY.read_text().strip()
        if not token or not secrets.compare_digest(token.encode(),x_reviewer_key.encode()):
            raise HTTPException(403,"A valid local reviewer key is required")
    with erp.connect() as db:
        db.execute("SELECT id FROM decisions WHERE id=%s FOR UPDATE",(key,))
        item = history(db,key)
        target = {"approve":"approved","reject":"rejected","execute":"executed"}[action]
        if item["status"] == target:
            return item
        if item["status"] != ("approved" if action=="execute" else "pending"):
            raise HTTPException(409,"Invalid transition from " + item["status"])
        result = None
        if action != "reject":
            run = current(db,item["run_id"],item["plan"]["elapsed"])
            if action == "execute":
                result = execute(db,run,item["plan"])
        return append(db,key,target,body.reason,result)
