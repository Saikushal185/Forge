"""Full-stack tests on an isolated, temporary PostgreSQL database and reviewer key."""
import json
import os
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from fastapi.testclient import TestClient

from backend import approval_api, erp, agent_api, forge_api, impact_api, recovery_api
from tests.integration_agent import MAIL
from backend.local_pg import dsn


class ApprovalTests(TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        name = "forge_test_" + uuid4().hex
        admin = stack.enter_context(psycopg.connect(dsn(),autocommit=True))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        stack.callback(admin.execute,sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
        url = make_conninfo(dsn(),dbname=name)
        stack.enter_context(patch.dict(os.environ,{"FORGE_"+s+"_URL":url
            for s in ("DATABASE","GRAPH","AGENT","IMPACT","RECOVERY")}))
        key = Path(stack.enter_context(TemporaryDirectory()))/"test.key"
        stack.enter_context(patch.object(approval_api,"KEY",key))
        cls.source,cls.graph,cls.agent,cls.impact,cls.recovery,cls.api = [
            stack.enter_context(TestClient(module.app)) for module in
            (erp,forge_api,agent_api,impact_api,recovery_api,approval_api)]
        cls.auth = {"X-Reviewer-Key":key.read_text()}
        for module,field,client in [(forge_api,"erp",cls.source),(agent_api,"forge",cls.graph),
                                    (impact_api,"agent",cls.agent),(impact_api,"graph",cls.graph),
                                    (recovery_api,"impact",cls.impact),(recovery_api,"graph",cls.graph)]:
            stack.enter_context(patch.object(module.app.state,field,client))

    def factory(self,delay=5):
        rid = self.source.post("/runs",json={"delay":delay}).raise_for_status().json()["id"]
        self.path = "/runs/"+rid
        self.source.post(self.path+"/advance",json={"expected_elapsed":0,"days":3}).raise_for_status()
        incident = self.agent.post(self.path+"/investigate",json={"raw":MAIL}).raise_for_status().json()
        self.pred = self.impact.post(self.path+"/incidents/"+incident["incident_id"]+"/predict").raise_for_status().json()
        self.plan = self.recovery.post("/predictions/"+self.pred["id"]+"/optimize",json={}).raise_for_status().json()

    def propose(self,strategy):
        return self.api.post(self.path+"/requests",json=dict(reason="Automated test",
                             evaluation=self.plan["id"],strategy=strategy)).raise_for_status().json()["id"]

    def action(self,key,action):
        return self.api.post("/requests/"+key+"/"+action,json={"reason":"Isolated automated test"},headers=self.auth)

    def test_all_policies(self):
        self.factory()
        rows = []
        for option in self.plan["strategies"]:
            strategy = option["strategy"]
            key = self.propose(strategy)
            self.assertEqual(key,self.propose(strategy))
            self.assertEqual(self.action(key,"execute").status_code,409)
            self.action(key,"approve").raise_for_status()
            response = self.action(key,"execute").raise_for_status().json()
            self.assertEqual([e["event"] for e in response["events"]],["pending","approved","executed"])
            result = response["events"][-1]["outcome"]
            self.assertEqual(result,self.action(key,"execute").json()["events"][-1]["outcome"])
            branch = "/runs/"+result["branch_id"]
            self.assertTrue(self.source.get(branch).json()["finished"])
            snap = self.graph.post(branch+"/sync").raise_for_status().json()
            self.assertEqual(snap["counts"]["order"],50)
            actual = {o["order_id"]:o["completed"] for o in self.source.get(branch+"/orders").json()}
            detail = self.recovery.get("/evaluations/"+self.plan["id"]+"/scenarios",
                                       params={"strategy":strategy,"schedule":"true"}).raise_for_status().json()
            expected = next(c for c in detail["scenarios"] if c["supplier_eta"]==self.pred["revised"])
            self.assertEqual(expected["cost_cents"],result["actual"]["cost_cents"])
            self.assertEqual(expected["blocked_days"],result["actual"]["blocked_days"])
            for order in expected["schedule"]:
                self.assertEqual(actual[order["order"]],order["completion"])
            self.assertEqual(result["wait"]["future_late_order_days"],164)
            rows.append(dict(strategy=strategy,actual=result["actual"],wait=result["wait"],
                             earlier=result["earlier"],later=result["later"],savings_cents=result["savings_cents"]))
        self.assertEqual(self.source.get(self.path).json()["elapsed"],3)
        if __name__=="__main__":
            (Path(__file__).resolve().parents[1] / "reports" / "execution_validation.json").write_text(json.dumps(rows,indent=2)+"\n")

    def test_rejection_and_stale(self):
        self.factory()
        key = self.propose("resequence")
        self.assertEqual(self.api.post("/requests/"+key+"/approve",json={"reason":"No key"}).status_code,403)
        self.action(key,"reject").raise_for_status()
        self.assertEqual(self.action(key,"approve").status_code,409)
        self.assertEqual(self.action(key,"execute").status_code,409)
        replacement = self.propose("resequence")
        self.assertNotEqual(replacement,key)
        self.action(replacement,"approve").raise_for_status()
        self.source.post(self.path+"/advance",json={"expected_elapsed":3,"days":1}).raise_for_status()
        self.assertEqual(self.action(replacement,"execute").status_code,409)
        with self.assertRaises(psycopg.Error), erp.connect() as db:
            db.execute("DELETE FROM audit WHERE request_id=%s",(key,))

    def test_rollback_and_concurrent_retry_with_wrong_eta(self):
        self.factory(delay=17)
        key = self.propose("backup-1658")
        self.action(key,"approve").raise_for_status()
        before = len(self.source.get("/runs").json())
        with patch.object(approval_api,"append",side_effect=RuntimeError("audit failed")):
            with self.assertRaises(RuntimeError):
                self.action(key,"execute")
        self.assertEqual(len(self.source.get("/runs").json()),before)
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(lambda _:self.action(key,"execute").raise_for_status().json(),range(2)))
        self.assertEqual(replies[0],replies[1])
        self.assertEqual(len(self.source.get("/runs").json()),before+1)
        result = replies[0]["events"][-1]["outcome"]
        self.assertEqual(result["original_arrival"],"2027-01-23")
        self.assertEqual(result["saved_order_days"],38)
        self.assertNotEqual(result["savings_cents"],replies[0]["plan"]["expected_savings_cents"])


if __name__=="__main__":
    main(verbosity=2)
