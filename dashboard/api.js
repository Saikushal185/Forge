export async function api(path, body, headers = {}) {
  const response = await fetch("/api/" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(90000),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw Error(
      path.split("/")[0] +
        " · " +
        (Array.isArray(error.detail)
          ? error.detail.map((x) => x.msg).join(", ")
          : error.detail || "Service unavailable (" + response.status + ")"),
    );
  }
  return response.json();
}
export const plus = (date, n) =>
  new Date(Date.parse(date) + n * 86400000).toISOString().slice(0, 10);
export const date = (d, long = false) =>
  d
    ? new Date(d).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: long ? "numeric" : undefined,
        timeZone: "UTC",
      })
    : "—";
export const money = (c) =>
  (c / 100).toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
export const strategy = (s) =>
  s
    .split("+")
    .map((x) =>
      x.startsWith("backup")
        ? "Backup " + x.slice(7)
        : x[0].toUpperCase() + x.slice(1),
    )
    .join(" + ");
export const group = (g, source) =>
  Object.values(g.nodes).filter((n) => n.source === source);
export async function snapshot(id) {
  const { elapsed } = await api("graph/runs/" + id + "/sync", {});
  return api("graph/runs/" + id + "/graph?elapsed=" + elapsed);
}
export function sample(g, delay) {
  const po = group(g, "purchase-orders")[0];
  const sender = g.nodes["supplier:" + po.vendor].name;
  const part = g.nodes["component:" + po.part].name;
  return (
    "From: " +
    sender +
    " <shipping@vendor" +
    po.vendor +
    ".example>\nSubject: " +
    po.po +
    " delivery update\n\nWe expect all " +
    po.units +
    " units of " +
    part +
    " to arrive on " +
    plus(po.expected, delay) +
    ". The original delivery date was " +
    po.expected +
    "."
  );
}
export async function investigate(id, raw) {
  const report = await api("agent/runs/" + id + "/investigate", { raw });
  if (report.incident_id)
    await api(
      "impact/runs/" + id + "/incidents/" + report.incident_id + "/predict",
      {},
    );
  return report;
}
export async function loadRun(id, selected) {
  const [g, reports, forecasts] = await Promise.all([
    snapshot(id),
    api("agent/runs/" + id + "/investigations"),
    api("impact/runs/" + id + "/predictions"),
  ]);
  const report =
    reports.find((r) => r.id === selected) ||
    reports.find((r) => r.incident_id) ||
    reports[0];
  const forecast = forecasts.find((f) => f.forecast.report_id === report?.id);
  const p = forecast ? await api("impact/predictions/" + forecast.id) : null;
  const orders = group(g, "orders").sort(
    (a, b) =>
      a.due.localeCompare(b.due) || a.order_id.localeCompare(b.order_id),
  );
  const days = group(g, "production").sort((a, b) =>
    a.date.localeCompare(b.date),
  );
  const po = group(g, "purchase-orders")[0];
  return { g, reports, report, p, orders, days, po, id, status: g.status };
}
