"""Persist immutable impact projections based on investigation-time evidence."""
import os
from contextlib import asynccontextmanager
from uuid import UUID, uuid5

import httpx
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from fastapi import FastAPI, HTTPException, Query

from backend.impact import forecast
from backend.local_pg import dsn


def connect():
    return psycopg.connect(os.getenv("FORGE_IMPACT_URL") or dsn(), row_factory=dict_row)


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute("""CREATE SCHEMA IF NOT EXISTS forge_impact;
            CREATE TABLE IF NOT EXISTS forge_impact.predictions (
                id uuid PRIMARY KEY, run_id uuid NOT NULL,
                created_at timestamptz DEFAULT now(), prediction jsonb NOT NULL
            )""")
    with httpx.Client(base_url=os.getenv("FORGE_ONTOLOGY_URL", "http://127.0.0.1:8043"),
                      trust_env=False, timeout=30) as graph, httpx.Client(
            base_url=os.getenv("FORGE_AGENT_API", "http://127.0.0.1:8044"),
            trust_env=False, timeout=30) as agent:
        app.state.graph, app.state.agent = graph, agent
        yield


app = FastAPI(title="Forge | Downstream impact", lifespan=lifespan)


@app.post("/runs/{run_id}/incidents/{incident_id}/predict")
def predict(run_id: UUID, incident_id: UUID,
            penalty_cents: int | None = Query(None, ge=0, le=100000000,
                                               description="Optional USD cents per additional late order-day")):
    """Project from the incident's pinned snapshot without advancing the ERP."""
    try:
        records = app.state.agent.get(f"/runs/{run_id}/incidents").raise_for_status().json()
        record = next((r for r in records if r["incident_id"] == str(incident_id)), None)
        if not record or record["run_id"] != str(run_id):
            raise HTTPException(404, "Incident not found for this run")
        graph = app.state.graph.get(f"/runs/{run_id}/graph",
                                    params={"elapsed": record["elapsed"]}).raise_for_status().json()
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Agent or snapshot unavailable") from exc
    try:
        result = forecast(record, graph, penalty_cents)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    key = uuid5(incident_id, f"v1/{record['id']}/{penalty_cents}")
    with connect() as db:
        db.execute("""INSERT INTO forge_impact.predictions(id,run_id,prediction)
                      VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""", (key, run_id, Jsonb(result)))
        saved = db.execute("SELECT prediction FROM forge_impact.predictions WHERE id=%s", (key,)).fetchone()
        if saved["prediction"] != result:
            raise HTTPException(409, "Different evidence for saved prediction")
    return dict(id=key, **result)


@app.get("/runs/{run_id}/predictions")
def summaries(run_id: UUID):
    with connect() as db:
        return db.execute("""SELECT id, created_at, prediction - 'orders' - 'daily' AS forecast
                             FROM forge_impact.predictions WHERE run_id=%s ORDER BY created_at DESC""",
                          (run_id,)).fetchall()


@app.get("/predictions/{prediction_id}")
def prediction(prediction_id: UUID):
    with connect() as db:
        row = db.execute("SELECT prediction FROM forge_impact.predictions WHERE id=%s",
                         (prediction_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Unknown prediction")
    return dict(id=prediction_id, **row["prediction"])
