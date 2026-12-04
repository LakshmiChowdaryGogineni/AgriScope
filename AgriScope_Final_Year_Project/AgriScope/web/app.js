const $ = (selector) => document.querySelector(selector);
const fmt = (value, digits = 2) => new Intl.NumberFormat("en-IN", {
  maximumFractionDigits: digits
}).format(value);
const safe = (value) => String(value).replace(/[&<>"']/g, (c) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[c]);
const labels = {
  temperature: "Temperature (°C)", humidity: "Relative humidity (%)", soil_ph: "Soil pH",
  rainfall: "Seasonal rainfall (mm)", soil_moisture: "Volumetric soil moisture (%)",
  N: "Nitrogen (mg/kg)", P: "Phosphorus (mg/kg)", K: "Potassium (mg/kg)",
  soil: "Soil type", season: "Season", crop: "Crop to forecast", area_ha: "Area (ha)",
  moisture_target: "Target moisture (%)", root_depth_m: "Root-zone depth (m)",
  efficiency: "Application efficiency (%)", price_per_tonne: "Price (₹/t)",
  cost_per_ha: "Cost (₹/ha)"
};
let analyzed;
let history = [];

async function api(path, payload) {
  const options = payload instanceof File ? {method: "POST", body: payload} :
    payload ? {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload)} : {};
  const response = await fetch("/api/" + path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request failed.");
  return data;
}

function status(target, message, error = false) {
  target.textContent = message;
  target.classList.toggle("error", error);
}

function show(view) {
  document.querySelectorAll(".view").forEach((item) => { item.hidden = item.id !== view; });
  document.querySelectorAll("[data-view]").forEach((item) => {
    item.setAttribute("aria-pressed", String(item.dataset.view === view));
  });
  if (view === "history") loadHistory();
}

function tile(label, value) {
  return `<div class="tile"><span>${safe(label)}</span><strong>${safe(value)}</strong></div>`;
}

function renderAnalysis(result) {
  const {forecast, ranking, water, economics, crop} = result;
  $("#summary").innerHTML = `
    <div class="tiles">
      ${tile(crop + " estimated yield", fmt(forecast.t_ha) + " t/ha")}
      ${tile("Estimated harvest", fmt(forecast.total_t) + " t")}
      ${tile("Gross water scenario", fmt(water.litres, 0) + " L")}
      ${tile("Projected margin", "₹" + fmt(economics.margin, 0))}
    </div>
    <p class="note">Empirical yield band ${fmt(forecast.low)}–${fmt(forecast.high)} t/ha.
    ${forecast.outside_training.length ? "Outside crop training range for " +
      forecast.outside_training.map((key) => safe(labels[key])).join(", ") + "." : ""}</p>
    <h3 class="section">Crop suitability</h3>
    <div class="scroll"><table><thead><tr><th>Crop</th><th>Match</th><th>Profile soil</th>
      <th>Largest input gaps</th></tr></thead><tbody>${ranking.map((row) =>
      `<tr><td>${safe(row.crop)}</td><td>${fmt(row.match, 1)} / 100<br>
      <progress aria-label="${safe(row.crop)} match" value="${row.match}" max="100"></progress></td>
      <td>${safe(row.profile_soil)} · ${row.days} demo days</td>
      <td>${row.largest_gaps.map((key) => safe(labels[key])).join(", ")}</td></tr>`).join("")}</tbody></table></div>
    <h3 class="section">Scenario details</h3>
    <p>Net water ${fmt(water.net_mm)} mm · Gross water ${fmt(water.gross_mm)} mm</p>
    <p>Revenue ₹${fmt(economics.revenue, 0)} · Cost ₹${fmt(economics.cost, 0)}</p>
    <p>Break-even yield ${economics.break_even_t_ha === null ? "unavailable at zero price" :
      fmt(economics.break_even_t_ha) + " t/ha"}</p>
    <p class="note">Suitability profiles are illustrative. Water assumes uniform root-zone moisture and excludes rain and runoff. Prices and costs are scenario inputs.</p>`;
}

function invalidate() {
  analyzed = null;
  $("#save").hidden = true;
  $("#summary").innerHTML = "<p>Analyze your current inputs to see results.</p>";
  status($("#field-status"), "");
}

function formControl(key, value, choices) {
  return `<label>${safe(labels[key])}${choices ?
    `<select name="${key}">${choices.map((item) => `<option${item === value ?
      " selected" : ""}>${safe(item)}</option>`).join("")}</select>` :
    `<input type="number" name="${key}" value="${safe(value)}" step="any" required>`}</label>`;
}

function renderMetrics(metrics) {
  const r2 = metrics.r2 === null ? "Unavailable" : fmt(metrics.r2, 3);
  $("#metrics-result").innerHTML = `
    <p>${safe(metrics.source)} · ${metrics.records} records · ${metrics.training_fields} training,
    ${metrics.calibration_fields} calibration and ${metrics.test_fields} test fields.</p>
    <div class="tiles">${tile("Test MAE", fmt(metrics.mae) + " t/ha")}
      ${tile("Test RMSE", fmt(metrics.rmse) + " t/ha")}
      ${tile("Test R²", r2)}${tile("Median baseline MAE", fmt(metrics.baseline_mae) + " t/ha")}
      ${tile("Test coverage of empirical band", fmt(metrics.interval_test_coverage * 100, 1) + "%")}
    </div>
    <h3 class="section">Test MAE by crop</h3>
    <table><thead><tr><th>Crop</th><th>MAE (t/ha)</th></tr></thead><tbody>
    ${Object.entries(metrics.per_crop_mae).map(([crop, mae]) =>
      `<tr><td>${safe(crop)}</td><td>${fmt(mae)}</td></tr>`).join("")}</tbody></table>
    <p class="note">Synthetic test scores measure performance on simulated records. The pooled calibration band can have different coverage by crop.</p>`;
}

async function loadHistory() {
  const target = $("#history-result");
  try {
    history = await api("history");
    $("#export").disabled = !history.length;
    target.innerHTML = history.length ? `<div class="scroll"><table><thead><tr>
      <th>Field</th><th>Saved</th><th>Crop</th><th>Yield (t/ha)</th><th>Margin (₹)</th><th>Source</th>
      </tr></thead><tbody>${history.map((r) =>
        `<tr><td>${safe(r.name)}</td><td>${safe(new Date(r.created).toLocaleString())}</td>
        <td>${safe(r.crop)}</td><td>${fmt(r.forecast.t_ha)}</td>
        <td>${fmt(r.economics.margin, 0)}</td><td>${safe(r.source)}</td></tr>`).join("")}</tbody></table></div>`
      : "<p>Saved field analyses will appear here.</p>";
  } catch (error) { status(target, error.message, true); }
}

function downloadHistory() {
  const quote = (value) => {
    let cell = String(value);
    if (typeof value === "string" && /^[\s]*[=+@-]/.test(cell)) cell = "'" + cell;
    return '"' + cell.replaceAll('"', '""') + '"';
  };
  const rows = [["field", "created_utc", "crop", "area_ha", "yield_t_ha", "total_t", "margin_inr", "source"],
    ...history.map((r) => [r.name, r.created, r.crop, r.area_ha, r.forecast.t_ha,
      r.forecast.total_t, r.economics.margin, r.source])];
  const url = URL.createObjectURL(new Blob([rows.map((row) => row.map(quote).join(",")).join("\r\n")],
    {type: "text/csv;charset=utf-8"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "agriscope-analyses.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 500);
}

function drawMoisture(rows) {
  const canvas = $("#trend");
  const ctx = canvas.getContext("2d");
  const left = 40, top = 20, width = 650, height = 150;
  ctx.font = "13px system-ui";
  [0, 25, 50, 75, 100].forEach((mark) => {
    const y = top + height * (1 - mark / 100);
    ctx.fillStyle = "#24493b";
    ctx.fillText(mark + "%", 1, y + 4);
    ctx.strokeStyle = "#c9dacb";
    ctx.beginPath(); ctx.moveTo(left, y); ctx.lineTo(left + width, y); ctx.stroke();
  });
  ctx.strokeStyle = "#166146";
  ctx.fillStyle = "#166146";
  ctx.lineWidth = 2;
  const start = new Date(rows[0].timestamp).getTime();
  const span = new Date(rows.at(-1).timestamp).getTime() - start;
  const points = rows.map((row) => [left + (span ? width *
    (new Date(row.timestamp).getTime() - start) / span : width / 2),
    top + height * (1 - row.soil_moisture / 100)]);
  ctx.beginPath();
  points.forEach(([x, y], i) => { if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y); });
  ctx.stroke();
  points.forEach(([x, y]) => { ctx.beginPath(); ctx.arc(x, y, 3, 0, Math.PI * 2); ctx.fill(); });
}

function connectUpload(form, endpoint, result, render) {
  $(form).addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = event.currentTarget.querySelector("button");
    const file = event.currentTarget.querySelector("input").files[0];
    button.disabled = true;
    status($(result), "Processing…");
    try { render(await api(endpoint, file), file); }
    catch (error) { status($(result), error.message, true); }
    finally { button.disabled = false; }
  });
}

async function start() {
  const {defaults, crops, soils, seasons, metrics} = await api("config");
  $("#source").textContent = metrics.source + " yield model";
  const keys = Object.keys(defaults);
  $("#field-inputs").innerHTML = keys.slice(0, 12).map((key) =>
    formControl(key, defaults[key], {crop: crops, soil: soils, season: seasons}[key])).join("");
  $("#scenario-inputs").innerHTML = keys.slice(12).map((key) =>
    formControl(key, defaults[key])).join("");
  renderMetrics(metrics);
  document.querySelectorAll("[data-view]").forEach((button) =>
    button.addEventListener("click", () => show(button.dataset.view)));
  $("#export").addEventListener("click", downloadHistory);
  $("#field").addEventListener("input", invalidate);
  $("#field").addEventListener("reset", invalidate);
  $("#field").addEventListener("submit", async (event) => {
    event.preventDefault();
    const target = $("#field-status");
    const form = $("#field");
    const button = form.querySelector(".primary");
    const values = Object.fromEntries(new FormData(form));
    button.disabled = true;
    status(target, "Analyzing…");
    try {
      const result = await api("analyze", values);
      if (JSON.stringify(values) !== JSON.stringify(Object.fromEntries(new FormData(form)))) return;
      analyzed = values;
      renderAnalysis(result);
      $("#save").hidden = false;
      status($("#save-status"), "");
      status(target, "Analysis ready.");
    } catch (error) { status(target, error.message, true); }
    finally { button.disabled = false; }
  });
  $("#save").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!analyzed) return;
    const form = $("#save");
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      await api("history", {...analyzed, name: form.elements.name.value});
      form.reset();
      status($("#save-status"), "Saved.");
    } catch (error) { status($("#save-status"), error.message, true); }
    finally { button.disabled = false; }
  });
  connectUpload("#sensor-form", "sensors", "#sensor-result", ({count, latest, recent}) => {
    $("#sensor-result").innerHTML = `<h3 class="section">Soil moisture over time</h3>
      <p>${count} readings · Latest moisture ${fmt(latest.soil_moisture)}% ·
      ${safe(new Date(latest.timestamp).toLocaleString())}</p>
      <canvas id="trend" width="720" height="184" role="img" aria-label="Moisture for the latest readings"></canvas>
      <details><summary>View the last ${recent.length} readings</summary><table>
      <thead><tr><th>Time</th><th>Moisture (%)</th><th>Temperature (°C)</th></tr></thead>
      <tbody>${recent.map((row) => `<tr><td>${safe(new Date(row.timestamp).toLocaleString())}</td>
      <td>${fmt(row.soil_moisture)}</td><td>${fmt(row.temperature)}</td></tr>`).join("")}</tbody></table></details>
      <button id="apply-sensors" type="button">Apply latest reading to planner</button>`;
    drawMoisture(recent);
    $("#apply-sensors").addEventListener("click", () => {
      for (const [key, value] of Object.entries(latest)) {
        const control = $("#field").elements.namedItem(key);
        if (control) control.value = value;
      }
      invalidate();
      show("planner");
      status($("#field-status"), "Latest sensor reading applied.");
    });
  });
  connectUpload("#leaf-form", "leaf", "#leaf-result", (result) => {
    $("#leaf-result").innerHTML = `<div class="tiles section">
      ${tile("Green pixels", fmt(result.green, 1) + "%")}
      ${tile("Yellow pixels", fmt(result.yellow, 1) + "%")}
      ${tile("Brown pixels", fmt(result.brown, 1) + "%")}
      ${tile("Image with leaf-like color", fmt(result.image_covered, 1) + "%")}
    </div><p class="note">Color percentages use only pixels that match the color rules. Light, background and camera affect the result.</p>`;
  });
}

start().catch((error) => status($("#field-status"), error.message, true));
