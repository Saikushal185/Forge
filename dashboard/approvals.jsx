import React, { useEffect, useState } from "react";
import { api, date, money, strategy } from "./api";
import { ClipboardCheck, ArrowRight, CheckCircle2, Play } from "lucide-react";

export default function Approvals({ data, go, job, reload }) {
  const [requests, setRequests] = useState(null),
    [error, setError] = useState("");
  const read = async () =>
    setRequests(await api("approval/runs/" + data.id + "/requests"));
  useEffect(() => {
    read().catch((e) => setError(e.message));
  }, [data]);
  if (error) return <div className="error">{error}</div>;
  if (!requests) return <p>Loading approval history…</p>;
  if (!requests.length)
    return (
      <section className="card empty">
        <h2>No requests for this run</h2>
        <p>Choose a strategy in Recovery and submit it for review.</p>
        <button onClick={() => go("recovery")}>
          Open recovery <ArrowRight />
        </button>
      </section>
    );
  return requests.map((r) => (
    <Request key={r.id} {...{ r, read, data, job, reload, go }} />
  ));
}

function Request({ r, read, data, job, reload, go }) {
  const [note, setNote] = useState(""),
    [key, setKey] = useState(""),
    [action, setAction] = useState("approve");
  const p = r.plan,
    last = r.events.at(-1),
    result = last.outcome;
  const stale = r.plan.elapsed !== data.status.elapsed || data.status.finished;
  const pending = r.status === "pending";
  const submit = (e) => {
    e.preventDefault();
    const operation = pending ? action : "execute";
    const token = key.trim();
    setKey("");
    job(
      operation === "execute"
        ? "Replaying both factory schedules"
        : "Recording decision",
      async () => {
        await api(
          "approval/requests/" + r.id + "/" + operation,
          { reason: note },
          pending ? { "X-Reviewer-Key": token } : {},
        );
        setNote("");
        await read();
      },
    );
  };
  return (
    <>
      <section className="card between wrap highlight">
        <div>
          <div className="inline">
            <h2>{strategy(p.strategy)}</h2>
            <span
              className={
                "pill " +
                (pending ? "orange" : r.status === "rejected" ? "red" : "green")
              }
            >
              {r.status}
            </span>
          </div>
          <p>
            {p.po} · Day {p.elapsed} · Request {r.id.slice(0, 8)}
          </p>
        </div>
        <div>
          <small>Intervention fee</small>
          <strong>{money(p.fee_cents)}</strong>
        </div>
      </section>
      <div className="two">
        <section className="card stack">
          <h2>Decision record</h2>
          <div>
            <div className="line">
              Projected savings<b>{money(p.expected_savings_cents)}</b>
            </div>
            <div className="line">
              Projected late order-days saved
              <b>{p.expected_saved_order_days}</b>
            </div>
            <div className="line">
              Penalty per late order-day<b>{money(p.penalty_cents)}</b>
            </div>
            {p.backup && (
              <div className="line">
                Backup supply
                <b>
                  {p.backup.units} units · {p.backup.name}
                </b>
              </div>
            )}
            {!!p.expedite_days && (
              <div className="line">
                Expedite by<b>Up to {p.expedite_days} days</b>
              </div>
            )}
          </div>
          <h2>Audit trail</h2>
          {r.events.map((e) => (
            <blockquote key={e.seq}>
              <b>
                #{e.seq} · {e.event}
              </b>
              <p>{e.reason}</p>
              <small>
                {e.actor} · {new Date(e.recorded).toLocaleString()}
              </small>
            </blockquote>
          ))}
          <details>
            <summary>Evidence references</summary>
            <p style={{ overflowWrap: "anywhere" }}>
              Evaluation {r.evaluation}
              <br />
              Prediction {p.prediction_id}
              <br />
              Request {r.id}
            </p>
          </details>
        </section>
        {result ? (
          <section className="card stack">
            <div className="inline">
              <CheckCircle2 />
              <h2>Simulated outcomes</h2>
            </div>
            <div className="line">
              Net savings vs. waiting<b>{money(result.savings_cents)}</b>
            </div>
            <div className="line">
              Orders completed earlier / later
              <b>
                {result.earlier} / {result.later}
              </b>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    <th>From decision</th>
                    <th>Wait</th>
                    <th>Executed</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ["Future late order-days", "future_late_order_days"],
                    ["Blocked days", "blocked_days"],
                    ["Late orders", "late_orders"],
                    ["Finish", "finish"],
                    ["Cost", "cost_cents"],
                  ].map(([name, field]) => (
                    <tr key={field}>
                      <td>{name}</td>
                      {[result.wait, result.actual].map((v, i) => (
                        <td key={i}>
                          {field === "cost_cents"
                            ? money(v[field])
                            : field === "finish"
                              ? date(v[field])
                              : v[field]}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <small>
              Same starting inventory and supplier delay. Cost includes
              simulated fees and future penalties.
            </small>
            <button
              onClick={() =>
                job("Loading executed factory", async () => {
                  await reload(result.branch_id);
                  go("overview");
                })
              }
            >
              Inspect factory copy <ArrowRight />
            </button>
            <details>
              <summary>Compare order completion dates</summary>
              {result.orders.map((o) => (
                <div className="line" key={o.order}>
                  {o.order}
                  <b>
                    {date(o.wait)} → {date(o.actual)}
                  </b>
                </div>
              ))}
            </details>
          </section>
        ) : r.status === "rejected" ? (
          <section className="card">
            <h2>Request rejected</h2>
            <p>No factory changes were made.</p>
          </section>
        ) : (
          <form className="card stack" onSubmit={submit}>
            <div className="inline">
              <ClipboardCheck />
              <h2>{pending ? "Review request" : "Execute approved plan"}</h2>
            </div>
            {stale && (
              <p className="notice">
                The source run changed. This request cannot be approved or
                executed.
              </p>
            )}
            {pending && (
              <>
                <label>
                  Decision
                  <select
                    value={action}
                    onChange={(e) => setAction(e.target.value)}
                  >
                    <option value="approve">Approve</option>
                    <option value="reject">Reject</option>
                  </select>
                </label>
                <label>
                  Local reviewer key
                  <input
                    type="password"
                    autoComplete="off"
                    required
                    value={key}
                    onChange={(e) => setKey(e.target.value)}
                  />
                </label>
                <small style={{ overflowWrap: "anywhere" }}>
                  Open %LOCALAPPDATA%\Forge\reviewer.key on this PC. The key is
                  cleared on submission.
                </small>
              </>
            )}
            <label>
              {pending ? "Reviewer note" : "Execution note"}
              <textarea
                maxLength={500}
                minLength={2}
                required
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>
            <small>
              {pending
                ? "An approval authorizes a separate execution step."
                : "Completes a new factory copy and compares it with waiting. The original run is preserved."}
            </small>
            <button
              className="primary"
              disabled={
                note.trim().length < 2 ||
                (stale && (!pending || action === "approve"))
              }
            >
              {pending ? (
                action === "approve" ? (
                  "Approve plan"
                ) : (
                  "Reject plan"
                )
              ) : (
                <>
                  <Play />
                  Execute on copy
                </>
              )}
            </button>
          </form>
        )}
      </div>
    </>
  );
}
