"""Read-only upstream integration with immutable local strategy evaluations."""
import json
import os
from contextlib import asynccontextmanager
from uuid import UUID, uuid5

import httpx
import psycopg
from fastapi import FastAPI, HTTPException
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from backend.local_pg import dsn
from backend.recovery import Policy, optimize


def connect():
    return psycopg.connect(os.getenv("FORGE_RECOVERY_URL") or dsn(), row_factory=dict_row)


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute("""CREATE SCHEMA IF NOT EXISTS forge_recovery;
            CREATE TABLE IF NOT EXISTS forge_recovery.evaluations (
                id uuid PRIMARY KEY, prediction_id uuid NOT NULL,
                created_at timestamptz DEFAULT now(), result jsonb NOT NULL
            )""")
    with httpx.Client(base_url=os.getenv("FORGE_IMPACT_API", "http://127.0.0.1:8045"),
                      timeout=30, trust_env=False) as impact, httpx.Client(
            base_url=os.getenv("FORGE_ONTOLOGY_URL", "http://127.0.0.1:8043"),
            timeout=30, trust_env=False) as graph:
        app.state.impact, app.state.graph = impact, graph
        yield


app = FastAPI(title="Forge | Recovery planning", lifespan=lifespan,
              description="Scenario estimates in USD cents. Submit {} for illustrative assumptions. No ERP actions.")


def summary(key, result):
    return dict(id=key, **{k:v for k,v in result.items() if k != "strategies"},
                strategies=[{k:v for k,v in row.items() if k != "scenarios"} for row in result["strategies"]])


@app.post("/predictions/{prediction_id}/optimize")
def evaluate(prediction_id: UUID, policy: Policy):
    """Rank policies before arrival is known. The budget caps immediate intervention fees."""
    try:
        response = app.state.impact.get(f"/predictions/{prediction_id}")
        if response.status_code == 404:
            raise HTTPException(404, "Unknown prediction")
        p = response.raise_for_status().json()
        if p["id"] != str(prediction_id):
            raise HTTPException(502, "Incorrect forecast returned")
        graph = app.state.graph.get(f"/runs/{p['run_id']}/graph",
                                    params={"elapsed":p["elapsed"]}).raise_for_status().json()
    except httpx.HTTPError as exc:
        raise HTTPException(502, "Forecast or ontology unavailable") from exc
    try:
        result = optimize(p, graph, policy)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    key = uuid5(prediction_id, "v1/" + json.dumps(result["policy"], sort_keys=True))
    with connect() as db:
        db.execute("""INSERT INTO forge_recovery.evaluations(id,prediction_id,result)
                      VALUES (%s,%s,%s) ON CONFLICT DO NOTHING""", (key, prediction_id, Jsonb(result)))
        saved = db.execute("SELECT result FROM forge_recovery.evaluations WHERE id=%s", (key,)).fetchone()
        if saved["result"] != result:
            raise HTTPException(409, "Saved inputs have changed")
    return summary(key, result)


def load(key):
    with connect() as db:
        row = db.execute("SELECT result FROM forge_recovery.evaluations WHERE id=%s", (key,)).fetchone()
    if not row:
        raise HTTPException(404, "Unknown evaluation")
    return row["result"]


@app.get("/evaluations/{evaluation_id}")
def read(evaluation_id: UUID):
    return summary(evaluation_id, load(evaluation_id))


@app.get("/evaluations/{evaluation_id}/scenarios")
def scenarios(evaluation_id: UUID, strategy: str | None = None, schedule: bool = False):
    """Default to the recommendation. Negative schedule changes indicate earlier completion."""
    result = load(evaluation_id)
    name = strategy or result["recommendation"]
    for row in result["strategies"]:
        if row["strategy"] == name:
            if not schedule:
                for scenario in row["scenarios"]:
                    scenario.pop("schedule")
            return row
    raise HTTPException(404, "Unknown or excluded strategy")
