"""Seed one day-three investigation on a running Forge instance. Never approve a plan."""
import os
import httpx

EMAIL = """From: Greenwood Athletic Company <shipping@vendor1506.example>
Subject: PO-4821 delivery update

We expect all 200 units of LL Mountain Pedal to arrive on 2027-01-11. The original delivery date was 2027-01-06."""


def seed_demo():
    host = "http://127.0.0.1:" + os.getenv("FORGE_PORT", "8090")
    with httpx.Client(base_url=host + "/api/", timeout=90, trust_env=False) as client:
        def post(path, body):
            return client.post(path, json=body).raise_for_status().json()

        run = post("erp/runs", {"seed": 42, "delay": 5})
        path = "/runs/" + run["id"]
        print("Factory", host + "/?run=" + run["id"])
        post("erp" + path + "/advance", {"expected_elapsed": 0, "days": 3})
        incident = post("agent" + path + "/investigate", {"raw": EMAIL})
        if not incident["incident_id"]:
            raise RuntimeError(incident["report"]["reasons"])
        impact = post("impact" + path + "/incidents/" + incident["incident_id"] + "/predict", {})
        plan = post("recovery/predictions/" + impact["id"] + "/optimize", {})
        print("Open orders:", impact["summary"]["open_orders"])
        print("Recommendation:", plan["recommendation"])
        print("Review", host + "/?run=" + run["id"] + "#recovery")


if __name__ == "__main__":
    seed_demo()
