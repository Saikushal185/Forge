import React, { useState } from "react";
import {
  ArrowUpRight,
  ArrowRight,
  Truck,
  ChevronRight,
  ChevronLeft,
  Search,
  Download,
  ChartNoAxesCombined,
} from "lucide-react";
import { date, api, group } from "./api";

export function Metrics({ items }) {
  return (
    <div className="metrics">
      {items.map(([title, value, note]) => (
        <article className="metric" key={title}>
          <b>{title}</b>
          <strong>{value}</strong>
          <small>{note}</small>
        </article>
      ))}
    </div>
  );
}
export function Chart({ data }) {
  const [hover, setHover] = useState(null),
    [mode, setMode] = useState("both");
  const { p, days } = data;
  const daily = p
    ? p.daily.map((d, i) => ({
        ...d,
        incident_bikes: days[i]?.bikes_built ?? d.incident_bikes,
        actual: !!days[i],
        blocked: days[i] ? !!days[i].blocked_part : d.blocked,
      }))
    : days.map((d) => ({
        ...d,
        incident_bikes: d.bikes_built,
        actual: true,
        blocked: !!d.blocked_part,
      }));
  const n = daily.length,
    w = 650,
    h = 212,
    x = (i) => 34 + ((w - 55) * i) / Math.max(n - 1, 1),
    y = (v) => h - 9 * v;
  const tickStep = Math.max(1, Math.ceil(n / 8));
  const path = (k) =>
    daily.map((d, i) => (i ? "L" : "M") + x(i) + " " + y(d[k])).join(" ");
  const stops = [];
  daily.forEach((day, i) => {
    if (!day.blocked) return;
    if (daily[i - 1]?.blocked) stops.at(-1).end = i;
    else stops.push({ start: i, end: i });
  });
  const showDelay = !p || mode !== "base";
  const showBase = p && mode !== "forecast";
  const mark = hover !== null ? daily[hover] : null;
  return (
    <section className="card chart">
      <div className="between">
        <h2>Production timeline</h2>
        {p && (
          <select
            className="compact"
            aria-label="Production series"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
          >
            <option value="both">Compare</option>
            <option value="forecast">With delay</option>
            <option value="base">Baseline</option>
          </select>
        )}
      </div>
      <div className="legend">
        {showDelay && (
          <span>
            <i />
            {p ? "With delay" : "Actual"}
          </span>
        )}
        {showBase && (
          <span>
            <i className="dash" />
            Baseline
          </span>
        )}
        <span className="unit">Bikes / day</span>
      </div>
      {!n ? (
        <p className="empty">Advance the simulation to see production.</p>
      ) : (
        <div className="plot">
          <svg
            viewBox="0 0 650 249"
            role="group"
            tabIndex={0}
            onBlur={() => setHover(null)}
            onFocus={() => setHover(0)}
            onKeyDown={(event) => {
              if (event.key === "Escape") setHover(null);
              if (!["ArrowRight", "ArrowLeft"].includes(event.key)) return;
              event.preventDefault();
              setHover(
                Math.max(
                  0,
                  Math.min(
                    n - 1,
                    (hover ?? 0) + (event.key === "ArrowRight" ? 1 : -1),
                  ),
                ),
              );
            }}
            aria-label="Daily production in bikes. Use left and right arrows to inspect dates."
            onMouseLeave={() => setHover(null)}
          >
            <defs>
              <pattern
                id="stop-lines"
                patternUnits="userSpaceOnUse"
                width="8"
                height="8"
              >
                <path
                  d="M0 8L8 0"
                  stroke="#ebbb78"
                  strokeWidth="1"
                  opacity=".42"
                />
              </pattern>
            </defs>
            {showDelay &&
              stops.map(({ start, end }) => {
                const left = Math.max(34, x(start - 0.5));
                const right = Math.min(w - 21, x(end + 0.5));
                const label =
                  date(daily[start].date) +
                  (start === end ? "" : " – " + date(daily[end].date));
                return (
                  <g key={start}>
                    <rect
                      x={left}
                      y="24"
                      width={right - left}
                      height="188"
                      fill="#fff8eb"
                    />
                    <rect
                      x={left}
                      y="24"
                      width={right - left}
                      height="188"
                      fill="url(#stop-lines)"
                    />
                    <path
                      d={"M" + left + " 24H" + right}
                      stroke="#cf851f"
                      strokeWidth="2"
                    />
                    {right - left > 82 && (
                      <text
                        x={(left + right) / 2}
                        y="15"
                        textAnchor="middle"
                        className="delayText"
                      >
                        {right - left > 174 ? (
                          <>
                            <tspan className="wideLabel">Blocked · </tspan>
                            {label}
                          </>
                        ) : (
                          "Blocked"
                        )}
                      </text>
                    )}
                  </g>
                );
              })}
            {[0, 5, 10, 15, 20].map((v) => (
              <g key={v}>
                <text x="21" textAnchor="end" y={y(v) + 4}>
                  {v}
                </text>
                <path
                  stroke="#e5e8ee"
                  strokeDasharray={v ? "4 4" : ""}
                  d={"M34 " + y(v) + "H629"}
                />
              </g>
            ))}
            {showBase && (
              <path
                d={path("baseline_bikes")}
                fill="none"
                stroke="#858d9b"
                strokeWidth="2"
                strokeDasharray="6 6"
                strokeLinejoin="round"
              />
            )}
            {showDelay && (
              <path
                d={path("incident_bikes")}
                fill="none"
                stroke="var(--accent)"
                strokeWidth="3"
                strokeLinejoin="round"
              />
            )}
            {daily.map((d, i) => (
              <g key={d.date}>
                {i % tickStep === 0 && (
                  <text
                    className={i % (tickStep * 2) ? "minorTick" : ""}
                    x={x(i)}
                    y="239"
                    textAnchor="middle"
                  >
                    {date(d.date)}
                  </text>
                )}
                {showDelay && (n < 35 || i % tickStep === 0 || hover === i) && (
                  <circle
                    cx={x(i)}
                    cy={y(d.incident_bikes)}
                    r={hover === i ? 5 : 3.2}
                    fill={d.actual ? "var(--accent)" : "white"}
                    stroke="var(--accent)"
                    strokeWidth="2"
                  />
                )}
                <rect
                  x={x(i) - 300 / Math.max(n - 1, 1)}
                  width={601 / Math.max(n - 1, 1)}
                  height="225"
                  fill="transparent"
                  onMouseEnter={() => setHover(i)}
                  onClick={() => setHover(i)}
                />
              </g>
            ))}
          </svg>
          {mark && (
            <div
              className="tip"
              aria-live="polite"
              style={{ left: Math.min(60, (hover / n) * 90) + "%" }}
            >
              <b>{date(mark.date)}</b>
              <br />
              {showDelay && (
                <>
                  {mark.actual ? "Actual" : "Projected"} · {mark.incident_bikes}
                  {mark.blocked && " · Blocked"}
                </>
              )}
              {showBase && (
                <>
                  {showDelay && <br />}
                  Baseline · {mark.baseline_bikes}
                </>
              )}
            </div>
          )}
        </div>
      )}
      {p && showDelay && n > 0 && (
        <div className="chartNotes">
          <span>Recorded</span>
          <span>Forecast</span>
          {stops.length > 0 && <span>Blocked</span>}
        </div>
      )}
    </section>
  );
}
function Donut({ data, go }) {
  const n = data.orders.length,
    done = data.orders.filter((o) => o.completed).length,
    late = data.days.at(-1)?.overdue || 0;
  const parts = [
    ["Open, not overdue", n - done - late, "#5550d4"],
    ["Completed", done, "#85909f"],
    ["Overdue", late, "#da8c26"],
  ];
  let offset = 0;
  return (
    <section className="card donut">
      <div className="between">
        <h2>Order status</h2>
        <button
          className="bare"
          title="View orders"
          onClick={() => go("impact")}
        >
          <ArrowUpRight />
        </button>
      </div>
      <div className="ring">
        <svg viewBox="0 0 180 180">
          {parts.map(([label, v, color]) => {
            const length = (v / (n || 1)) * 100,
              start = offset;
            offset += length;
            return (
              <circle
                key={label}
                cx="90"
                cy="90"
                r="76"
                fill="none"
                stroke={color}
                strokeWidth="14"
                pathLength="100"
                strokeDasharray={
                  Math.max(0, length - (v === n ? 0 : 0.65)) + " 100"
                }
                strokeDashoffset={-start}
                transform="rotate(-90 90 90)"
              />
            );
          })}
        </svg>
        <div>
          <strong>{n}</strong>
          <small>Total orders</small>
        </div>
      </div>
      {parts.map(([name, v, color]) => (
        <div className="key" key={name}>
          <span style={{ background: color }} />
          {name}
          <b>{v}</b>
          <small>{Math.round((v / (n || 1)) * 100)}%</small>
        </div>
      ))}
    </section>
  );
}
export function Overview({ data, go, refresh }) {
  const { orders, days, reports, po } = data,
    latest = days.at(-1);
  const incidents = reports.filter(
    (r, i) =>
      r.incident_id &&
      reports.findIndex((a) => a.incident_id === r.incident_id) === i,
  );
  const total = orders.reduce((s, o) => s + o.units, 0);
  return (
    <>
      <section className="shipments" aria-label="Supplier incidents">
        {incidents.map(({ id, report: r }) => (
          <div className="shipment" key={id}>
            <Truck />
            <div>
              <b>{r.erp.component.name}</b>
              <span className={po.received ? "received" : "delayed"}>
                {po.received
                  ? "Received"
                  : r.change_days +
                    (r.change_days === 1 ? " day late" : " days late")}
              </span>
              <small>
                {r.erp.supplier.name} · {r.erp.purchase.po}
              </small>
            </div>
            <div className="arrival">
              <small>Supplier estimate</small>
              <div>
                {date(r.erp.purchase.expected)} <ArrowRight />{" "}
                <b>{date(r.revised_arrival)}</b>
              </div>
            </div>
            <button
              className="link"
              onClick={() => {
                refresh(data.id, id);
                go("incidents");
              }}
            >
              View incidents <ArrowRight />
            </button>
          </div>
        ))}
        {!incidents.length && (
          <div className="shipment">
            <Truck /> No supplier delays recorded
            <button className="link" onClick={() => go("incidents")}>
              View incidents <ArrowRight />
            </button>
          </div>
        )}
      </section>
      <Metrics
        items={[
          [
            "Bikes produced",
            days.reduce((s, d) => s + d.bikes_built, 0),
            "of " + total + " bikes ordered",
          ],
          [
            "Open orders",
            latest?.open_orders ?? orders.length,
            "of " + orders.length + " customer orders",
          ],
          [
            "Overdue orders",
            latest?.overdue ?? 0,
            "of " + (latest?.open_orders ?? orders.length) + " open orders",
          ],
          [
            "Blocked days",
            days.filter((d) => d.blocked_part).length,
            data.p
              ? data.p.summary.blocked_days + " in full forecast"
              : "Observed to date",
          ],
        ]}
      />
      <div className="split">
        <Chart data={data} />
        <Donut data={data} go={go} />
      </div>
    </>
  );
}
export function Need({ go }) {
  return (
    <section className="card empty">
      <h2>No impact forecast selected</h2>
      <p>
        Investigate a delay or select a verified report to project its impact.
      </p>
      <button className="primary" onClick={() => go("incidents")}>
        Open incidents <ArrowRight />
      </button>
    </section>
  );
}
export function Impact({ data, go }) {
  const [filter, setFilter] = useState("All"),
    [query, setQuery] = useState(""),
    [page, setPage] = useState(0);
  const { p } = data;
  if (!p) return <Need go={go} />;
  const s = p.summary,
    rows = p.orders.filter(
      (r) =>
        (filter === "All" ||
          (filter === "Newly late"
            ? r.newly_late
            : filter === "Overdue"
              ? r.already_overdue
              : !r.observed_completion)) &&
        (r.order + " " + r.model).toLowerCase().includes(query.toLowerCase()),
    );
  const csv = () => {
    const cols = Object.keys(p.orders[0]),
      a = document.createElement("a");
    a.download = "forge-impact.csv";
    a.href = URL.createObjectURL(
      new Blob(
        [
          [
            cols.join(","),
            ...rows.map((r) => cols.map((k) => r[k]).join(",")),
          ].join("\n"),
        ],
        { type: "text/csv" },
      ),
    );
    a.click();
    URL.revokeObjectURL(a.href);
  };
  return (
    <>
      <Metrics
        items={[
          ["Newly late", s.newly_late, "Compared with baseline"],
          ["Extra order-days", s.added_late_order_days, "Cumulative lateness"],
          [
            "Blocked days",
            s.blocked_days,
            s.forecast_blocked_days + " remaining at forecast",
          ],
          [
            "Finish delay",
            s.finish_slip_days + " days",
            "Finish on " + date(p.daily.at(-1).date),
          ],
        ]}
      />
      <div className="split">
        <Chart data={{ ...data, days: data.days.slice(0, p.elapsed) }} />
        <section className="card">
          <h2>Forecast basis</h2>
          <p>
            {p.po} · Day {p.elapsed}
          </p>
          {[
            ["Expected", date(p.expected)],
            ["Revised ETA", date(p.revised)],
            ["Daily capacity", p.capacity + " bikes"],
            ["Baseline late", s.baseline_late],
            ["Projected late", s.incident_late],
          ].map(([k, v]) => (
            <div className="line" key={k}>
              {k}
              <b>{v}</b>
            </div>
          ))}
          <button className="primary wide" onClick={() => go("recovery")}>
            Compare recovery plans <ArrowRight />
          </button>
        </section>
      </div>
      <section className="card flush">
        <div className="between padded wrap">
          <h2>Order forecast ({rows.length})</h2>
          <div className="inline wrap">
            <input
              aria-label="Search orders"
              placeholder="Search order or model"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(0);
              }}
            />
            <select
              aria-label="Order filter"
              value={filter}
              onChange={(e) => {
                setFilter(e.target.value);
                setPage(0);
              }}
            >
              {["All", "Newly late", "Overdue", "Open"].map((x) => (
                <option key={x}>{x}</option>
              ))}
            </select>
            <button onClick={csv}>
              <Download />
              CSV
            </button>
          </div>
        </div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Order",
                  "Model",
                  "Bikes",
                  "Due",
                  "Baseline",
                  "With delay",
                  "Extra late days",
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.slice(page * 10, page * 10 + 10).map((o) => (
                <tr key={o.order}>
                  <td>
                    <button
                      className="link"
                      onClick={() => go("ontology", "order:" + o.order)}
                    >
                      {o.order}
                    </button>
                  </td>
                  <td>{o.model}</td>
                  <td>{o.units}</td>
                  <td>{date(o.due)}</td>
                  <td>{date(o.baseline)}</td>
                  <td>{date(o.incident)}</td>
                  <td>
                    <span
                      className={
                        "pill " + (o.added_late_days ? "orange" : "green")
                      }
                    >
                      {o.added_late_days}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="between padded">
          <small>
            Page {page + 1} of {Math.ceil(rows.length / 10) || 1}
          </small>
          <div className="inline">
            <button
              aria-label="Previous"
              disabled={!page}
              onClick={() => setPage(page - 1)}
            >
              <ChevronLeft />
            </button>
            <button
              aria-label="Next"
              disabled={(page + 1) * 10 >= rows.length}
              onClick={() => setPage(page + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        </div>
      </section>
    </>
  );
}
