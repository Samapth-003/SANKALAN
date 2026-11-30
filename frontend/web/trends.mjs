const colors = ["#79bfff", "#59d5df", "#c2aaff"];
const widths = { wide: 600, height: 232, left: 56, right: 13, top: 15, bottom: 29 };
const dayMs = 86_400_000;
const dateFormat = new Intl.DateTimeFormat("en-GB", { month: "short", day: "numeric", timeZone: "UTC" });
const fullDate = new Intl.DateTimeFormat("en-GB", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });
const ranges = [["1M", 30], ["3M", 90], ["1Y", 365]];

function quoteValue(value, oil) {
  return oil ? "$" + value.toFixed(2) : value.toFixed(2) + "%";
}

export function trendWindow(series, days) {
  const dates = series.flatMap(line => line.points.map(point => point.date)).sort();
  if (!dates.length) return [];
  const cutoff = Date.parse(dates.at(-1)) - (days - 1) * dayMs;
  return series.map(line => ({ ...line, points: line.points.filter(point => Date.parse(point.date) >= cutoff) }));
}

function seriesSummary(line, oil) {
  const { points } = line;
  if (!points.length) return '<span class="trend-unavailable">Data unavailable</span>';
  const first = points[0];
  const last = points.at(-1);
  const delta = oil ? (last.value / first.value - 1) * 100 : (last.value - first.value) * 100;
  const adjusted = Number(delta.toFixed(oil ? 2 : 1));
  const sign = adjusted > 0 ? "+" : adjusted < 0 ? "−" : "";
  const cssClass = adjusted > 0 ? "rising" : adjusted < 0 ? "falling" : "flat";
  const trend = points.length < 2 ? "" : `<span class="${cssClass}">${sign}${Math.abs(adjusted).toFixed(oil ? 2 : 1)}${oil ? "%" : " bp"}</span>`;
  return `<strong>${quoteValue(last.value, oil)}</strong>${trend}`;
}

function chartSvg(series, oil) {
  const { wide, height, left, right, top, bottom } = widths;
  const points = series.flatMap(line => line.points);
  const values = points.map(point => point.value);
  const dates = [...new Set(points.map(point => point.date))].sort();
  const start = Date.parse(dates[0]);
  const end = Date.parse(dates.at(-1));
  const pad = Math.max((Math.max(...values) - Math.min(...values)) * .1, oil ? .3 : .015);
  const low = Math.min(...values) - pad;
  const high = Math.max(...values) + pad;
  const span = wide - left - right;
  const vertical = height - top - bottom;
  const x = date => left + (end === start ? .5 : (Date.parse(date) - start) / (end - start)) * span;
  const y = value => top + (high - value) / (high - low) * vertical;
  const steps = [0, .25, .5, .75, 1];
  const maxX = wide - right;
  const last = dates.at(-1);
  const axis = steps.map(step => {
    const py = top + vertical * step;
    const label = high - (high - low) * step;
    return `<path class="chart-grid" d="M${left} ${py}H${maxX}"/><text x="${left - 8}" y="${py + 4}" text-anchor="end">${oil ? "$" + label.toFixed(0) : label.toFixed(2) + "%"}</text>`;
  }).join("") + [0, .5, 1].map((step, idx) => {
    const stamp = start + (end - start) * step;
    return `<text class="axis-date" x="${left + span * step}" y="${height - 7}" text-anchor="${["start", "middle", "end"][idx]}">${dateFormat.format(stamp)}</text>`;
  }).join("");
  const strokes = series.map(line => {
    if (!line.points.length) return "";
    if (line.points.length === 1) {
      const [point] = line.points;
      return `<circle cx="${x(point.date)}" cy="${y(point.value)}" r="3" fill="${line.color}"/>`;
    }
    const vertices = line.points.map(point => x(point.date).toFixed(2) + "," + y(point.value).toFixed(2)).join(" ");
    return `<polyline fill="none" stroke="${line.color}" points="${vertices}"/>`;
  }).join("");
  const byDate = new Map(dates.map(date => [date, series.map(line => line.points.find(point => point.date === date)?.value)]));
  const pointer = `<path class="trend-pointer" d="M${x(last)} ${top}V${height - bottom}"/>`;
  return {
    html: `<svg class="trend-svg" viewBox="0 0 ${wide} ${height}" role="img" aria-label="${oil ? "Historical Brent crude spot price" : "Historical 1-, 2- and 3-year U.S. Treasury yields"}">${axis}${strokes}${pointer}</svg>`,
    dates, x, byDate
  };
}

function addChart(container, name, unit, series, oil) {
  const available = series.some(line => line.points.length);
  const chart = available ? chartSvg(series, oil) : null;
  const source = series.flatMap(line => line.points).at(-1)?.url;
  container.innerHTML = `<div class="trend-card-head"><div><h3>${name}</h3><p>${unit}</p></div>
    ${source ? `<a class="trend-source" href="${source}" target="_blank" rel="noopener noreferrer">${oil ? "EIA data" : "U.S. Treasury data"}</a>` : ""}</div>
    <div class="trend-legend">${series.map(line => `<div class="trend-series"><span class="series-marker" style="--series:${line.color}"></span><span>${line.name}</span>${seriesSummary(line, oil)}</div>`).join("")}</div>
    ${chart ? chart.html + `<div class="chart-readout"><label>Explore date<input type="range" min="0" max="${chart.dates.length - 1}" value="${chart.dates.length - 1}" aria-label="Explore ${name} observation dates"></label><output class="trend-point"></output></div>`
      : '<p class="trend-empty">Historical observations are unavailable. Use Refresh to retry.</p>'}`;
  if (!chart) return;
  const svg = container.querySelector("svg");
  const slider = container.querySelector("input");
  const output = container.querySelector("output");
  const cursor = container.querySelector(".trend-pointer");
  const select = index => {
    const date = chart.dates[index];
    const position = chart.x(date);
    cursor.setAttribute("d", `M${position} ${widths.top}V${widths.height - widths.bottom}`);
    const values = chart.byDate.get(date).flatMap((value, i) => Number.isFinite(value) ? [oil ? quoteValue(value, oil) : series[i].name + " " + quoteValue(value, oil)] : []);
    const stamp = fullDate.format(new Date(date));
    output.textContent = [stamp, ...values].join(" · ");
    slider.setAttribute("aria-valuetext", output.textContent);
  };
  select(Number(slider.value));
  slider.addEventListener("input", () => select(Number(slider.value)));
  svg.addEventListener("pointermove", event => {
    const box = svg.getBoundingClientRect();
    const pointer = (event.clientX - box.left) / box.width * widths.wide;
    const index = chart.dates.reduce((closest, date, i) =>
      Math.abs(chart.x(date) - pointer) < Math.abs(chart.x(chart.dates[closest]) - pointer) ? i : closest, 0);
    slider.value = index;
    select(index);
  });
}

export function trendsMarkup(active) {
  return `<section class="trends" aria-labelledby="trends-title"><div class="trends-head">
    <div><h2 id="trends-title">Market trends</h2><p>Daily observations · change over the selected period</p></div>
    <div class="trend-ranges" role="group" aria-label="Historical range">${ranges.map(([key]) =>
      `<button type="button" data-range="${key}" aria-pressed="${active === key}">${key}</button>`).join("")}</div>
    </div><div class="trend-grid"><article class="trend-card" id="brent-trend"></article><article class="trend-card" id="treasury-trend"></article></div></section>`;
}

export function drawTrends(root, history, range, unavailable) {
  const brent = root.querySelector("#brent-trend");
  const treasury = root.querySelector("#treasury-trend");
  if (!brent || !treasury) return;
  if (!history) {
    const label = unavailable ? "Historical observations are unavailable. Use Refresh to retry." : "Loading daily observations…";
    brent.innerHTML = `<h3>Brent crude</h3><p class="trend-empty" role="status">${label}</p>`;
    treasury.innerHTML = `<h3>U.S. Treasury yields</h3><p class="trend-empty" role="status">${label}</p>`;
    return;
  }
  const days = ranges.find(([key]) => key === range)[1];
  const oil = [{ name: "Brent", color: colors[0], points: history.brent }];
  const yields = [1, 2, 3].map((term, i) => ({ name: term + "Y", color: colors[i], points: history.treasury[term] }));
  addChart(brent, "Brent crude", "USD per barrel · Spot", trendWindow(oil, days), true);
  addChart(treasury, "U.S. Treasury yields", "1, 2, and 3 years · Par yields", trendWindow(yields, days), false);
}
