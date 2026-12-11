"use strict";

const byId = id => document.getElementById(id);
const setText = (id, value) => { byId(id).textContent = value; };
const whole = new Intl.NumberFormat("es-AR", { maximumFractionDigits: 0 });
const percent = new Intl.NumberFormat("es-AR", { style: "percent", maximumFractionDigits: 1 });
const dateFormats = {
  long: { day: "numeric", month: "long", year: "numeric" },
  short: { day: "2-digit", month: "2-digit", year: "numeric" },
  axis: { day: "2-digit", month: "2-digit" },
  month: { month: "long", year: "numeric" }
};
for (const [name, options] of Object.entries(dateFormats)) {
  dateFormats[name] = new Intl.DateTimeFormat("es-AR", { ...options, timeZone: "UTC" });
}
const formatDate = (day, mode = "long") => dateFormats[mode].format(new Date(day + "T00:00:00Z"));
const formatPercent = value => value === null ? "Sin demanda" : percent.format(value);
const exampleCutoff = "2012-10-28";

let evaluation;
let current;
let requestController;
let retryAction;

async function getJSON(path, signal) {
  const response = await fetch(path, { signal, headers: { Accept: "application/json" } });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(error.error || "El servidor no pudo responder.");
  }
  return response.json();
}

function reportError(error, action) {
  retryAction = action;
  const message = error instanceof TypeError ? "No se pudo conectar con el servicio local." : error.message;
  setText("error-text", message);
  byId("error-panel").hidden = false;
  setText("status", "Consulta pendiente.");
}

function tableRows(target, records, numericStart) {
  const fragment = document.createDocumentFragment();
  for (const record of records) {
    const tr = document.createElement("tr");
    record.forEach((value, index) => {
      const cell = document.createElement(index === 0 ? "th" : "td");
      if (index === 0) cell.scope = "row";
      if (index >= numericStart) cell.className = "numeric";
      cell.textContent = value;
      tr.append(cell);
    });
    fragment.append(tr);
  }
  byId(target).replaceChildren(fragment);
}

function showEvaluation(data) {
  const { bounds, metrics, split } = data;
  const input = byId("cutoff");
  input.min = bounds.first_cutoff;
  input.max = bounds.last_cutoff;
  input.value = bounds.default_cutoff;
  setText("date-range", `Cortes del ${formatDate(input.min, "short")} al ${formatDate(input.max, "short")}.`);
  setText("interval-note", `Cobertura nominal del ${formatPercent(data.nominal_coverage)}`);
  setText("test-period", `${metrics.count} días · ${formatDate(split.test_start, "short")} – ${formatDate(split.test_end, "short")}`);
  setText("mae", whole.format(metrics.mae));
  setText("mae-ref", `Viajes por día, frente a ${whole.format(metrics.baseline_mae)} de la referencia semanal.`);
  setText("wape", formatPercent(metrics.wape));
  setText("wape-ref", `Error absoluto total sobre demanda total. Referencia semanal: ${formatPercent(metrics.baseline_wape)}.`);
  setText("coverage", formatPercent(metrics.coverage));
  setText("coverage-note", `Días dentro del intervalo. Amplitud media de ${whole.format(metrics.mean_width)} viajes.`);
  setText("model-info", `${data.model}. Combina calendario y conteos de viajes anteriores. La comparación usa la demanda de hace siete días.`);
  tableRows("monthly-rows", data.monthly.map(row => [
    formatDate(row.month + "-01", "month"), row.count, whole.format(row.mae),
    whole.format(row.baseline_mae), formatPercent(row.coverage)
  ]), 1);
}

function svgNode(name, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", name);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}

function drawChart() {
  if (!current) return;
  const { history, point, lower, upper, date } = current;
  const frame = byId("chart");
  const width = Math.max(220, frame.clientWidth);
  const height = 212;
  const left = 49, right = width - 20, top = 13, bottom = height - 30;
  const max = Math.max(upper, ...history.map(d => d.actual), 1);
  const magnitude = 10 ** Math.floor(Math.log10(max / 4));
  const step = Math.ceil(max / (4 * magnitude)) * magnitude;
  const ceiling = Math.ceil(max / step) * step;
  const x = index => left + index / history.length * (right - left);
  const y = value => bottom - value / ceiling * (bottom - top);
  const svg = svgNode("svg", {
    viewBox: `0 0 ${width} ${height}`, role: "img", "aria-labelledby": "plot-title plot-desc"
  });
  svg.append(
    svgNode("title", { id: "plot-title" }, "Historial de viajes y pronóstico"),
    svgNode("desc", { id: "plot-desc" }, `Observaciones del ${formatDate(history[0].date)} al ${formatDate(current.cutoff)}. Para el ${formatDate(date)} se estiman ${whole.format(point)} viajes con un intervalo de ${whole.format(lower)} a ${whole.format(upper)}. Los valores diarios están en la tabla siguiente.`)
  );
  for (let tick = 0; tick <= ceiling; tick += step) {
    svg.append(svgNode("line", { x1: left, x2: right, y1: y(tick), y2: y(tick), stroke: "#dbe2d6" }));
    svg.append(svgNode("text", { x: left - 8, y: y(tick) + 4, "text-anchor": "end" }, whole.format(tick)));
  }
  const points = history.map((row, index) => `${x(index)},${y(row.actual)}`).join(" ");
  svg.append(svgNode("polygon", { points: `${left},${bottom} ${points} ${x(history.length - 1)},${bottom}`, fill: "#63a88b", "fill-opacity": ".14" }));
  svg.append(svgNode("polyline", { points, fill: "none", stroke: "#116851", "stroke-width": 2.8, "stroke-linecap": "round", "stroke-linejoin": "round" }));
  const last = history.length - 1;
  svg.append(svgNode("line", { x1: x(last), x2: right, y1: y(history[last].actual), y2: y(point), stroke: "#466c53", "stroke-width": 1.8, "stroke-dasharray": "3 3" }));
  svg.append(svgNode("line", { x1: right, x2: right, y1: y(upper), y2: y(lower), stroke: "#4e651a", "stroke-width": 2 }));
  for (const limit of [lower, upper]) {
    svg.append(svgNode("line", { x1: right - 4, x2: right + 4, y1: y(limit), y2: y(limit), stroke: "#4e651a", "stroke-width": 2 }));
  }
  svg.append(svgNode("rect", { x: right - 4, y: y(point) - 4, width: 8, height: 8, fill: "#d3e27b", stroke: "#354818", "stroke-width": 1.4, transform: `rotate(45 ${right} ${y(point)})` }));
  const tickCount = width < 410 ? 3 : 5;
  for (let i = 0; i < tickCount; i++) {
    const index = Math.round(i * history.length / (tickCount - 1));
    const day = index === history.length ? date : history[index].date;
    svg.append(svgNode("text", { x: x(index), y: height - 7, "text-anchor": "middle" }, formatDate(day, "axis")));
  }
  frame.replaceChildren(svg);
}

function showDecision(data) {
  const { gap_to_point: gap, shortage, unused } = data.decision;
  const line = document.createElement("p");
  const primary = document.createElement("strong");
  primary.textContent = gap === 0 ? "La capacidad cubre el pronóstico." :
    `${whole.format(Math.abs(gap))} viajes ${gap > 0 ? "por encima" : "por debajo"} de la demanda estimada.`;
  line.append(primary);
  const result = document.createElement("p");
  if (data.actual === null) {
    result.textContent = "Este día queda fuera del histórico. La comparación usa la demanda estimada.";
  } else {
    const balance = shortage ? `habrían faltado ${whole.format(shortage)} viajes de capacidad` :
      unused ? `habría quedado margen para ${whole.format(unused)} viajes` : "la capacidad habría coincidido con la demanda";
    result.textContent = `Ese día se registraron ${whole.format(data.actual)} viajes. Con este plan, ${balance}.`;
  }
  byId("capacity-result").replaceChildren(line, result);
}

function showForecast(data) {
  current = data;
  byId("cutoff").value = data.cutoff;
  byId("capacity").value = data.decision.capacity;
  setText("target-date", `Para el ${formatDate(data.date)}`);
  for (const field of ["point", "lower", "upper", "baseline"]) setText(field, whole.format(data[field]));
  setText("training-note", `Último ajuste con datos hasta el ${formatDate(data.trained_through)}. El intervalo de este día usa ${data.calibration_count} errores anteriores.`);
  const example = byId("example");
  example.hidden = exampleCutoff < evaluation.bounds.first_cutoff || exampleCutoff > evaluation.bounds.last_cutoff;
  example.textContent = data.cutoff === exampleCutoff ? "Volver al último corte" : "Explorar el 29 de octubre";
  const rows = data.history.map(row => [formatDate(row.date, "short"), "Observado", whole.format(row.actual)]);
  rows.push([formatDate(data.date, "short"), "Pronóstico", `${whole.format(data.point)} (${whole.format(data.lower)}–${whole.format(data.upper)})`]);
  tableRows("history-rows", rows, 2);
  showDecision(data);
  drawChart();
  setText("status", `Pronóstico actualizado para el ${formatDate(data.date)}.`);
}

function updateControls(busy) {
  const cutoff = byId("cutoff");
  cutoff.disabled = !evaluation;
  byId("previous-cutoff").disabled = !evaluation || cutoff.value <= cutoff.min;
  byId("next-cutoff").disabled = !evaluation || cutoff.value >= cutoff.max;
  byId("capacity").disabled = byId("calculate").disabled = busy || !current || current.cutoff !== cutoff.value;
  byId("pronostico").setAttribute("aria-busy", String(busy));
}

async function loadForecast(cutoff, capacity) {
  requestController?.abort();
  const controller = new AbortController();
  requestController = controller;
  byId("cutoff").value = cutoff;
  byId("error-panel").hidden = true;
  setText("status", "Consultando el pronóstico…");
  updateControls(true);
  const query = new URLSearchParams({ cutoff });
  if (capacity !== undefined) query.set("capacity", capacity);
  try {
    const data = await getJSON("/api/forecast?" + query, controller.signal);
    if (requestController === controller) showForecast(data);
  } catch (error) {
    if (controller.signal.aborted) return;
    if (current) {
      byId("cutoff").value = current.cutoff;
      byId("capacity").value = current.decision.capacity;
    }
    reportError(error, () => loadForecast(cutoff, capacity));
  } finally {
    if (requestController === controller) updateControls(false);
  }
}

async function initialize() {
  byId("error-panel").hidden = true;
  try {
    evaluation = await getJSON("/api/evaluation");
    showEvaluation(evaluation);
    await loadForecast(evaluation.bounds.default_cutoff);
  } catch (error) {
    reportError(error, initialize);
    updateControls(false);
  }
}

function shiftCutoff(direction) {
  const input = byId("cutoff");
  const day = new Date((input.value || current.cutoff) + "T00:00:00Z");
  day.setUTCDate(day.getUTCDate() + direction);
  const cutoff = day.toISOString().slice(0, 10);
  if (cutoff >= input.min && cutoff <= input.max) loadForecast(cutoff);
}

byId("cutoff").addEventListener("change", event => {
  const input = event.target;
  if (input.value && input.reportValidity()) {
    loadForecast(input.value);
  } else {
    if (current) input.value = current.cutoff;
    updateControls(false);
  }
});
byId("previous-cutoff").addEventListener("click", () => shiftCutoff(-1));
byId("next-cutoff").addEventListener("click", () => shiftCutoff(1));
byId("example").addEventListener("click", () => {
  loadForecast(current.cutoff === exampleCutoff ? evaluation.bounds.default_cutoff : exampleCutoff);
});
byId("capacity-form").addEventListener("submit", event => {
  event.preventDefault();
  const capacity = byId("capacity").valueAsNumber;
  if (current && Number.isInteger(capacity)) loadForecast(current.cutoff, capacity);
});
byId("retry").addEventListener("click", () => retryAction?.());
new ResizeObserver(drawChart).observe(byId("chart"));
initialize();
