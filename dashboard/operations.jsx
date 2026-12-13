import React, { useState } from "react";
import {
  Boxes,
  PackageCheck,
  Clock3,
  TriangleAlert,
  ArrowUpRight,
  ArrowRight,
  Truck,
  ChevronRight,
  ChevronLeft,
  Search,
  Download,
  CalendarClock,
  Factory,
  Timer,
  ChartNoAxesCombined,
} from "lucide-react";
import { date, api, group } from "./api";

export function Metrics({ items }) {
  return (
    <div className="metrics">
      {items.map(([title, value, note, Icon, tone]) => (
        <article className="card metric" key={title}>
          <div className="between">
            <b>{title}</b>
            <span className={"square " + tone}>
              <Icon />
            </span>
          </div>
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
  const path = (k) =>
    daily.map((d, i) => (i ? "L" : "M") + x(i) + " " + y(d[k])).join(" ");
  const first = daily.findIndex((d) => d.blocked),
    last = daily.findLastIndex((d) => d.blocked);
  const left = Math.max(34, x(first - 0.5)),
    right = Math.min(w - 21, x(last + 0.5));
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
        {mode !== "base" && (
          <span>
            <i />
            {p ? "With delay" : "Actual"}
          </span>
        )}
        {p && mode !== "forecast" && (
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
            role="img"
            aria-label="Bikes produced per day, including projected production"
            onMouseLeave={() => setHover(null)}
          >
            <defs>
              <linearGradient id="area" x1="0" y1="0" x2="0" y2="1">
                <stop stopColor="#665aff" stopOpacity=".19" />
                <stop offset="1" stopColor="#665aff" stopOpacity=".018" />
              </linearGradient>
            </defs>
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
            {first >= 0 && mode !== "base" && (
              <g>
                <rect
                  x={left}
                  y="22"
                  width={right - left}
                  height="190"
                  fill="#fff4e9"
                  opacity=".85"
                />
                {right - left > 85 && (
                  <text
                    x={(left + right) / 2}
                    y="13"
                    className="delayText"
                    textAnchor="middle"
                  >
                    Blocked
                  </text>
                )}
              </g>
            )}
            {mode !== "base" && (
              <path
                d={path("incident_bikes") + " L" + x(n - 1) + " 212 L34 212Z"}
                fill="url(#area)"
              />
            )}
            {mode !== "forecast" && p && (
              <path
                d={path("baseline_bikes")}
                fill="none"
                stroke="#a3aab9"
                strokeWidth="2.5"
                strokeDasharray="6 6"
                strokeLinejoin="round"
              />
            )}
            {mode !== "base" && (
              <path
                d={path("incident_bikes")}
                fill="none"
                stroke="#5a52ed"
                strokeWidth="3"
                strokeLinejoin="round"
              />
            )}
            {daily.map((d, i) => (
              <g key={d.date}>
                {i % Math.max(1, Math.ceil(n / 8)) === 0 && (
                  <text x={x(i)} y="239" textAnchor="middle">
                    {date(d.date)}
                  </text>
                )}
                {mode !== "base" && (n < 35 || hover === i) && (
                  <circle
                    cx={x(i)}
                    cy={y(d.incident_bikes)}
                    r={hover === i ? 5 : 3.8}
                    fill={d.actual ? "#5952ea" : "white"}
                    stroke="#5952ea"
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
              style={{ left: Math.min(71, (hover / n) * 90) + "%" }}
            >
              <b>{date(mark.date)}</b>
              <br />
              {mark.actual ? "Actual" : "Projected"} · {mark.incident_bikes}
              {p && (
                <>
                  <br />
                  Baseline · {mark.baseline_bikes}
                </>
              )}
            </div>
          )}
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
    ["Open, not overdue", n - done - late, "#6056ee"],
    ["Completed", done, "#19b496"],
    ["Overdue", late, "#f59b47"],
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
            const length = (v / n) * 100,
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
                strokeWidth="19"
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
          <small>{Math.round((v / n) * 100)}%</small>
        </div>
      ))}
    </section>
  );
}
export function Overview({ data, go, refresh }) {
  const { orders, days, reports, g, po } = data,
    latest = days.at(-1);
  const incidents = reports.filter(
    (r, i) =>
      r.incident_id &&
      reports.findIndex((a) => a.incident_id === r.incident_id) === i,
  );
  const total = orders.reduce((s, o) => s + o.units, 0);
  return (
    <>
      <Metrics
        items={[
          [
            "Bikes produced",
            days.reduce((s, d) => s + d.bikes_built, 0),
            "of " + total + " bikes ordered",
            Factory,
            "purple",
          ],
          [
            "Open orders",
            latest?.open_orders ?? orders.length,
            "of " + orders.length + " customer orders",
            Boxes,
            "blue",
          ],
          [
            "Overdue orders",
            latest?.overdue ?? 0,
            "Past the due date",
            Clock3,
            "orange",
          ],
          [
            "Blocked days",
            days.filter((d) => d.blocked_part).length,
            data.p
              ? data.p.summary.blocked_days + " total in delay forecast"
              : "Observed to date",
            TriangleAlert,
            "red",
          ],
        ]}
      />
      <div className="split">
        <Chart data={data} />
        <Donut data={data} go={go} />
      </div>
      <section className="card flush">
        <div className="between padded">
          <h2>Supplier incidents</h2>
          <button className="link" onClick={() => go("incidents")}>
            View incidents <ArrowRight />
          </button>
        </div>
        {incidents.length ? (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Supplier",
                    "Purchase order",
                    "Component",
                    "Delay",
                    "Status",
                    "",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {incidents.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <div className="inline">
                        <span className="square neutral">
                          <Truck />
                        </span>
                        <b>{r.report.erp.supplier.name}</b>
                      </div>
                    </td>
                    <td>{r.report.erp.purchase.po}</td>
                    <td>{r.report.erp.component.name}</td>
                    <td>
                      <b className="warm">+{r.report.change_days} days</b>
                    </td>
                    <td>
                      <span
                        className={"pill " + (po.received ? "green" : "red")}
                      >
                        {po.received ? "Received" : "Delayed"}
                      </span>
                    </td>
                    <td>
                      <button
                        className="bare"
                        aria-label="Inspect incident"
                        onClick={() => {
                          refresh(data.id, r.id);
                          go("incidents");
                        }}
                      >
                        <ChevronRight />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="empty">No supplier delays recorded for this run.</p>
        )}
      </section>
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
          [
            "Newly late",
            s.newly_late,
            "Compared with baseline",
            CalendarClock,
            "orange",
          ],
          [
            "Extra order-days",
            s.added_late_order_days,
            "Cumulative lateness",
            Timer,
            "purple",
          ],
          [
            "Blocked days",
            s.blocked_days,
            s.forecast_blocked_days + " remaining at forecast",
            Factory,
            "red",
          ],
          [
            "Finish delay",
            s.finish_slip_days + " days",
            "Last order completes " + date(p.daily.at(-1).date),
            PackageCheck,
            "blue",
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
