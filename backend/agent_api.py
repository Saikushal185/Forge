"""Local supplier mail agent. Reads Forge APIs and writes only investigation records."""
from contextlib import asynccontextmanager
from hashlib import sha256
import os
from uuid import UUID, uuid4, uuid5

import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.investigate import parse, decide
from backend.local_pg import dsn


def connect():
    return psycopg.connect(os.getenv("FORGE_AGENT_URL") or dsn(), row_factory=dict_row)


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute("""CREATE SCHEMA IF NOT EXISTS forge_agent;
            CREATE TABLE IF NOT EXISTS forge_agent.reports (
                id uuid PRIMARY KEY, run_id uuid NOT NULL, elapsed int NOT NULL,
                fingerprint text NOT NULL, incident_id uuid, report jsonb NOT NULL,
                created_at timestamptz DEFAULT now(), UNIQUE(run_id,elapsed,fingerprint)
            )""")
    with httpx.Client(base_url=os.getenv("FORGE_ONTOLOGY_URL","http://127.0.0.1:8043"),
                      timeout=45, trust_env=False) as client:
        app.state.forge = client
        yield


app = FastAPI(title="Forge | Supplier email investigation", lifespan=lifespan)


class Mail(BaseModel, extra="forbid"):
    raw: str = Field(min_length=1, max_length=32000, description="Plain text with From and Subject headers")


def ground(run_id, po):
    client = app.state.forge
    path = f"/runs/{run_id}"
    try:
        snapshot = client.post(path + "/sync").raise_for_status().json()
        elapsed = snapshot["elapsed"]
        if str(snapshot["run_id"]) != str(run_id):
            raise HTTPException(502, "Incorrect sync run")
        if not po:
            return elapsed, None
        response = client.get(f"{path}/purchases/{po}/dependencies", params={"elapsed": elapsed})
        if response.status_code == 404 and response.json().get("detail") == "Unknown purchase order":
            return elapsed, None
        data = response.raise_for_status().json()
        if (data["status"]["elapsed"] != elapsed or data["status"]["id"] != str(run_id)
                or data["purchase"]["po"] != po):
            raise HTTPException(502, "Inconsistent ontology response")
        return elapsed, data
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        raise HTTPException(code if code in (404,409) else 502, "Could not retrieve Forge evidence") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "Forge ontology unavailable") from exc


@app.post("/runs/{run_id}/investigate")
def investigate(run_id: UUID, message: Mail):
    """Refresh ERP snapshot, verify claims, then record the decision without changing orders."""
    raw = message.raw.replace("\r\n", "\n").strip()
    digest = sha256(raw.encode()).hexdigest()
    parsed = parse(raw)
    elapsed, data = ground(run_id, parsed.get("po"))
    report = decide(parsed, data)
    incident = None
    if report["outcome"] == "supplier_delay":
        incident = uuid5(run_id, f"delay/{parsed['po']}/{report['revised_arrival']}")
    with connect() as db:
        created = db.execute("""INSERT INTO forge_agent.reports
            (id, run_id, elapsed, fingerprint, incident_id, report)
            VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
            (uuid4(), run_id, elapsed, digest, incident, Jsonb(report))).rowcount
        row = db.execute("""SELECT * FROM forge_agent.reports
                         WHERE run_id=%s AND elapsed=%s AND fingerprint=%s""",
                         (run_id, elapsed, digest)).fetchone()
        return dict(row, created=bool(created))


@app.get("/runs/{run_id}/investigations")
def investigations(run_id: UUID):
    with connect() as db:
        return db.execute("""SELECT * FROM forge_agent.reports WHERE run_id=%s
                             ORDER BY created_at DESC""", (run_id,)).fetchall()


@app.get("/runs/{run_id}/incidents")
def incidents(run_id: UUID):
    """Latest supporting report per distinct historical delay claim, not current PO status."""
    with connect() as db:
        return db.execute("""SELECT DISTINCT ON (incident_id) * FROM forge_agent.reports
            WHERE run_id=%s AND incident_id IS NOT NULL
            ORDER BY incident_id, elapsed DESC, created_at DESC""", (run_id,)).fetchall()
