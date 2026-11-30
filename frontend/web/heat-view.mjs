const maps = {
  nifty500: ["NIFTY 500", "NSE constituents", "https://www.niftyindices.com/indices/equity/broad-based-indices/NIFTY-500"],
  nifty50: ["NIFTY 50", "NSE constituents", "https://www.niftyindices.com/indices/equity/broad-based-indices/nifty--50"],
  sensex30: ["SENSEX 30", "BSE index factsheet", "https://www.bseindices.com/Downloads/Factsheet/Factsheet_BSESENSEX_Oct2026.pdf"]
};
const tradingView = "https://www.tradingview.com/heatmap/stock/";
const tradingViewFrame = "https://www.tradingview-widget.com/embed-widget/stock-heatmap/?locale=en#" +
  encodeURIComponent(JSON.stringify({
    dataSource: "SPX500", blockSize: "market_cap_basic", blockColor: "change", grouping: "sector",
    colorTheme: "dark", hasTopBar: true, width: "100%", height: "100%"
  }));
const quoteFormatter = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const heatDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });

function text(value) {
  return String(value).replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

function changeLabel(change) {
  if (!Number.isFinite(change)) return "—";
  const rounded = Number(change.toFixed(2));
  return (rounded > 0 ? "+" : rounded < 0 ? "−" : "") + Math.abs(rounded).toFixed(2) + "%";
}

function tileColor(change) {
  if (!Number.isFinite(change) || Math.abs(change) < .005) return "heat-flat";
  const strength = Math.min(3, Math.ceil(Math.abs(change)));
  return "heat-" + (change > 0 ? "gain" : "loss") + "-" + strength;
}

function heatLegend() {
  return '<div class="heat-legend" aria-label="Color scale"><span><i class="heat-loss-3"></i> Decline</span><span><i class="heat-flat"></i> Flat or unavailable</span><span><i class="heat-gain-3"></i> Gain</span></div>';
}

function companyTile({ symbol, name, close, change }) {
  const href = "https://www.nseindia.in/get-quotes/equity?symbol=" + encodeURIComponent(symbol);
  const title = name + " · " + (Number.isFinite(close) ? "₹" + quoteFormatter.format(close) + " · " + changeLabel(change) : "Close unavailable");
  return `<a class="heat-tile ${tileColor(change)}" href="${href}" target="_blank" rel="noopener noreferrer" title="${text(title)}" aria-label="${text(title)}">
    <strong>${text(symbol)}</strong><span>${changeLabel(change)}</span>
  </a>`;
}

function averageChange(entries) {
  const values = entries.map(row => row.change).filter(Number.isFinite);
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
}

export function renderHeatTiles(host, snapshot, sector, query, order = "alphabetical") {
  if (!snapshot) return;
  const filter = query.trim().toLowerCase();
  const companies = snapshot.companies.filter(company => (!sector || company.sector === sector) &&
    (company.symbol + " " + company.name).toLowerCase().includes(filter));
  const groups = new Map();
  for (const company of companies) {
    if (!groups.has(company.sector)) groups.set(company.sector, []);
    groups.get(company.sector).push(company);
  }
  const ranked = [...groups].map(([name, entries]) => ({
    name, entries: entries.sort((a, b) => a.symbol.localeCompare(b.symbol)), average: averageChange(entries)
  })).sort((a, b) => {
    if (order !== "alphabetical") {
      if (a.average === null && b.average !== null) return 1;
      if (b.average === null && a.average !== null) return -1;
      if (a.average !== b.average) return order === "strongest" ? b.average - a.average : a.average - b.average;
    }
    return a.name.localeCompare(b.name);
  });
  host.innerHTML = ranked.length ? ranked.map(({ name, entries, average }) =>
    `<section class="heat-sector"><h3><span>${text(name)}</span><span class="sector-average" title="Simple average of displayed companies">${changeLabel(average)} · ${entries.length}</span></h3><div class="heat-tiles">${entries.map(companyTile).join("")}</div></section>`).join("")
    : '<p class="empty" role="status">No companies match this filter.</p>';

}

export function heatmapMarkup(index, snapshot, { loading, error, sector, query, order, showIndexTabs, checked }) {
  const selector = showIndexTabs ? `<nav class="section-tabs" aria-label="Heatmap index">
    ${[["sp500", "S&P 500"], ...Object.entries(maps).map(([key, value]) => [key, value[0]])].map(([key, label]) =>
      `<a href="#other/heatmap/${key}" ${index === key ? 'aria-current="location"' : ""}>${text(label)}</a>`).join("")}
    </nav>` : "";
  if (index === "sp500") return selector + `<div class="heat-heading">
    <div><h3>S&amp;P 500</h3><p>TradingView · Sector groups · Tile size by market cap</p></div><a class="button" href="${tradingView}" target="_blank" rel="noopener noreferrer">Open TradingView</a>
    </div><iframe class="tv-heatmap" title="TradingView S&P 500 sector heatmap" src="${tradingViewFrame}" sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox" referrerpolicy="strict-origin-when-cross-origin"></iframe>
    <p class="heat-credit"><a href="${tradingView}" target="_blank" rel="noopener noreferrer">Stock Heatmap by TradingView</a></p>`;

  const [title, referenceLabel, referenceUrl] = maps[index];
  const sectors = [...new Set(snapshot?.companies.map(company => company.sector) ?? [])].sort();
  const priced = snapshot?.companies.filter(company => Number.isFinite(company.change)) ?? [];
  const correction = snapshot?.saved ? " · Saved snapshot" : "";
  const details = snapshot
    ? `NSE close · ${heatDate.format(new Date(snapshot.date))} · ${priced.length} of ${snapshot.companies.length} quoted${correction}`
    : "NSE closing prices grouped by sector.";
  return selector + `<div class="heat-heading"><div><h3>${title}</h3><p>${details}</p></div>
    <button type="button" class="button" data-heat-refresh ${loading ? "disabled" : ""}>${loading ? "Refreshing…" : "Refresh map"}</button>
    </div><div class="heat-links"><a href="${referenceUrl}" target="_blank" rel="noopener noreferrer">${referenceLabel}</a>
      ${snapshot?.source ? `<a href="${text(snapshot.source)}" target="_blank" rel="noopener noreferrer">NSE closing report</a>` : ""}</div>
    ${index === "sensex30" ? '<p class="map-explanation">SENSEX members grouped by sector. Price moves use their NSE-listed shares.</p>' : ""}
    ${heatLegend()}
    ${snapshot ? `<div class="heat-toolbar">
      <label>${index === "nifty500" ? "Industry" : "Sector"} <select id="heat-sector"><option value="">All ${index === "nifty500" ? "industries" : "sectors"}</option>${sectors.map(name => `<option value="${text(name)}" ${name === sector ? "selected" : ""}>${text(name)}</option>`).join("")}</select></label>
      <label>Company <input type="search" id="heat-query" placeholder="Name or symbol" value="${text(query)}"></label>
      <label>Order <select id="heat-order">${[["alphabetical", "Sector A–Z"], ["strongest", "Strongest sectors"], ["weakest", "Weakest sectors"]].map(([key, name]) => `<option value="${key}" ${order === key ? "selected" : ""}>${name}</option>`).join("")}</select></label>
      <button type="button" class="button" data-heat-reset>Reset filters</button>
      </div><div class="heat-results" id="heat-results"></div>` : `<p class="empty" role="status">${error ? "NSE closing data is unavailable. Use Refresh to retry." : "Loading NSE closing data…"}</p>`}
      ${error && snapshot ? '<p class="empty" role="status">Refresh unavailable. Showing saved data.</p>' : ""}
      ${checked ? `<p class="feed-status" role="status">Last checked ${text(checked)} · Sector change is the simple average of displayed stocks.</p>` : ""}`;
}
