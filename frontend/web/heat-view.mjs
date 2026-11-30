const nseListing = "https://www.niftyindices.com/indices/equity/broad-based-indices/NIFTY-500";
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

export function renderHeatTiles(host, snapshot, sector, query) {
  if (!snapshot) return;
  const filter = query.trim().toLowerCase();
  const companies = snapshot.companies.filter(company => (!sector || company.sector === sector) &&
    (company.symbol + " " + company.name).toLowerCase().includes(filter));
  const groups = new Map();
  for (const company of companies) {
    if (!groups.has(company.sector)) groups.set(company.sector, []);
    groups.get(company.sector).push(company);
  }
  host.innerHTML = groups.size ? [...groups].sort(([a], [b]) => a.localeCompare(b)).map(([name, entries]) =>
    `<section class="heat-sector"><h3>${text(name)}<span>${entries.length}</span></h3><div class="heat-tiles">${entries.map(companyTile).join("")}</div></section>`).join("")
    : '<p class="empty" role="status">No companies match this filter.</p>';
}

export function heatmapMarkup(index, snapshot, loading, error, sector, query) {
  const selector = `<nav class="section-tabs" aria-label="Heatmap index">
    <a href="#other/heatmap/sp500" ${index === "sp500" ? 'aria-current="location"' : ""}>S&amp;P 500</a>
    <a href="#other/heatmap/nifty500" ${index === "nifty500" ? 'aria-current="location"' : ""}>NIFTY 500</a>
    </nav>`;
  if (index === "sp500") return selector + `<div class="heat-heading">
    <div><h3>S&amp;P 500</h3><p>TradingView · Sector groups · Tile size by market cap</p></div><a class="button" href="${tradingView}" target="_blank" rel="noopener noreferrer">Open TradingView</a>
    </div><iframe class="tv-heatmap" title="TradingView S&P 500 sector heatmap" src="${tradingViewFrame}" sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox" referrerpolicy="strict-origin-when-cross-origin"></iframe>
    <p class="heat-credit"><a href="${tradingView}" target="_blank" rel="noopener noreferrer">Stock Heatmap by TradingView</a></p>`;

  const sectors = [...new Set(snapshot?.companies.map(company => company.sector) ?? [])].sort();
  const priced = snapshot?.companies.filter(company => Number.isFinite(company.change)) ?? [];
  const correction = snapshot?.saved ? " · Saved snapshot" : "";
  const details = snapshot
    ? `NSE close · ${heatDate.format(new Date(snapshot.date))} · ${priced.length} of ${snapshot.companies.length} quoted${correction}`
    : "NSE closing prices grouped by industry.";
  return selector + `<div class="heat-heading"><div><h3>NIFTY 500</h3><p>${details}</p></div>
    <button type="button" class="button" data-heat-refresh ${loading ? "disabled" : ""}>${loading ? "Refreshing…" : "Refresh"}</button>
    </div><div class="heat-links"><a href="${nseListing}" target="_blank" rel="noopener noreferrer">NSE constituents</a>
      ${snapshot?.source ? `<a href="${text(snapshot.source)}" target="_blank" rel="noopener noreferrer">NSE closing report</a>` : ""}</div>
    ${heatLegend()}
    ${snapshot ? `<div class="heat-toolbar">
      <label>Industry <select id="heat-sector"><option value="">All industries</option>${sectors.map(name => `<option value="${text(name)}" ${name === sector ? "selected" : ""}>${text(name)}</option>`).join("")}</select></label>
      <label>Company <input type="search" id="heat-query" placeholder="Name or symbol" value="${text(query)}"></label>
      </div><div class="heat-results" id="heat-results"></div>` : `<p class="empty" role="status">${error ? "NSE closing data is unavailable. Use Refresh to retry." : "Loading NSE closing data…"}</p>`}
      ${error && snapshot ? '<p class="empty" role="status">Refresh unavailable. Showing saved data.</p>' : ""}`;
}
