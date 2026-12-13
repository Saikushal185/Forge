"""Run explicitly against a development PostgreSQL database."""
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient
from backend.erp import app, connect
from backend.simulate import scenario, simulate


class ERPTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def new_run(self, delay):
        result = self.client.post("/runs", json={"delay": delay})
        self.assertEqual(result.status_code, 201, result.text)
        rid = result.json()["id"]
        self.addCleanup(self.remove_run, rid)
        return "/runs/" + rid

    def remove_run(self, rid):
        with connect() as db:
            db.execute("DELETE FROM runs WHERE id=%s", (rid,))

    def advance(self, url, elapsed, days):
        return self.client.post(url + "/advance", json={"days": days, "expected_elapsed": elapsed})

    def test_replay(self):
        _, bom, _, orders, stock = scenario(42)
        for delay in (0, 5):
            url = self.new_run(delay)
            def get(resource):
                return self.client.get(url + "/" + resource).raise_for_status().json()

            self.assertEqual(len(get("suppliers")), 2)
            self.assertEqual(len(get("bom")), sum(map(len, bom.values())))
            self.advance(url, 0, 3).raise_for_status()
            po = get("purchase-orders")[0]
            self.assertEqual(po["expected"], "2027-01-06")
            self.assertEqual(po["received"], None if delay else "2027-01-06")
            self.assertTrue(self.advance(url, 3, 420).raise_for_status().json()["finished"])
            completed, daily = simulate(bom, orders, stock, delay)
            self.assertEqual({o["order_id"]: o["completed"] for o in get("orders")}, completed)
            self.assertEqual([{k:v for k,v in r.items() if k != "run_id"} for r in get("production")], daily)
            balance = Counter()
            receipts = []
            for m in get("movements"):
                balance[m["part"]] += m["delta"]
                if m["reference"] == "PO-4821":
                    receipts.append(m["posted"])
            self.assertEqual(receipts, ["2027-01-11" if delay else "2027-01-06"])
            self.assertEqual(dict(balance), {r["part"]: r["units"] for r in get("inventory")})

    def test_concurrent_retry_and_isolation(self):
        url, other = self.new_run(5), self.new_run(0)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(lambda _: self.advance(url, 0, 8), range(2)))
        self.assertEqual(sorted(r.status_code for r in responses), [200, 409])
        self.assertEqual(self.client.get(url).json()["elapsed"], 8)
        self.assertEqual(self.client.get(other + "/production").json(), [])

    def test_invalid_request(self):
        self.assertEqual(self.client.get(f"/runs/{uuid4()}/orders").status_code, 404)
        self.assertEqual(self.client.post("/runs", json={"delay": -1}).status_code, 422)
