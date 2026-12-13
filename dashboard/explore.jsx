import React, { useState } from "react";
import {
  ArrowRight,
  ArrowLeft,
  Play,
  Mail,
  Truck,
  Network,
  ChevronLeft,
  ChevronRight,
  FastForward,
  Layers,
  ScanSearch,
} from "lucide-react";
import { api, snapshot, sample, investigate, date, group } from "./api";

export function Investigation({ data, go, job, reload, refresh }) {
  const { report: r, reports, g, id, p } = data;
  const [compose, setCompose] = useState(!r),
    [mail, setMail] = useState(() => sample(g, r?.report.change_days || 5));
  const a = r?.report;
  function submit(e) {
    e.preventDefault();
    job("Checking supplier claims and projecting impact", async () => {
      const report = await investigate(id, mail);
      await reload(id, report.id);
      setCompose(false);
    });
  }
  return (
    <>
      <div className="between wrap">
        <select
          aria-label="Investigation history"
          value={r?.id || ""}
          onChange={(e) => refresh(id, e.target.value)}
        >
          {reports.length ? (
            reports.map((x) => (
              <option key={x.id} value={x.id}>
                Day {x.elapsed} · {x.report.email.po || "No PO"} ·{" "}
                {x.report.outcome.replaceAll("_", " ")}{" "}
                {date(x.report.revised_arrival)} · {x.id.slice(0, 5)}
              </option>
            ))
          ) : (
            <option>New investigation</option>
          )}
        </select>
        {r && (
          <button onClick={() => setCompose(!compose)}>
            <Mail />
            {compose ? "Show evidence" : "Investigate email"}
          </button>
        )}
      </div>
      {compose && (
        <form className="card stack" onSubmit={submit}>
          <h2>Supplier message</h2>
          <small>
            Edit this simulated email or paste a plain-text message with From
            and Subject headers. Submitting saves a report for this run.
          </small>
          <textarea
            aria-label="Supplier email"
            required
            value={mail}
            onChange={(e) => setMail(e.target.value)}
            maxLength={32000}
          />
          <button className="primary">
            <ScanSearch />
            Investigate message
          </button>
        </form>
      )}
      {r && !compose && (
        <>
          <div className="split">
            <section className="card stack">
              <div className="between">
                <h2>Email evidence</h2>
                <span
                  className={"pill " + (r.incident_id ? "orange" : "neutral")}
                >
                  {a.outcome.replaceAll("_", " ")}
                </span>
              </div>
              <div className="inline">
                <span className="square purple">
                  <Mail />
                </span>
                <div>
                  <b>{a.email.subject || "No subject"}</b>
                  <small>{a.email.sender || "Unverified sender"}</small>
                </div>
              </div>
              {a.email.claims.map((c, i) => (
                <blockquote key={i}>
                  {c.quote}
                  <small>
                    {c.role} · {date(c.date, true)}
                  </small>
                </blockquote>
              ))}
              {!!a.reasons.length && (
                <div className="notice">
                  {a.reasons.map((k) => k.replaceAll("_", " ")).join(" · ")}
                </div>
              )}
              <small>
                Local classifier · {a.model} · Snapshot day {r.elapsed}
              </small>
            </section>
            <section className="card">
              <h2>ERP verification</h2>
              {a.erp ? (
                <>
                  {[
                    ["Supplier", a.erp.supplier.name],
                    ["Purchase order", a.erp.purchase.po],
                    ["Component", a.erp.component.name],
                    ["Quantity", a.erp.purchase.units],
                    ["Promised", date(a.erp.purchase.expected)],
                    ["Revised", date(a.revised_arrival)],
                    ["Uncovered units", a.erp.uncovered_before_receipts],
                  ].map(([k, v]) => (
                    <div className="line" key={k}>
                      {k}
                      <b>{v}</b>
                    </div>
                  ))}
                  <button
                    className="wide"
                    onClick={() =>
                      go("ontology", "purchase:" + a.erp.purchase.po)
                    }
                  >
                    Trace dependencies <Network />
                  </button>
                </>
              ) : (
                <p>Purchase order could not be matched.</p>
              )}
            </section>
          </div>
          {r.incident_id && (
            <div className="card between wrap">
              <div>
                <h2>{a.change_days}-day supplier delay</h2>
                <p>
                  {a.erp.open_orders} open orders use this component at
                  investigation time.
                </p>
              </div>
              {p ? (
                <button className="primary" onClick={() => go("impact")}>
                  View impact <ArrowRight />
                </button>
              ) : (
                <button
                  className="primary"
                  onClick={() =>
                    job("Saving prediction", async () => {
                      await api(
                        "impact/runs/" +
                          id +
                          "/incidents/" +
                          r.incident_id +
                          "/predict",
                        {},
                      );
                      await reload(id);
                    })
                  }
                >
                  Generate forecast
                </button>
              )}
            </div>
          )}
        </>
      )}
    </>
  );
}
export function Ontology({ data, focus, setFocus, go }) {
  const { g } = data,
    keys = Object.keys(g.nodes);
  const [query, setQuery] = useState(""),
    [page, setPage] = useState(0),
    [relation, setRelation] = useState("All");
  const key = g.nodes[focus] ? focus : "component:935",
    node = g.nodes[key];
  const links = g.edges
    .filter((e) => e.start === key || e.end === key)
    .sort((a, b) => a.relation.localeCompare(b.relation));
  const hits = keys.filter((k) =>
    (k + " " + (g.nodes[k].name || ""))
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  const filtered = links.filter(
      (l) => relation === "All" || l.relation === relation,
    ),
    rows = filtered.slice(page * 6, page * 6 + 6);
  function choose(k) {
    setFocus(k);
    setQuery("");
    setPage(0);
    setRelation("All");
  }
  return (
    <>
      <div className="between wrap">
        <div className="search">
          <input
            placeholder="Find an entity by name or ID"
            aria-label="Find entity"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
          {query && (
            <div className="results">
              {hits.slice(0, 15).map((k) => (
                <button key={k} onClick={() => choose(k)}>
                  {k} {g.nodes[k].name}
                </button>
              ))}
              {!hits.length && <p>No matches</p>}
            </div>
          )}
        </div>
        <small>
          {keys.length} entities · {g.edges.length} relationships
        </small>
      </div>
      <div className="split">
        <section className="card">
          <div className="between wrap">
            <h2>Dependency explorer</h2>
            <select
              aria-label="Relationship"
              value={relation}
              onChange={(e) => {
                setPage(0);
                setRelation(e.target.value);
              }}
            >
              {["All", ...new Set(links.map((l) => l.relation))].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
          </div>
          <div className="map">
            <div className="anchor">
              <Network />
              <b>{key}</b>
              {node.name}
            </div>
            <div className="branches">
              {rows.map((e) => {
                const k = e.start === key ? e.end : e.start;
                return (
                  <button key={k + e.relation} onClick={() => choose(k)}>
                    <small>
                      {e.start === key ? "→" : "←"}{" "}
                      {e.relation.replaceAll("_", " ")}{" "}
                      {e.quantity ? "× " + e.quantity : ""}
                    </small>
                    <b>{k}</b>
                    {g.nodes[k].name}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="between">
            <button onClick={() => choose("component:935")}>Reset focus</button>
            <div className="inline">
              <small>
                {page + 1} / {Math.ceil(filtered.length / 6) || 1}
              </small>
              <button
                disabled={!page}
                aria-label="Previous links"
                onClick={() => setPage(page - 1)}
              >
                <ChevronLeft />
              </button>
              <button
                disabled={(page + 1) * 6 >= filtered.length}
                aria-label="More links"
                onClick={() => setPage(page + 1)}
              >
                <ChevronRight />
              </button>
            </div>
          </div>
        </section>
        <section className="card">
          <h2>Entity details</h2>
          <p>{key}</p>
          {Object.entries(node).map(([k, v]) => (
            <div key={k} className="line">
              <span>{k.replaceAll("_", " ")}</span>
              <b>{v ?? "—"}</b>
            </div>
          ))}
          {links
            .filter((e) => e.relation === "offers")
            .map((e) => (
              <div className="line" key={e.vendor}>
                {e.name}
                <b>
                  {e.lead_days} days · ${e.price}
                </b>
              </div>
            ))}
          <button className="wide" onClick={() => go("impact")}>
            Order forecast <ArrowRight />
          </button>
        </section>
      </div>
    </>
  );
}
export function Lab({ data, job, reload, go }) {
  const [seed, setSeed] = useState(42),
    [delay, setDelay] = useState(5),
    [days, setDays] = useState(1);
  function create(e) {
    e.preventDefault();
    job("Creating run and investigating supplier email", async () => {
      const r = await api("erp/runs", {
        seed: Number(seed),
        delay: Number(delay),
      });
      const g = await snapshot(r.id);
      const report = await investigate(r.id, sample(g, Number(delay)));
      await reload(r.id, report.id);
      go("overview");
    });
  }
  function step(e) {
    e.preventDefault();
    job("Advancing factory and syncing records", async () => {
      await api("erp/runs/" + data.id + "/advance", {
        expected_elapsed: data.status.elapsed,
        days: Number(days),
      });
      await reload(data.id);
    });
  }
  return (
    <>
      <div className="two">
        <form className="card stack" onSubmit={create}>
          <div className="inline">
            <span className="square purple">
              <Layers />
            </span>
            <h2>New simulation</h2>
          </div>
          <p>
            Generate 50 bike orders, inject a supplier delay and investigate the
            simulated email. Every experiment starts a separate run on day zero.
          </p>
          <label>
            Demand seed
            <input
              type="number"
              min="0"
              max="2147483647"
              value={seed}
              required
              onChange={(e) => setSeed(e.target.value)}
            />
          </label>
          <label>
            Supplier delay (days)
            <input
              type="number"
              min="0"
              max="365"
              value={delay}
              required
              onChange={(e) => setDelay(e.target.value)}
            />
          </label>
          <button className="primary">
            <Play />
            Create simulation
          </button>
          <small>
            A zero-day delay generates an on-time report without a delay
            forecast.
          </small>
        </form>
        {data && (
          <form className="card stack" onSubmit={step}>
            <div className="inline">
              <span className="square blue">
                <FastForward />
              </span>
              <h2>Advance current run</h2>
            </div>
            <p>
              Run {data.id.slice(0, 8)} · Day {data.status.elapsed}
            </p>
            <div className="line">
              Next production day<b>{date(data.status.next_day, true)}</b>
            </div>
            <div className="line">
              {data.po.po}
              <b>
                {data.po.received
                  ? "Received " + date(data.po.received)
                  : "Due " + date(data.po.expected)}
              </b>
            </div>
            <label>
              Days to advance
              <input
                type="number"
                required
                min="1"
                max="420"
                value={days}
                onChange={(e) => setDays(e.target.value)}
              />
            </label>
            <button disabled={data.status.finished}>
              {data.status.finished ? "Run complete" : "Advance run"}
              <ArrowRight />
            </button>
            <small>
              Advancing commits production in this run. Saved predictions stay
              pinned to their original evidence.
            </small>
          </form>
        )}
      </div>
      {data?.days.length > 0 && (
        <section className="card flush">
          <div className="between padded">
            <h2>Production log</h2>
            <button className="link" onClick={() => go("overview")}>
              Overview <ArrowRight />
            </button>
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Day",
                    "Built",
                    "Units received",
                    "Pedals left",
                    "Overdue",
                    "Status",
                  ].map((t) => (
                    <th key={t}>{t}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.days
                  .slice()
                  .reverse()
                  .map((d) => (
                    <tr key={d.date}>
                      <td>{date(d.date, true)}</td>
                      <td>{d.bikes_built}</td>
                      <td>{d.pedals_received}</td>
                      <td>{d.pedals_remaining}</td>
                      <td>{d.overdue}</td>
                      <td>{d.blocked_part ? "Blocked" : "Operating"}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
