"""HTTP ingestion and read-only ontology queries for Forge."""
from contextlib import asynccontextmanager
import os
from uuid import UUID

import httpx
import psycopg
from fastapi import FastAPI, HTTPException, Query
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from backend.local_pg import dsn
from backend.ontology import ChangingRun, extract, trace


def connect():
    return psycopg.connect(os.getenv("FORGE_GRAPH_URL") or dsn(), row_factory=dict_row)


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute("""CREATE SCHEMA IF NOT EXISTS forge_graph;
            CREATE TABLE IF NOT EXISTS forge_graph.snapshots (
                run_id uuid NOT NULL, elapsed int NOT NULL, source text NOT NULL,
                imported_at timestamptz NOT NULL DEFAULT now(), graph jsonb NOT NULL,
                PRIMARY KEY (run_id, elapsed)
            )""")
    with httpx.Client(base_url=os.getenv("FORGE_ERP_URL", "http://127.0.0.1:8042"),
                      timeout=15, trust_env=False) as client:
        app.state.erp = client
        yield


app = FastAPI(title="Forge | Business ontology", lifespan=lifespan)
META = """run_id, elapsed, source, imported_at, graph->'counts' AS counts,
          jsonb_array_length(graph->'edges') AS relationships"""


@app.post("/runs/{run_id}/sync")
def sync(run_id: UUID):
    """Import one consistent ERP version. Repeating a version is safe."""
    client = app.state.erp
    try:
        graph = extract(client, run_id)
    except ChangingRun as exc:
        raise HTTPException(409, str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        code = 404 if exc.response.status_code == 404 else 502
        raise HTTPException(code, "ERP resource unavailable") from exc
    except httpx.RequestError as exc:
        raise HTTPException(502, "Cannot reach ERP") from exc
    except ValueError as exc:
        raise HTTPException(502, f"Invalid ERP data: {str(exc)[:250]}") from exc

    version = graph["status"]["elapsed"]
    source = str(client.base_url.copy_with(username=None, password=None))
    with connect() as db:
        inserted = db.execute("""INSERT INTO forge_graph.snapshots(run_id,elapsed,source,graph)
                              VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                              (run_id, version, source, Jsonb(graph))).rowcount
        saved = db.execute(f"""SELECT {META}, graph = %s AS matches FROM forge_graph.snapshots
                              WHERE run_id=%s AND elapsed=%s""",
                           (Jsonb(graph), run_id, version)).fetchone()
        if not saved.pop("matches"):
            raise HTTPException(409, "ERP data changed without a version change")
        return dict(saved, created=bool(inserted))


@app.get("/snapshots")
def snapshots(run_id: UUID | None = None):
    """List imported versions, optionally filtered to one ERP run."""
    with connect() as db:
        return db.execute(f"""SELECT {META} FROM forge_graph.snapshots
                            WHERE (%s::uuid IS NULL OR run_id=%s)
                            ORDER BY imported_at DESC""", (run_id, run_id)).fetchall()


def load(run_id, elapsed):
    with connect() as db:
        row = db.execute("""SELECT graph FROM forge_graph.snapshots WHERE run_id=%s
                         AND (%s::int IS NULL OR elapsed=%s) ORDER BY elapsed DESC LIMIT 1""",
                         (run_id, elapsed, elapsed)).fetchone()
    if not row:
        raise HTTPException(404, "Snapshot unavailable. Sync the run first.")
    return row["graph"]


@app.get("/runs/{run_id}/graph")
def graph(run_id: UUID, elapsed: int | None = None):
    """All nodes and directed relationships at a saved version. Defaults to latest."""
    return load(run_id, elapsed)


@app.get("/runs/{run_id}/neighbors/{key}")
def neighbors(run_id: UUID, key: str, elapsed: int | None = None,
              hops: int = Query(1, ge=1, le=4)):
    """Explore incoming and outgoing links, e.g. supplier:1506 or component:935."""
    data = load(run_id, elapsed)
    if key not in data["nodes"]:
        raise HTTPException(404, "Unknown entity")
    visited = {key}
    for _ in range(hops):
        adjacent = {v for e in data["edges"] if e["start"] in visited or e["end"] in visited
                    for v in (e["start"], e["end"])}
        visited.update(adjacent)
    return dict(status=data["status"], nodes={k:data["nodes"][k] for k in sorted(visited)},
                edges=[e for e in data["edges"] if e["start"] in visited and e["end"] in visited])


@app.get("/runs/{run_id}/purchases/{po}/dependencies")
def dependencies(run_id: UUID, po: str, elapsed: int | None = None):
    """Open demand for this PO's component. Does not predict lateness."""
    data = load(run_id, elapsed)
    if f"purchase:{po}" not in data["nodes"]:
        raise HTTPException(404, "Unknown purchase order")
    return dict(status=data["status"], **trace(data, po))
