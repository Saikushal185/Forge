"""Exercise the entire HTTP chain on disposable runs, then score persisted predictions."""
import json
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import agent_api
from backend import erp
from backend import forge_api
from backend import impact_api
from tests.integration_agent import MAIL
from scripts.validate_impact import evaluate


class ImpactTests(unittest.TestCase):
    def setUp(self):
        self.source, self.graph, self.agent, self.engine = [
            self.enterContext(TestClient(module.app))
            for module in (erp, forge_api, agent_api, impact_api)]
        for module, key, client in [(forge_api, "erp", self.source), (agent_api, "forge", self.graph),
                                    (impact_api, "agent", self.agent), (impact_api, "graph", self.graph)]:
            self.enterContext(patch.object(module.app.state, key, client))

    def cleanup(self, rid):
        for module, table in [(impact_api,"forge_impact.predictions"), (agent_api,"forge_agent.reports"),
                              (forge_api,"forge_graph.snapshots")]:
            with module.connect() as db:
                db.execute(f"DELETE FROM {table} WHERE run_id=%s", (rid,))
        with erp.connect() as db:
            db.execute("DELETE FROM runs WHERE id=%s", (rid,))

    def project(self, seed, delay, claimed, elapsed):
        rid = self.source.post("/runs", json=dict(seed=seed, delay=delay)).raise_for_status().json()["id"]
        self.addCleanup(self.cleanup, rid)
        path = "/runs/" + rid
        if elapsed:
            self.source.post(path + "/advance", json=dict(expected_elapsed=0,days=elapsed)).raise_for_status()
        eta = date(2027,1,6) + timedelta(days=claimed)
        raw = MAIL.replace("2027-01-11", eta.isoformat())
        report = self.agent.post(path + "/investigate", json=dict(raw=raw)).raise_for_status().json()
        url = path + "/incidents/" + report["incident_id"] + "/predict?penalty_cents=250"
        first = self.engine.post(url).raise_for_status().json()
        self.assertEqual(first, self.engine.post(url).raise_for_status().json())
        self.assertEqual(self.source.get(path).json()["elapsed"], elapsed)
        self.assertEqual(len(self.engine.get(path + "/predictions").json()), 1)
        saved = self.engine.get("/predictions/" + first["id"]).raise_for_status().json()
        s = saved["summary"]
        self.assertEqual(s["incremental_penalty_cents"], 250 * s["added_late_order_days"])
        self.assertEqual(s["observed_blocked_days"] + s["forecast_blocked_days"], s["blocked_days"])
        result = evaluate(saved, seed, delay)
        result["reported_delay"] = claimed
        return result

    def test_preexisting_lateness(self):
        result = self.project(0, 4, 4, 0)
        self.assertTrue(result["match"], result)
        truth = result["actual"]
        self.assertEqual(truth["baseline_late"], 5)
        self.assertEqual(truth["newly_late"], truth["incident_late"] - 5)

    def test_projection(self):
        results = []
        for seed, actual, claimed, elapsed in [(42,5,5,3), (7,1,1,0), (17,2,2,0),
                                               (93,8,8,0), (42,5,3,0)]:
            with self.subTest(seed=seed, actual=actual, claimed=claimed):
                result = self.project(seed, actual, claimed, elapsed)
                results.append(result)
                self.assertEqual(result["match"], actual == claimed, result)
                if actual != claimed:
                    self.assertLess(result["exact_future_dates"], 50)
        if __name__ == "__main__":
            (Path(__file__).resolve().parents[1] / "reports" / "impact_validation.json").write_text(
                json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main(verbosity=2)
