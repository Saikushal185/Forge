import React, { useState, useEffect } from "react";
import { api, date, money, strategy } from "./api";
import { Need } from "./operations";
import {
  SlidersHorizontal,
  ArrowRight,
  Plus,
  X,
  CheckCircle2,
} from "lucide-react";

export default function Recovery({ data, go }) {
  if (!data.p) return <Need go={go} />;
  return <Planner p={data.p} go={go} status={data.status} />;
}
function Planner({ p, go, status }) {
  const [reason, setReason] = useState("");
  const [policy, setPolicy] = useState(null),
    [saved, setSaved] = useState(null),
    [detail, setDetail] = useState(null),
    [index, setIndex] = useState(0),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  async function inspect(plan, name) {
    const row = await api(
      "recovery/evaluations/" +
        plan.id +
        "/scenarios?schedule=true&strategy=" +
        encodeURIComponent(name),
    );
    setIndex(
      Math.max(
        0,
        row.scenarios.findIndex((c) => c.supplier_eta === p.revised),
      ),
    );
    setDetail(row);
  }
  async function run(input) {
    setError("");
    setBusy(true);
    try {
      const result = await api(
        "recovery/predictions/" + p.id + "/optimize",
        input,
      );
      setSaved(result);
      setPolicy(result.policy);
      setDetail(null);
      sessionStorage.setItem("plan-" + p.id, JSON.stringify(result.policy));
      await inspect(result, result.recommendation);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    run(JSON.parse(sessionStorage.getItem("plan-" + p.id) || "{}"));
  }, []);
  const best = saved?.strategies[0],
    caseRow = detail?.scenarios[index];
  const update = (k, v) => setPolicy({ ...policy, [k]: v });
  const changed = JSON.stringify(saved?.policy) !== JSON.stringify(policy);
  const costs = [
    ["penalty_cents", "Late order-day ($)"],
    ["budget_cents", "Budget ($)"],
    ["expedite_fee_cents", "Expedite fee ($)"],
    ["resequence_fee_cents", "Resequence fee ($)"],
  ];
  return (
    <>
      {error && (
        <div className="error">
          {error}
          <button onClick={() => run({})}>Reset</button>
        </div>
      )}
      {busy && <p>Evaluating recovery scenarios…</p>}
      {saved && (
        <>
          <div className="card between wrap highlight">
            <div>
              <small>
                Recommended · {saved.policy.objective.replaceAll("_", " ")}
              </small>
              <h2>{strategy(saved.recommendation)}</h2>
              <p>
                {money(best.expected_savings_cents)} expected savings vs.
                waiting · {Number(best.expected_saved_order_days.toFixed(2))}{" "}
                late order-days saved
              </p>
            </div>
            <div>
              <small>Expected cost</small>
              <strong>{money(best.expected_cost_cents)}</strong>
            </div>
          </div>
          <div className="planner">
            <form
              className="card stack"
              onSubmit={(e) => {
                e.preventDefault();
                run(policy);
              }}
            >
              <div className="inline">
                <SlidersHorizontal />
                <h2>Assumptions</h2>
              </div>
              <label>
                Minimize
                <select
                  value={policy.objective}
                  onChange={(e) => update("objective", e.target.value)}
                >
                  <option value="expected_cost">Expected cost</option>
                  <option value="worst_cost">Worst-case cost</option>
                  <option value="max_regret">Maximum regret</option>
                </select>
              </label>
              <div className="fields">
                {costs.map(([k, name]) => (
                  <label key={k}>
                    {name}
                    <input
                      type="number"
                      min="0"
                      step=".01"
                      required={k.includes("fee")}
                      placeholder={
                        k === "budget_cents"
                          ? "Unlimited"
                          : money(p.summary.penalty_cents_per_order_day ?? 500)
                      }
                      value={policy[k] === null ? "" : policy[k] / 100}
                      onChange={(e) =>
                        update(
                          k,
                          e.target.value === ""
                            ? null
                            : Math.round(Number(e.target.value) * 100),
                        )
                      }
                    />
                  </label>
                ))}
              </div>
              <label>
                Expedite by (days)
                <input
                  required
                  type="number"
                  min="1"
                  max="365"
                  value={policy.expedite_days}
                  onChange={(e) => update("expedite_days", +e.target.value)}
                />
              </label>
              <div className="between">
                <b>ETA offsets & weights</b>
                <button
                  type="button"
                  className="bare"
                  aria-label="Add scenario"
                  disabled={policy.cases.length >= 30}
                  onClick={() =>
                    update("cases", [
                      ...policy.cases,
                      {
                        offset_days:
                          Math.max(...policy.cases.map((s) => s.offset_days)) +
                          1,
                        weight: 10,
                      },
                    ])
                  }
                >
                  <Plus />
                </button>
              </div>
              <small>Days from {date(p.revised)} · relative weights</small>
              {policy.cases.map((c, i) => (
                <div className="inline cases" key={i}>
                  {["offset_days", "weight"].map((k) => (
                    <input
                      key={k}
                      aria-label={k + " " + (i + 1)}
                      type="number"
                      required
                      min={k === "weight" ? 1 : -365}
                      max={k === "weight" ? 10000 : 365}
                      value={c[k]}
                      onChange={(e) =>
                        update(
                          "cases",
                          policy.cases.map((v, j) =>
                            j === i
                              ? {
                                  ...v,
                                  [k]:
                                    e.target.value === ""
                                      ? ""
                                      : +e.target.value,
                                }
                              : v,
                          ),
                        )
                      }
                    />
                  ))}
                  <button
                    type="button"
                    aria-label={"Remove scenario " + (i + 1)}
                    disabled={policy.cases.length === 1}
                    className="bare"
                    onClick={() =>
                      update(
                        "cases",
                        policy.cases.filter((v, j) => i !== j),
                      )
                    }
                  >
                    <X />
                  </button>
                </div>
              ))}
              <button className="primary" disabled={busy}>
                Evaluate plans <ArrowRight />
              </button>
              {changed && (
                <small>Changes pending. Results use the last evaluation.</small>
              )}
            </form>
            <div className="stack">
              <section className="card flush">
                <div className="padded">
                  <h2>Strategy comparison</h2>
                  <p>
                    Modeled costs at {money(saved.penalty_cents)} per future
                    late order-day · {saved.penalty_source} rate
                  </p>
                </div>
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        {[
                          "Strategy",
                          "Fee",
                          "Expected",
                          "Worst",
                          "Max regret",
                        ].map((k) => (
                          <th key={k}>{k}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {saved.strategies.map((r) => (
                        <tr
                          key={r.strategy}
                          className={
                            detail?.strategy === r.strategy ? "selected" : ""
                          }
                        >
                          <td>
                            <button
                              disabled={busy}
                              className="link"
                              onClick={async () => {
                                setBusy(true);
                                setError("");
                                try {
                                  await inspect(saved, r.strategy);
                                } catch (e) {
                                  setError(e.message);
                                } finally {
                                  setBusy(false);
                                }
                              }}
                            >
                              {strategy(r.strategy)}
                            </button>
                          </td>
                          {[
                            "fee",
                            "expected_cost",
                            "worst_cost",
                            "max_regret",
                          ].map((k) => (
                            <td key={k}>{money(r[k + "_cents"])}</td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {!!saved.excluded.length && (
                  <details className="padded">
                    <summary>
                      {saved.excluded.length} excluded strategies
                    </summary>
                    {saved.excluded.map((x) => (
                      <p key={x.strategy}>
                        {strategy(x.strategy)} · {x.reason}
                      </p>
                    ))}
                  </details>
                )}
              </section>
              {caseRow && (
                <section className="card">
                  <div className="between wrap">
                    <h2>{strategy(detail.strategy)}</h2>
                    <select
                      aria-label="Arrival scenario"
                      value={index}
                      onChange={(e) => setIndex(+e.target.value)}
                    >
                      {detail.scenarios.map((s, i) => (
                        <option key={i} value={i}>
                          ETA {date(s.supplier_eta, true)}
                        </option>
                      ))}
                    </select>
                  </div>
                  {detail.backup && (
                    <p>
                      {detail.backup.name} · {detail.backup.units} units on{" "}
                      {date(detail.backup.arrival)}
                    </p>
                  )}
                  <div className="line">
                    Effective supplier ETA<b>{date(caseRow.effective_eta)}</b>
                  </div>
                  <div className="line">
                    Production finish<b>{date(caseRow.finish)}</b>
                  </div>
                  <div className="line">
                    Orders vs. waiting
                    <b>
                      {caseRow.earlier_orders} earlier · {caseRow.later_orders}{" "}
                      later
                    </b>
                  </div>
                  <div className="line">
                    Future late order-days
                    <b>{caseRow.future_late_order_days}</b>
                  </div>
                  <div className="line">
                    Scenario cost<b>{money(caseRow.cost_cents)}</b>
                  </div>
                  <details>
                    <summary>
                      Order schedule ({caseRow.schedule.length})
                    </summary>
                    {caseRow.schedule.map((o) => (
                      <div className="line" key={o.order}>
                        {o.order}
                        <b>
                          {date(o.completion)} · {o.change_days}d vs. waiting
                        </b>
                      </div>
                    ))}
                  </details>
                </section>
              )}
              {detail && (
                <form
                  className="card stack"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    setBusy(true);
                    setError("");
                    try {
                      await api("approval/runs/" + p.run_id + "/requests", {
                        strategy: detail.strategy,
                        evaluation: saved.id,
                        reason,
                      });
                      go("approvals");
                    } catch (e) {
                      setError(e.message);
                    } finally {
                      setBusy(false);
                    }
                  }}
                >
                  <h2>Request approval · {strategy(detail.strategy)}</h2>
                  <small>
                    Locks this policy across all arrival scenarios. Execution
                    runs on a factory copy. Fees and penalties are simulated.
                  </small>
                  {status.elapsed !== p.elapsed || status.finished ? (
                    <p>
                      Forecast is historical. Reinvestigate an open shipment to
                      request approval.
                    </p>
                  ) : (
                    <>
                      <label>
                        Decision rationale
                        <input
                          required
                          minLength={2}
                          maxLength={500}
                          value={reason}
                          onChange={(e) => setReason(e.target.value)}
                        />
                      </label>
                      <button
                        className="primary"
                        disabled={busy || changed || reason.trim().length < 2}
                      >
                        Submit for approval
                      </button>
                    </>
                  )}
                </form>
              )}
            </div>
          </div>
        </>
      )}
    </>
  );
}
