"""End-to-end tests over ASGI and PostgreSQL, using only fresh ERP runs."""
import unittest
from unittest.mock import patch
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from backend import erp
from backend import forge_api
from backend.ontology import ChangingRun, extract


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.source = self.enterContext(TestClient(erp.app))
        self.api = self.enterContext(TestClient(forge_api.app))
        self.enterContext(patch.object(forge_api.app.state, "erp", self.source))
        self.rid = self.source.post("/runs", json={}).raise_for_status().json()["id"]
        self.addCleanup(self.cleanup_run)
        self.url = f"/runs/{self.rid}"

    def cleanup_run(self):
        with forge_api.connect() as db:
            db.execute("DELETE FROM forge_graph.snapshots WHERE run_id=%s", (self.rid,))
        with erp.connect() as db:
            db.execute("DELETE FROM runs WHERE id=%s", (self.rid,))

    def test_versions_and_trace(self):
        def sync():
            return self.api.post(self.url + "/sync").raise_for_status().json()

        def advance(elapsed, days):
            self.source.post(self.url + "/advance",
                             json=dict(expected_elapsed=elapsed, days=days)).raise_for_status()

        advance(0, 3)
        self.assertTrue(sync()["created"])
        self.assertFalse(sync()["created"])
        path = self.url + "/purchases/PO-4821/dependencies"
        result = self.api.get(path).raise_for_status().json()
        self.assertEqual(result["open_order_count"], 38)
        self.assertEqual(result["required_units"], 135)
        self.assertEqual(result["uncovered_before_receipts"], 134)
        self.assertEqual(len(result["offers"]), 2)
        self.assertEqual(len(result["products"]), 5)
        self.assertIsNone(result["purchase"]["received"])
        self.assertNotIn("delay", result["status"])
        near = self.api.get(self.url + "/neighbors/supplier:1506").json()
        self.assertEqual(set(near["nodes"]), {"supplier:1506", "purchase:PO-4821", "component:935"})
        advance(3, 420)
        self.assertTrue(sync()["created"])
        latest = self.api.get(path).json()
        self.assertEqual(latest["open_order_count"], 0)
        self.assertEqual(latest["purchase"]["received"], "2027-01-11")
        self.assertEqual(self.api.get(path + "?elapsed=3").json(), result)
        self.assertEqual(len(self.api.get("/snapshots?run_id=" + self.rid).json()), 2)

    def test_invalid_stock_never_published(self):
        original = self.source.get

        def corrupt(path):
            response = original(path)
            if path.endswith("/inventory"):
                data = response.json()
                data[0]["units"] += 1
                return httpx.Response(200, json=data, request=response.request)
            return response

        with patch.object(self.source, "get", corrupt):
            self.assertEqual(self.api.post(self.url + "/sync").status_code, 502)
        self.assertEqual(self.api.get(self.url + "/graph").status_code, 404)

    def test_changing_run(self):
        rid = uuid4()
        versions = iter(range(6))

        def request(req):
            if req.url.path.endswith(str(rid)):
                return httpx.Response(200, json=dict(id=str(rid), elapsed=next(versions),
                                                     next_day="2027-01-04", finished=False))
            return httpx.Response(200, json=[])

        with httpx.Client(transport=httpx.MockTransport(request), base_url="http://erp") as client:
            with self.assertRaises(ChangingRun):
                extract(client, rid)
