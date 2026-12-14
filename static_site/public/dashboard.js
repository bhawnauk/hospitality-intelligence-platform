// Static renderer for the dashboard defined in metabase/dashboard_spec.py.
// data/dashboard.json holds the tabs and cards; data/<period>.json holds each
// card's query result for that period, built by static_site/build.py.

const PALETTE = ["#509EE3", "#88BF4D", "#A989C5", "#EF8C8C", "#F9D45C", "#F2A86F", "#98D9D9", "#7172AD"];
const state = { meta: null, data: null, tab: 0, period: "2025", charts: [] };
const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ---------- formatting ---------------------------------------------------
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const isDate = (v) => typeof v === "string" && /^\d{4}-\d{2}-\d{2}/.test(v);
const fmtDate = (v) => { const [y, m, d] = v.slice(0, 10).split("-"); return `${+d} ${MONTHS[m - 1]} ${y}`; };
const fmtMonth = (v) => { const [y, m] = v.slice(0, 7).split("-"); return `${MONTHS[m - 1]} ${y}`; };

function colSettings(viz, col) {
  return (viz.column_settings || {})[`["name","${col}"]`] || {};
}
function colTitle(viz, col) {
  const s = colSettings(viz, col);
  if (s.column_title) return s.column_title;
  const ss = (viz.series_settings || {})[col];
  if (ss && ss.title) return ss.title;
  return col.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}
function fmt(v, s = {}, compact = false) {
  if (v === null || v === undefined) return "–";
  if (typeof v !== "number") return isDate(v) ? fmtDate(v) : String(v);
  if (s.number_style === "percent") return (v * 100).toFixed(s.decimals ?? 1) + "%";
  if (s.number_style === "currency") {
    if (compact && Math.abs(v) >= 1000) return "£" + (v / 1000).toLocaleString("en-GB", { maximumFractionDigits: 1 }) + "k";
    return (v < 0 ? "-£" : "£") + Math.abs(v).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  }
  if (s.decimals !== undefined) return v.toLocaleString("en-GB", { minimumFractionDigits: s.decimals, maximumFractionDigits: s.decimals });
  if (s.number_style === "decimal") return v.toLocaleString("en-GB", { maximumFractionDigits: s.maximumFractionDigits ?? 0 });
  if (compact && Math.abs(v) >= 10000) return (v / 1000).toLocaleString("en-GB", { maximumFractionDigits: 1 }) + "k";
  return v.toLocaleString("en-GB", { maximumFractionDigits: 2 });
}

function markdown(text) {
  return text.split(/\n{2,}|\n(?=#)/).map((block) => {
    const inline = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
    if (block.startsWith("## ")) {
      const [head, ...rest] = block.slice(3).split("\n");
      return `<h2>${inline(head)}</h2>` + (rest.length ? `<p>${inline(rest.join(" "))}</p>` : "");
    }
    return `<p>${inline(block.replace(/\n/g, " "))}</p>`;
  }).join("");
}

// ---------- cards ------------------------------------------------------------
function renderScalar(body, card, res) {
  const v = res.rows.length ? res.rows[0][0] : null;
  body.innerHTML = `<div class="kpi-value">${esc(fmt(v, colSettings(card.viz, res.cols[0])))}</div>`;
}

function renderTable(body, card, res) {
  const head = res.cols.map((c) => `<th>${esc(colTitle(card.viz, c))}</th>`).join("");
  const rows = res.rows.map((r) => "<tr>" + r.map((v, i) => {
    const s = colSettings(card.viz, res.cols[i]);
    return `<td class="${typeof v === "number" ? "n" : ""}">${esc(fmt(v, s))}</td>`;
  }).join("") + "</tr>").join("");
  body.innerHTML = `<div class="table"><table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>
    <div class="rowcount">${res.rows.length} row${res.rows.length === 1 ? "" : "s"}</div>`;
}

function renderPie(body, card, res) {
  const viz = card.viz, di = res.cols.indexOf(viz["pie.dimension"]), mi = res.cols.indexOf(viz["pie.metric"]);
  const s = colSettings(viz, viz["pie.metric"]);
  const total = res.rows.reduce((a, r) => a + (r[mi] || 0), 0);
  const chart = echarts.init(body);
  chart.setOption({
    color: PALETTE, animation: !navigator.webdriver && !/Headless/.test(navigator.userAgent),
    tooltip: { trigger: "item", formatter: (p) => `${esc(p.name)}<br><b>${fmt(p.value, s)}</b> (${p.percent}%)` },
    legend: { orient: "vertical", left: 8, top: "middle", textStyle: { fontSize: 12 } },
    title: { text: fmt(total, s), subtext: "Total", left: "64%", top: "44%", textAlign: "center",
             textStyle: { fontSize: 18, fontWeight: 700, color: "#2e353b" }, subtextStyle: { fontSize: 12 } },
    series: [{ type: "pie", radius: ["48%", "78%"], center: ["64%", "52%"],
               label: { position: "inside", formatter: (p) => p.percent >= 4 ? `${Math.round(p.percent * 10) / 10}%` : "", fontWeight: 600, color: "#2e353b" },
               data: res.rows.map((r) => ({ name: r[di], value: r[mi] })) }],
  });
  return chart;
}

function renderXY(body, card, res) {
  const viz = card.viz, dims = viz["graph.dimensions"], metrics = viz["graph.metrics"];
  const horizontal = card.display === "row";
  const time = viz["graph.x_axis.scale"] === "timeseries";
  const label = (v) => (time && isDate(v) ? fmtMonth(v) : isDate(v) ? fmtDate(v) : String(v));
  const idx = (c) => res.cols.indexOf(c);
  const ss = viz.series_settings || {};
  let categories, series = [];

  if (dims.length === 2) {
    // pivot: one series per value of the second dimension
    const [d0, d1] = dims.map(idx), m = idx(metrics[0]);
    categories = [...new Set(res.rows.map((r) => r[d0]))];
    // largest group first, so colours match the pie charts (which are sorted by value)
    const totals = new Map();
    res.rows.forEach((r) => totals.set(r[d1], (totals.get(r[d1]) || 0) + (Number(r[m]) || 0)));
    const groups = [...totals.keys()].sort((a, b) => totals.get(b) - totals.get(a));
    const s = colSettings(viz, metrics[0]);
    series = groups.map((g) => ({
      name: g, type: card.display === "line" ? "line" : "bar",
      stack: viz["stackable.stack_type"] === "stacked" ? "total" : undefined,
      data: categories.map((c) => { const r = res.rows.find((x) => x[d0] === c && x[d1] === g); return r ? r[m] : null; }),
      fmt: s,
    }));
  } else {
    const d0 = idx(dims[0]);
    categories = res.rows.map((r) => r[d0]);
    series = metrics.map((mcol) => {
      const conf = ss[mcol] || {}, s = colSettings(viz, mcol);
      const type = conf.display || (card.display === "line" ? "line" : "bar");
      return {
        name: colTitle(viz, mcol), type, fmt: s,
        yAxisIndex: conf.axis === "right" ? 1 : 0,
        data: res.rows.map((r) => r[idx(mcol)]),
        lineStyle: conf["line.style"] === "dashed" ? { type: "dashed", width: 2 } : { width: 2 },
        showSymbol: conf["line.marker_enabled"] !== false,
        label: viz["graph.show_values"] ? {
          show: true, position: horizontal ? "right" : "top", fontSize: 11,
          formatter: (p) => fmt(p.value, s),
        } : undefined,
      };
    });
  }

  const rightAxis = series.some((s) => s.yAxisIndex === 1);
  const axisFmt = (i) => (v) => fmt(v, (series.find((s) => (s.yAxisIndex || 0) === i) || series[0]).fmt, true);
  const valueAxis = (i) => ({ type: "value", axisLabel: { formatter: axisFmt(i), fontSize: 11 }, splitLine: { lineStyle: { color: "#eef0f2" } },
                              ...(i === 0 && viz["graph.y_axis.auto_range"] === false ? { min: viz["graph.y_axis.min"], max: viz["graph.y_axis.max"] } : {}) });
  const catAxis = { type: "category", data: categories.map(label), axisLabel: { fontSize: 11, hideOverlap: true }, axisTick: { show: false }, inverse: horizontal };

  const chart = echarts.init(body);
  chart.setOption({
    color: PALETTE, animation: !navigator.webdriver && !/Headless/.test(navigator.userAgent),
    grid: { left: 8, right: horizontal && viz["graph.show_values"] ? 72 : rightAxis ? 8 : 24, top: series.length > 1 ? 34 : 14, bottom: 6, containLabel: true },
    legend: series.length > 1 ? { top: 0, left: 0, itemWidth: 10, itemHeight: 10, textStyle: { fontSize: 12 } } : undefined,
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" },
               valueFormatter: undefined,
               formatter: (ps) => `${esc(ps[0].name)}<br>` + ps.filter((p) => p.value !== null && p.value !== undefined)
                 .map((p) => `${p.marker}${esc(p.seriesName)}: <b>${fmt(p.value, series[p.seriesIndex].fmt)}</b>`).join("<br>") },
    xAxis: horizontal ? valueAxis(0) : catAxis,
    yAxis: horizontal ? catAxis : (rightAxis ? [valueAxis(0), valueAxis(1)] : valueAxis(0)),
    series: series.map(({ fmt: _f, ...s }) => ({ ...s, barMaxWidth: horizontal ? 28 : 48, emphasis: { focus: "series" } })),
  });
  return chart;
}

function renderCard(item, res) {
  const el = document.createElement("section");
  el.className = `card ${item.type === "text" || item.type === "heading" ? "text" : item.display}`;
  el.style.gridColumn = `${item.col + 1} / span ${item.w}`;
  el.style.gridRow = `${item.row + 1} / span ${item.h}`;
  if (item.type === "text" || item.type === "heading") {
    el.innerHTML = markdown(item.text);
    return [el, null];
  }
  const info = item.description ? ` <span class="info" title="${esc(item.description)}">ⓘ</span>` : "";
  el.innerHTML = (item.display === "scalar" ? "" : `<header>${esc(item.title)}${info}</header>`) + `<div class="body"></div>` +
                 (item.display === "scalar" ? `<footer>${esc(item.title)}${info}</footer>` : "");
  const body = el.querySelector(".body");
  let chart = null;
  if (!res) body.textContent = "No data";
  else if (item.display === "scalar") renderScalar(body, item, res);
  else if (item.display === "table") renderTable(body, item, res);
  else if (item.display === "pie") chart = () => renderPie(body, item, res);
  else chart = () => renderXY(body, item, res);
  return [el, chart];
}

// ---------- page -------------------------------------------------------------
async function loadPeriod(key) {
  state.period = key;
  state.data = await (await fetch(`data/${key}.json`)).json();
}

function render() {
  state.charts.forEach((c) => c.dispose());
  state.charts = [];
  document.querySelectorAll(".tabs button").forEach((b, i) => b.classList.toggle("active", i === state.tab));
  const grid = $("#grid");
  grid.innerHTML = "";
  const pending = [];
  for (const item of state.meta.tabs[state.tab].items) {
    const [el, draw] = renderCard(item, item.id ? state.data[item.id] : null);
    grid.appendChild(el);
    if (draw) pending.push(draw);
  }
  requestAnimationFrame(() => pending.forEach((draw) => state.charts.push(draw())));
  history.replaceState(null, "", `#tab=${encodeURIComponent(state.meta.tabs[state.tab].name)}&period=${state.period}`);
}

async function init() {
  state.meta = await (await fetch("data/dashboard.json")).json();
  const params = new URLSearchParams(location.hash.slice(1));
  const tabIndex = state.meta.tabs.findIndex((t) => t.name === params.get("tab"));
  state.tab = tabIndex >= 0 ? tabIndex : 0;
  const period = state.meta.periods.find((p) => p.key === params.get("period")) ? params.get("period") : "2025";

  $(".tabs").innerHTML = state.meta.tabs.map((t, i) => `<button data-i="${i}">${esc(t.name)}</button>`).join("");
  $(".tabs").addEventListener("click", (e) => { if (e.target.dataset.i) { state.tab = +e.target.dataset.i; render(); window.scrollTo(0, 0); } });

  const select = $("#period");
  select.innerHTML = state.meta.periods.map((p) => `<option value="${p.key}">${esc(p.label)}</option>`).join("");
  select.value = period;
  select.addEventListener("change", async () => { await loadPeriod(select.value); render(); });

  await loadPeriod(period);
  render();
  window.addEventListener("resize", () => state.charts.forEach((c) => c.resize()));

  const links = await fetch("data/links.json").then((r) => r.json()).catch(() => ({}));
  if (links.live_dashboard) {
    $("#live").innerHTML = `<a href="${links.live_dashboard}">Open the live Metabase version →</a>`;
  }
}
init();
