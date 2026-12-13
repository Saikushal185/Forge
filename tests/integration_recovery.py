"""Offline policy tests plus full API-chain verification using disposable records."""
from collections import Counter
from datetime import date, timedelta
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend import agent_api
from backend import erp
from backend import forge_api
from backend import impact_api
from backend import recovery_api
from tests.integration_agent import MAIL
from backend.recovery import Case, Policy, dispatch, optimize
from backend.simulate import scenario, simulate


class PlanningTests(unittest.TestCase):
    def test_wait_against_factory(self):
        for seed in (0, 7, 42, 93):
            _, bom, orders_suppliers, orders, stock = scenario(seed)
            plant = dict(stock=stock, start=date(2027,1,4), capacity=20, po=dict(part=935,units=200),
                         orders=[dict(key=o["order"],size=o["units"],
                                 parts={k:q*o["units"] for k,q in bom[o["model"]].items()})
                                 for o in orders])
            for delay in (0, 1, 5, 17):
                eta = date(2027,1,6)+timedelta(days=delay)
                dates, blocks = dispatch(plant,eta)
                truth, daily = simulate(bom,orders,stock,delay)
                self.assertEqual({k:v.isoformat() for k,v in dates.items()},truth)
                self.assertEqual(blocks,sum(d["blocked_part"] is not None for d in daily))

    def test_validation(self):
        with self.assertRaises(ValidationError):
            Policy(cases=[Case(offset_days=0,weight=1)]*2)
        with self.assertRaises(ValidationError):
            Policy(expedite_fee_cents=-1)
        with self.assertRaises(ValidationError):
            Case(offset_days=1,weight=0)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        source, graph, agent, impact, recovery = [self.enterContext(TestClient(m.app))
            for m in (erp,forge_api,agent_api,impact_api,recovery_api)]
        for module,key,client in [(forge_api,"erp",source),(agent_api,"forge",graph),
                                  (impact_api,"agent",agent),(impact_api,"graph",graph),
                                  (recovery_api,"impact",impact),(recovery_api,"graph",graph)]:
            self.enterContext(patch.object(module.app.state,key,client))
        rid = source.post("/runs",json={}).raise_for_status().json()["id"]
        self.addCleanup(self.cleanup,rid)
        self.source,self.recovery = source,recovery
        self.run = "/runs/"+rid
        source.post(self.run+"/advance",json={"expected_elapsed":0,"days":3}).raise_for_status()
        incident = agent.post(self.run+"/investigate",json={"raw":MAIL}).raise_for_status().json()
        self.p = impact.post(self.run+"/incidents/"+incident["incident_id"]+"/predict").raise_for_status().json()
        self.g = graph.get(self.run+"/graph?elapsed=3").raise_for_status().json()

    def cleanup(self,rid):
        if hasattr(self,"p"):
            with recovery_api.connect() as db:
                db.execute("DELETE FROM forge_recovery.evaluations WHERE prediction_id=%s",(self.p["id"],))
        for module,table in [(impact_api,"forge_impact.predictions"),(agent_api,"forge_agent.reports"),
                             (forge_api,"forge_graph.snapshots")]:
            with module.connect() as db:
                db.execute(f"DELETE FROM {table} WHERE run_id=%s",(rid,))
        with erp.connect() as db:
            db.execute("DELETE FROM runs WHERE id=%s",(rid,))

    def test_policy_selection_and_persistence(self):
        url = "/predictions/"+self.p["id"]+"/optimize"
        def post(**kwargs):
            return self.recovery.post(url,json=kwargs).raise_for_status().json()
        base = post()
        self.assertEqual(base,post())
        self.assertEqual(base["recommendation"],"resequence")
        self.assertEqual(base["strategies"][0]["expected_savings_cents"],1000)
        self.assertEqual(post(objective="worst_cost")["recommendation"],"expedite+resequence")
        self.assertEqual(post(objective="max_regret")["recommendation"],"resequence")
        self.assertEqual(post(penalty_cents=250)["recommendation"],"wait")
        self.assertEqual(post(penalty_cents=1000)["recommendation"],"expedite+resequence")
        limited = post(budget_cents=0)
        self.assertEqual(len(limited["strategies"]),1)
        self.assertEqual(len(limited["excluded"]),7)
        path = "/evaluations/"+base["id"]
        self.assertEqual(base,self.recovery.get(path).json())
        self.assertEqual(self.recovery.get(path+"/scenarios").json()["strategy"],"resequence")
        self.assertEqual(self.source.get(self.run).json()["elapsed"],3)
        self.assertEqual(self.recovery.post(f"/predictions/{uuid4()}/optimize",json={}).status_code,404)

    def test_every_schedule(self):
        result = optimize(self.p,self.g,Policy())
        rows = {r["strategy"]:r for r in result["strategies"]}
        self.assertEqual(len(rows),8)
        self.assertEqual(rows["backup-1658"]["backup"]["cost_cents"],401866)
        orders = {o["order"]:o for o in self.p["orders"] if not o["observed_completion"]}
        for row in rows.values():
            for case in row["scenarios"]:
                schedule = case["schedule"]
                self.assertEqual(len(schedule),len(orders))
                self.assertEqual({s["order"] for s in schedule},set(orders))
                daily = Counter()
                for s in schedule:
                    daily[s["completion"]] += orders[s["order"]]["units"]
                self.assertLessEqual(max(daily.values()),20)
                used = 0
                for day in sorted(daily):
                    stock = 1+200*(day >= case["effective_eta"])
                    if row["backup"] and day >= row["backup"]["arrival"]:
                        stock += row["backup"]["units"]
                    used += daily[day]
                    self.assertLessEqual(used,stock)
        with self.assertRaises(ValueError):
            optimize(self.p,self.g,Policy(cases=[Case(offset_days=-5,weight=1)]))
        with self.assertRaises(ValueError):
            optimize(dict(self.p,elapsed=2),self.g,Policy())
        self.p["summary"]["forecast_blocked_days"] += 1
        with self.assertRaises(ValueError):
            optimize(self.p,self.g,Policy())


if __name__ == "__main__":
    unittest.main(verbosity=2)
