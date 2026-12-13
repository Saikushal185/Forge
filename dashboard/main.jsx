import React, { useState, useEffect, useRef } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  TriangleAlert,
  Network,
  ChartNoAxesCombined,
  Route,
  FlaskConical,
  PanelLeft,
  ChevronRight,
  ChevronDown,
  RefreshCw,
  Factory,
  CalendarDays,
  X,
  Activity,
  Check,
  LoaderCircle,
  CircleAlert,
  Play,
  Boxes,
  ClipboardCheck,
} from "lucide-react";
import "@fontsource-variable/inter/index.css";
import "./style.css";
import { api, loadRun, date } from "./api";
import { Overview, Impact } from "./operations";
import { Investigation, Lab, Ontology } from "./explore";
import Recovery from "./recovery";
import Approvals from "./approvals";

const pages = [
  ["overview", "Overview", LayoutDashboard, Overview, "Operations overview"],
  [
    "incidents",
    "Incidents",
    TriangleAlert,
    Investigation,
    "Incident investigation",
  ],
  ["ontology", "Ontology", Network, Ontology, "Business ontology"],
  ["impact", "Impact analysis", ChartNoAxesCombined, Impact, "Impact analysis"],
  ["recovery", "Recovery", Route, Recovery, "Recovery workspace"],
  ["approvals", "Approvals", ClipboardCheck, Approvals, "Approvals & outcomes"],
  ["lab", "Simulation lab", FlaskConical, Lab, "Simulation lab"],
];
function App() {
  const [view, setView] = useState(location.hash.slice(1)),
    [runs, setRuns] = useState([]),
    [data, setData] = useState(null);
  const [pending, setPending] = useState(false);
  const [busy, setBusy] = useState("Connecting to Forge"),
    [error, setError] = useState(""),
    [fold, setFold] = useState(false),
    [drawer, setDrawer] = useState(false);
  const [system, setSystem] = useState(false),
    [health, setHealth] = useState(null);
  const [focus, setFocus] = useState("component:935");
  const [slug, label, , Page, title] =
    pages.find((v) => v[0] === view) || pages[0];
  function go(key, node) {
    if (node) setFocus(node);
    location.hash = key;
    setDrawer(false);
    setView(key);
    window.scrollTo(0, 0);
  }
  async function job(message, fn) {
    setPending(true);
    setBusy(message);
    setError("");
    try {
      await fn();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
      setPending(false);
    }
  }
  async function reload(id = data?.id, selected = data?.report?.id) {
    const list = await api("erp/runs");
    setRuns(list);
    const requested = new URLSearchParams(location.search).get("run");
    const current =
      list.find((r) => r.id === id) ||
      list.find((r) => r.id === requested) ||
      list.find((r) => r.id === localStorage.forgeRun) ||
      list[0];
    if (!current) {
      setData(null);
      go("lab");
      return;
    }
    const result = await loadRun(current.id, selected);
    localStorage.forgeRun = current.id;
    history.replaceState(null, "", "?run=" + current.id + location.hash);
    setData(result);
  }
  const refresh = (id, selected) =>
    job("Syncing ERP snapshot", () => reload(id, selected));
  useEffect(() => {
    refresh();
    const listener = () => {
      setView(location.hash.slice(1));
      setDrawer(false);
    };
    window.addEventListener("hashchange", listener);
    return () => window.removeEventListener("hashchange", listener);
  }, []);
  async function check() {
    setSystem(true);
    setHealth(null);
    setHealth(
      await Promise.all(
        ["erp", "graph", "agent", "impact", "recovery", "approval"].map(
          async (s) => {
            try {
              return (await api(s + "/openapi.json")).info.title;
            } catch {
              return null;
            }
          },
        ),
      ),
    );
  }
  const count = data
    ? new Set(
        data.reports.filter((r) => r.incident_id).map((r) => r.incident_id),
      ).size
    : 0;
  const day = data?.days.at(-1)?.date || data?.status.next_day;
  return (
    <div
      className={"shell " + (fold ? "fold " : "") + (drawer ? "drawer" : "")}
    >
      {drawer && <div className="scrim" onClick={() => setDrawer(false)} />}
      <aside>
        <div className="brand">
          <img src="/forge.svg" width="32" alt="" />
          Forge
          <button
            className="bare mobile"
            onClick={() => setDrawer(false)}
            aria-label="Close navigation"
          >
            <X />
          </button>
        </div>
        <div className="plant">
          <span className="square">
            <Factory />
          </span>
          <div>
            <b>Apex Cycles</b>
            <small>Manufacturing</small>
          </div>
        </div>
        <nav>
          {pages.map(([key, name, Icon], i) => (
            <React.Fragment key={key}>
              {(i === 0 || i === 3) && (
                <div className="navtitle">
                  {i === 0 ? "Workspace" : "Planning"}
                </div>
              )}
              <a
                href={"#" + key}
                aria-current={key === slug ? "page" : undefined}
                onClick={() => setDrawer(false)}
              >
                <Icon />
                {name}
                {i === 1 && count > 0 && <span className="count">{count}</span>}
              </a>
            </React.Fragment>
          ))}
        </nav>
        <footer>
          <button onClick={check} className="bare service">
            <Activity />
            Service status
            <ChevronRight />
          </button>
          <div className="profile">
            <span>AC</span>
            <div>
              <b>Apex Cycles</b>
              <small>Operations team</small>
            </div>
          </div>
        </footer>
      </aside>
      <div className="work">
        <header>
          <button
            aria-label="Toggle navigation"
            className="bare"
            onClick={() =>
              matchMedia("(max-width:900px)").matches
                ? setDrawer(!drawer)
                : setFold(!fold)
            }
          >
            <PanelLeft />
          </button>
          <i />
          <span className="crumb">
            Workspace
            <ChevronRight />
          </span>
          <b>{label}</b>
          <div className="spacer" />
          {data && (
            <>
              <span className="calendar">
                <CalendarDays />
                {date(day, true)}
              </span>
              <i className="calendar" />
              <label className="switch">
                <Boxes />
                <span>Run {data.id.slice(0, 6)}</span>
                <ChevronDown />
                <select
                  aria-label="Choose simulation run"
                  value={data.id}
                  onChange={(e) => refresh(e.target.value)}
                >
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.id.slice(0, 8)} · Day {r.elapsed}
                      {r.finished ? " · Complete" : ""}
                    </option>
                  ))}
                </select>
              </label>
            </>
          )}
          <button
            className="bare"
            title="Refresh snapshot"
            aria-label="Refresh snapshot"
            disabled={!!busy}
            onClick={() => refresh()}
          >
            <RefreshCw className={busy ? "spin" : ""} />
          </button>
        </header>
        <main>
          <div className="title">
            <div>
              <h1>{title}</h1>
              {data && (
                <div className="subtitle">
                  <span
                    className={"dot " + (data.status.finished ? "green" : "")}
                  />
                  Simulation {data.status.finished ? "complete" : "paused"}
                  <em />
                  Day {data.status.elapsed}
                  {data.p && data.p.elapsed !== data.status.elapsed && (
                    <> · Forecast from day {data.p.elapsed}</>
                  )}
                </div>
              )}
            </div>
            {slug === "overview" && (
              <button className="primary" onClick={() => go("lab")}>
                <Play size={16} />
                Run simulation
              </button>
            )}
            {slug !== "overview" && slug !== "lab" && data && (
              <button onClick={() => go("overview")}>
                Overview
                <LayoutDashboard />
              </button>
            )}
          </div>
          {error && (
            <div className="error">
              <CircleAlert />
              {error}
              <button onClick={() => refresh()}>Retry sync</button>
            </div>
          )}
          {(data || slug === "lab") && (
            <Page
              key={data?.id + slug + data?.report?.id}
              {...{ data, go, job, reload, refresh, focus, setFocus }}
            />
          )}
          {busy && (
            <div className={pending ? "modal" : "loading"} role="status">
              <div className="card inline">
                <LoaderCircle className="spin" />
                {busy}…
              </div>
            </div>
          )}
        </main>
      </div>
      {system && (
        <div className="modal" onClick={() => setSystem(false)}>
          <section className="card" onClick={(e) => e.stopPropagation()}>
            <div className="between">
              <h2>Service status</h2>
              <button
                className="bare"
                aria-label="Close"
                onClick={() => setSystem(false)}
              >
                <X />
              </button>
            </div>
            {[
              "ERP",
              "Ontology",
              "Investigation",
              "Impact",
              "Recovery",
              "Approval",
            ].map((s, i) => (
              <div className="line" key={s}>
                <span>{s}</span>
                <b>
                  {health
                    ? health[i]
                      ? "Online"
                      : "Unavailable"
                    : "Checking…"}
                </b>
              </div>
            ))}
          </section>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
