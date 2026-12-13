"""Separate evaluator. Fetch saved predictions before generating simulator truth."""
import csv
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from backend import simulate


def evaluate(prediction, seed, actual_delay):
    # Run the unmodified simulator in a temporary output directory.
    with TemporaryDirectory() as tmp, patch.object(simulate, "ROOT", Path(tmp)):
        with redirect_stdout(io.StringIO()):
            simulate.run(seed, actual_delay)
        folder = Path(tmp) / "runs" / f"seed-{seed}-delay-{actual_delay}" / "evaluation"
        def table(name):
            with (folder / name).open(newline="") as stream:
                return list(csv.DictReader(stream))
        truth = table("impact.csv")
        summary = json.loads((folder / "summary.json").read_text())
        baseline = table("baseline_daily.csv")
        actual = table("incident_daily.csv")

    rows = {r["order"]:r for r in prediction["orders"]}
    if len(rows) != len(prediction["orders"]) or set(rows) != {r["order"] for r in truth}:
        raise ValueError("Different order populations")
    errors, late_ids, future = [], [], 0
    date_errors = []
    for r in truth:
        p = rows[r["order"]]
        fields = [k for k in ("baseline","incident","due","newly_late","slipped","added_late_days")
                  if str(p[k]) != r[k]]
        if fields:
            errors.append(dict(order=r["order"], fields=fields))
        if p["newly_late"] != (r["newly_late"] == "True"):
            late_ids.append(r["order"])
        if not p["observed_completion"]:
            future += 1
            if p["incident"] != r["incident"]:
                date_errors.append(r["order"])

    def profile(days):
        return {r["date"]:(int(r["bikes_built"]), bool(r["blocked_part"])) for r in days}

    daily_errors = {}
    for key, days, blocked in [("baseline",baseline,"baseline_blocked"),("incident",actual,"blocked")]:
        expected = profile(days)
        observed = {d["date"]:(d[key+"_bikes"], d[blocked]) for d in prediction["daily"]}
        daily_errors[key] = sorted(d for d in expected.keys() | observed.keys()
                                   if expected.get(d,(0,False)) != observed.get(d,(0,False)))
    mismatches = {k:dict(predicted=prediction["summary"][k], actual=v)
                  for k,v in summary.items() if k not in ("seed","delay_days") and prediction["summary"][k] != v}
    return dict(seed=seed, actual_delay=actual_delay, elapsed=prediction["elapsed"],
                forecast_orders=future, exact_future_dates=future-len(date_errors),
                wrong_newly_late_ids=late_ids, order_errors=errors, daily_errors=daily_errors,
                summary_errors=mismatches, actual=summary,
                match=not(errors or any(daily_errors.values()) or mismatches))


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("prediction_id")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--actual-delay", type=int, required=True)
    args = parser.parse_args()
    saved = httpx.get("http://127.0.0.1:8045/predictions/" + args.prediction_id,
                      trust_env=False).raise_for_status().json()
    result = evaluate(saved, args.seed, args.actual_delay)
    print(json.dumps(result, indent=2))
    raise SystemExit(int(not result["match"]))
