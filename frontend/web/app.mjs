import { bankSymbols, capGroups, catalogue, feeds, indexes, macroLinks, quotes, seedArticles } from "./market-data.mjs";
import { drawTrends, trendsMarkup } from "./trends.mjs";
import { heatmapMarkup, renderHeatTiles } from "./heat-view.mjs";
import { combineArticles, dateIsValid, dayArticles, entryId, inIndia, checkedSummary, latestDay, ledgerSummary, morningStories, openingWindow, paise, savedArticles, savedHeatmap, savedQuotes, savedTrends, sessions } from "./model.mjs";

const top = document.querySelector("#top");
const main = document.querySelector("#main");
const article = document.querySelector("#article");
const today = () => inIndia().day;
const money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const nav = [
  ["foreign", "Foreign", [["all", "All foreign news"], ["us", "U.S. news"], ["world", "International news"]]],
  ["india", "India", [["government", "Government bodies"], ["rbi", "RBI"], ["channels", "Indian news channels"]]],
  ["banks", "Bank Nifty", [["index", "Bank Nifty companies"], ["public", "Public-sector banks"], ["other", "Other listed banks"], ["news", "Bank news"]]],
  ["nifty", "NIFTY", [["index", "NIFTY 50"], ...capGroups, ["heatmap", "Sector map"], ["news", "NIFTY news"]]],
  ["sensex", "SENSEX", [["index", "SENSEX 30"], ...capGroups, ["heatmap", "Sector map"], ["news", "SENSEX news"]]],
  ["other", "Other", [["pnl", "Profit & Loss Calendar"], ["heatmap", "EEP Factor Heap"], ["left", "Left out"], ["sources", "Source Directory"]]]
];

const ledgerKey = "sankalan_demo_pl_v2";
const archiveKey = "sankalan_market_archive_v1";
let ledger = loadLedger();
let displayedMonth = today().slice(0, 7);
let selectedDay = today();
let stories = combineArticles([...seedArticles, ...savedArticles(readStorage(archiveKey, []))]);
let observed = savedQuotes(readStorage("sankalan_observations_v1", {}));
let statuses = [];
let updatedAt = "";
let refreshing;
let refreshMessage = "";
let quoteStatus = "";
let route;
let day = today();
let dayChosen = false;
let leftOut = [];
let checked = [];
let team = "retail traders";
let session = "";
let term = "";
let dialogTrigger;
let expanding = false;
let chartRange = "3M";
let trendData = savedTrends(readStorage("sankalan_trends_v1", null));
let chartPending;
let chartError = false;
const heatStates = Object.fromEntries(["nifty500", "nifty50", "sensex30"].map(index => [index, {
  snapshot: savedHeatmap(readStorage("sankalan_" + index + "_v1", null)),
  order: "alphabetical", sector: "", query: "", error: false
}]));
const hover = window.matchMedia("(min-width: 821px) and (hover: hover) and (pointer: fine)");

function escape(value = "") {
  return String(value ?? "").replace(/[&<>"']/g, char => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[char]);
}

function readStorage(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; }
  catch { return fallback; }
}

function store(key, data) {
  try { localStorage.setItem(key, JSON.stringify(data)); return true; }
  catch { return false; }
}

function loadLedger() {
  const rows = readStorage(ledgerKey, []);
  if (!Array.isArray(rows)) return [];
  return rows.flatMap(row => {
    const amount = paise(row?.amount);
    return row && dateIsValid(row.date) && amount !== null
      ? [{ id: String(row.id || entryId()), date: row.date, amount, note: String(row.note ?? "") }]
      : [];
  });
}

function persistLedger(entries) {
  return store(ledgerKey, entries.map(entry => ({ ...entry, amount: entry.amount / 100 })));
}

function readRoute() {
  const [page, section, market] = location.hash.slice(1).toLowerCase().split("/");
  if (page === "official") return { page: "india", section: "government" };
  if (page === "sources" || page === "review") return { page: "other", section: "sources" };
  if (page === "news") return { page: "foreign", section: "us" };
  const match = nav.find(([key]) => key === page);
  if (!match) return { page: "home", section: "" };
  const selected = match[2].some(([key]) => key === section) ? section : section === "filings" ? "news" : match[2][0][0];
  return { page, section: selected, market: Object.hasOwn(heatStates, market) ? market : "sp500" };
}

function header() {
  top.innerHTML = `
    <div class="nav-wrap">
      <a href="#home" class="brand" aria-label="Sankalan home"><img src="./mark.svg" alt="" width="30" height="30">SANKALAN</a>
      <button type="button" class="mobile-menu" aria-expanded="false" aria-controls="site-nav" aria-label="Toggle navigation">Menu</button>
      <nav id="site-nav" aria-label="Main navigation">${nav.map(([key, label, list]) => `
        <div class="nav-entry">
          <a href="#${key}" ${route.page === key ? 'aria-current="page"' : ""}>${label}</a>
          <button type="button" class="nav-toggle" aria-label="${label} sections" aria-expanded="false" aria-controls="submenu-${key}"><span></span></button>
          <ul class="flyout" id="submenu-${key}" hidden>${list.map(([slug, name]) => `
            <li><a href="#${key}/${slug}" ${route.page === key && route.section === slug ? 'aria-current="location"' : ""}>${name}</a></li>`).join("")}</ul>
        </div>`).join("")}</nav>
    </div>`;
}

function sectionLinks() {
  const menu = nav.find(([page]) => page === route.page);
  return `<nav class="section-tabs" aria-label="${menu[1]} sections">${menu[2].map(([key, label]) => `
    <a href="#${route.page}/${key}" ${route.section === key ? 'aria-current="location"' : ""}>${label}</a>`).join("")}</nav>`;
}

function headline(title, subtitle = "", extra = "") {
  return `<div class="page-head"><div><h1>${title}</h1>${subtitle ? `<p>${subtitle}</p>` : ""}</div>${extra}</div>`;
}

function refreshControl() {
  return `<button class="button refresh" type="button" data-refresh aria-disabled="${Boolean(refreshing)}"><span aria-hidden="true">↻</span><span class="refresh-label">${refreshing ? "Refreshing…" : "Refresh"}</span></button>`;
}

function syncRefreshControl() {
  const button = main.querySelector("[data-refresh]");
  if (!button) return;
  button.setAttribute("aria-disabled", String(Boolean(refreshing)));
  button.querySelector(".refresh-label").textContent = refreshing ? "Refreshing…" : "Refresh";
}

function displayDay(date) {
  if (!dateIsValid(date)) return "";
  return new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(date));
}

function clock(zone) {
  const date = new Date();
  return {
    time: new Intl.DateTimeFormat("en-IN", { timeZone: zone, hour: "numeric", minute: "2-digit", second: "2-digit", hour12: true }).format(date).toUpperCase(),
    date: new Intl.DateTimeFormat("en-GB", { timeZone: zone, weekday: "short", day: "numeric", month: "short" }).format(date)
  };
}

function updateClocks() {
  for (const box of main.querySelectorAll("[data-clock]")) {
    const local = clock(box.dataset.clock);
    box.querySelector("time").textContent = local.time;
    box.querySelector(".clock-date").textContent = local.date;
  }
}

function quoteCards() {
  return quotes.map(([id, label, unit, prefix, suffix, fallback, date, source], index) => {
    const latest = observed[id];
    const record = latest?.date >= date ? latest : { value: fallback, date, url: source || "https://fred.stlouisfed.org/series/" + id };
    return `<div class="quote ${index === 0 ? "primary-quote" : ""}">
      <h2>${label}</h2><div class="quote-value">${prefix}${number.format(record.value)}${suffix}</div>
      <p>${unit}</p>
      <a class="observation" href="${escape(record.url)}" target="_blank" rel="noopener noreferrer">${displayDay(record.date)}</a>
    </div>`;
  }).join("");
}

function newsSummary() {
  const sum = checkedSummary(checked);
  if (!sum) return "";
  const parts = [["published", sum.published, "published", "#india/channels"], ["unsure", sum.unsure, "need a look", "#other/left"],
    ["fake", sum.fake, "likely fake", "#other/left"], ["other", sum.other, "other subjects or repeats", ""]];
  return `<h2>${sum.published} of ${sum.total} stories matter to ${escape(team)}</h2>
    <p class="muted">News checked in the last ${sum.days === 1 ? "24 hours" : sum.days + " days"}</p>
    <div class="summary-bar">${parts.map(([kind, count, label, target]) => `<${target ? `a href="${target}"` : "div"} class="${kind}" style="flex-grow:${count}">
      <i></i><strong>${count}</strong><span>${label}</span></${target ? "a" : "div"}>`).join("")}</div>`;
}

function weekday(date) {
  return new Intl.DateTimeFormat("en-GB", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" }).format(new Date(date));
}

function indiaMoment(instant) {
  return new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .format(new Date(instant)) + " IST"; // 24-hour times, as on the story cards
}

function morningSummary() {
  const span = openingWindow();
  const { stories: rows, more, watch } = morningStories(stories, span);
  if (!updatedAt && !rows.length) return ""; // nothing has been read yet, which is not the same as no news
  const opened = Date.now() >= span.to;
  const none = Date.parse(updatedAt) <= span.from ? "No news has been read since the close yet."
    : opened ? "No story was rated Matters." : "No story is rated Matters so far.";
  const support = item => /Supported by /.test(item.pramaan) ? " · also reported by another website"
    : /No other website/.test(item.pramaan) ? " · not confirmed by another website" : "";
  return `<h2>Before the market ${opened ? "opened" : "opens"} on ${weekday(span.day)}</h2>
    <p class="muted">News since the close on ${weekday(span.closed)} that TARKA rates Matters. Sizes are typical moves, up or down. TARKA cannot say which way prices will go, and its ratings of market-wide news are not proven yet.</p>
    ${rows.length ? `<ol>${rows.map(item => `<li><button class="story-title" type="button" data-story="${escape(item.url)}">${escape(item.title)}</button>
      <p><strong>${escape(item.tarkaSize)}</strong>${support(item)}</p>
      <p class="muted">${escape(item.source)} · ${item.publishedAt ? indiaMoment(item.publishedAt) : displayDay(item.dateOnly)}</p></li>`).join("")}</ol>`
      : `<p class="none">${none}</p>`}
    <p class="muted">${more ? `${more} more rated Matters. ` : ""}${watch ? `${watch} rated Watch. ` : ""}${updatedAt ? `News last read ${indiaMoment(updatedAt)}.` : ""}</p>`;
}

function impactLine(item) {
  if (item.tarkaVerdict === "Watch") return '<p class="impact">TARKA: Watch</p>';
  return item.tarkaVerdict === "Matters" ? `<p class="impact"><strong>TARKA: Matters</strong>, ${escape(item.tarkaSize)}, up or down</p>` : "";
}

function renderHome() {
  main.className = "home";
  main.innerHTML = `<div class="market-board">
    <div class="board-heading">
      <h1>Sankalan</h1>
      ${refreshControl()}
    </div>
    <section class="news-summary morning" aria-label="Morning summary">${morningSummary()}</section>
    <section class="news-summary checked" aria-label="News checked">${newsSummary()}</section>
    <div class="market-grid">${quoteCards()}</div>
    <div class="clock-grid">
      <div class="clock" data-clock="Asia/Kolkata"><h2>India <small>IST</small></h2><time></time><p class="clock-date"></p></div>
      <div class="clock" data-clock="America/New_York"><h2>U.S. <small>New York · ET</small></h2><time></time><p class="clock-date"></p></div>
    </div>
    ${trendsMarkup(chartRange)}
    <p class="board-status" role="status">${escape(quoteStatus)}</p>
  </div>`;
  updateClocks();
  drawTrends(main, trendData, chartRange, chartError);
}

function newsControls() {
  return `<div class="story-toolbar">
    <label>Publication date <input id="feed-date" type="date" value="${day}" max="${today()}"></label>
    <div class="session-tabs" role="group" aria-label="Market session">${[["", "All sessions"], ...sessions].map(([id, label, range]) => `
      <button type="button" data-session="${id}" title="${range ?? "All publication times"}" aria-pressed="${id === session}">${label}</button>`).join("")}</div>
    <span class="time-zone">IST</span>
  </div>`;
}

function sourcePanel(group) {
  return `<div class="source-strip">${feeds.filter(feed => feed.group === group).map(feed => `
    <a href="${feed.page}" target="_blank" rel="noopener noreferrer">${feed.name}</a>`).join("")}</div>`;
}

const istMinute = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const istSecond = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });

function stamp(item) {
  if (!item.publishedAt) return "Publication time unavailable";
  const format = item.publicationPrecision === "second" ? istSecond : istMinute;
  return format.format(new Date(item.publishedAt)) + " IST";
}

function publicationTime(item, label = "") {
  if (!item.publishedAt) return '<span class="publication-time">Publication time unavailable</span>';
  const timestamp = escape(stamp(item));
  return `<time class="publication-time" datetime="${escape(item.publishedAt)}">${label ? escape(label) + " " : ""}${timestamp}</time>`;
}

function visiblePublisher(item) {
  return item.publisher || item.source;
}

function storyCard(item) {
  const publisher = visiblePublisher(item);
  const distributor = publisher === item.source ? "" : " · via " + item.source;
  return `<article class="story-card">
    <div class="story-meta"><span>${escape(publisher)}${distributor ? `<small>${escape(distributor)}</small>` : ""}</span>${publicationTime(item, item.timeLabel || "Published")}</div>
    <h3><button class="story-title" type="button" data-story="${escape(item.url)}">${escape(item.title)}</button></h3>
    ${item.summary ? `<p>${escape(item.summary)}</p>` : ""}
    ${impactLine(item)}
    ${item.symbols.length ? `<p class="tickers">${escape(item.symbols.join(" · "))}</p>` : ""}
    <a class="article-link" href="${escape(item.url)}" target="_blank" rel="noopener noreferrer">Read source</a>
  </article>`;
}

function sessionArticles(items) {
  const daily = dayArticles(items, day, "");
  const withoutTime = daily.filter(item => !item.publishedAt);
  const visible = session ? sessions.filter(([id]) => id === session) : sessions;
  return `<div class="sessions">
    ${visible.map(([id, label, range]) => {
      const entries = dayArticles(daily, day, id);
      return `<section class="session-column"><div class="session-label ${id}"><div><h2>${label}</h2><p>${range} IST</p></div><span>${entries.length}</span></div>
        ${entries.length ? entries.map(storyCard).join("") : '<p class="empty">No sourced articles for this window.</p>'}
      </section>`;
    }).join("")}
  </div>
  ${!session && withoutTime.length ? `<section class="unknown"><h2>Publication time unavailable</h2>${withoutTime.map(storyCard).join("")}</section>` : ""}`;
}

function sourceStatus(groups) {
  if (!updatedAt && !refreshMessage) return "";
  const relevant = statuses.filter(result => groups.includes(result.group));
  const available = relevant.filter(result => result.available).length;
  const count = relevant.length ? ` · ${available} of ${relevant.length} feeds responded` : "";
  const time = updatedAt ? ` Last checked ${stamp({ publishedAt: updatedAt })}${count}.` : "";
  return `<p class="feed-status" role="status">${escape(refreshMessage + time)}</p>`;
}

function foreignGroups() {
  return route.section === "all" ? ["us", "world"] : [route.section];
}

function indiaGroup() {
  return route.section === "channels" ? "channels" : "government";
}

function sectionStories() {
  let groups;
  let items;
  if (route.page === "foreign") {
    groups = foreignGroups();
    items = stories.filter(item => groups.includes(item.group));
  } else if (route.page === "india") {
    groups = [indiaGroup()];
    items = stories.filter(item => groups.includes(item.group) && (route.section !== "rbi" || item.source === "RBI"));
  } else {
    groups = ["filings"];
    items = indexNews(route.page);
  }
  return { groups, items };
}

function feedResults() {
  const { groups, items } = sectionStories();
  return sessionArticles(items) + sourceStatus(groups);
}

function openLatestDay() {
  const showsNews = ["foreign", "india"].includes(route.page) || route.section === "news";
  if (!dayChosen && showsNews) day = latestDay(sectionStories().items, today());
}

function leftOutList() {
  const group = (title, text, rows) => `<h3>${title}</h3><p class="muted">${text}</p>${rows.length ? rows.map(item => `
    <article class="story-card"><div class="story-meta"><span>${escape(item.source)}</span>${publicationTime(item)}</div>
      <h3><a href="${escape(item.url)}" target="_blank" rel="noopener noreferrer">${escape(item.title)}</a></h3>
      <p>${escape(item.checks)}</p>${item.pramaan ? `<p>PRAMAAN: ${escape(item.pramaan)}</p>` : ""}</article>`).join("") : '<p class="empty">None right now.</p>'}`;
  main.innerHTML = headline("Other") + sectionLinks() + `<h2 class="subhead">Left out of the news</h2>
    <div class="source-list left-out"><section>${group("Likely fake", "These show warning signs or are disputed by a fact-checker.", leftOut.filter(item => item.verdict === "fake"))}</section>
    <section>${group("Not confirmed", "Only one source reports these, and it is not a high-trust one.", leftOut.filter(item => item.verdict === "unsure"))}</section></div>`;
}

function foreign() {
  const group = route.section;
  const title = group === "world" ? "International news" : group === "us" ? "U.S. news" : "Latest foreign news";
  const groups = foreignGroups();
  main.innerHTML = headline("Foreign", "U.S. and international developments relevant to Indian markets.", refreshControl()) + sectionLinks() +
    `<div class="resource-row">${group !== "world" ? `<div class="source-strip macro">${macroLinks.map(([label, url]) => `<a href="${url}" target="_blank" rel="noopener noreferrer">${label}</a>`).join("")}</div>` : ""}</div>
    <div class="feed-heading"><h2>${title}</h2>${groups.map(sourcePanel).join("")}</div>${newsControls()}
    <div id="feed-results">${feedResults()}</div>`;
}

function india() {
  const showChannels = route.section === "channels";
  const group = indiaGroup();
  const showRbi = route.section === "rbi";
  main.innerHTML = headline("India", "Indian government releases and market news channels.", refreshControl()) +
    sectionLinks() + `<section id="${showChannels ? "channels" : showRbi ? "rbi" : "government"}" tabindex="-1">
    <div class="feed-heading"><h2>${showChannels ? "Indian news channels" : showRbi ? "RBI press releases" : "Government bodies"}</h2>${sourcePanel(group)}</div>${newsControls()}
    <div id="feed-results">${feedResults()}</div></section>`;
}

function indexNews(page, symbol) {
  const index = indexes[page];
  const symbols = new Set(page === "banks" ? bankSymbols : catalogue.filter(c => c.exchange === page).map(c => c.symbol));
  index.symbols.forEach(value => symbols.add(value));
  return stories.filter(item => symbol
    ? item.symbols.includes(symbol)
    : item.indexes?.includes(page) || item.symbols.some(value => symbols.has(value)) || (page === "banks" && item.source === "RBI"));
}

function exchangeUrl(symbol) {
  const url = new URL(feeds.find(source => source.name === "NSE").page);
  url.searchParams.set("symbol", symbol);
  url.searchParams.set("tabIndex", "equity");
  return url.href;
}

function companies() {
  const { page, section } = route;
  const index = indexes[page];
  const name = page === "nifty" ? "NIFTY" : page === "sensex" ? "SENSEX" : "Bank Nifty";
  const matching = catalogue.filter(company => {
    if (section === "index") return index.symbols.includes(company.symbol);
    if (page === "banks") return company.bank === section;
    if (section === "large") return index.symbols.includes(company.symbol) || company.exchange === page && company.cap === "large";
    return company.exchange === page && company.cap === section && !bankSymbols.has(company.symbol);
  }).filter(company => (company.name + " " + company.symbol).toLowerCase().includes(term.toLowerCase())).sort((a, b) => a.name.localeCompare(b.name));
  const label = nav.find(([key]) => key === page)[2].find(([key]) => key === section)[1];
  main.innerHTML = headline(name, "Company directory, official disclosures and market news.", refreshControl()) + sectionLinks() +
    (section === "news" ? `<div class="feed-heading"><h2>${label}</h2></div>${newsControls()}<div id="feed-results">${feedResults()}</div>` :
    `<div class="directory-top"><div><h2>${label}</h2><p id="company-count">${matching.length} companies · ${section === "index" ? index.date : "Tracked coverage"}</p></div>
      <label class="directory-search">Search companies <input type="search" id="company-search" placeholder="Name or symbol" value="${escape(term)}"></label>
      <a class="button" href="${index.reference}" target="_blank" rel="noopener noreferrer">Index source</a></div>
      <div id="company-results">${companyList(matching)}</div>`);
}

function companyList(matching) {
  return matching.length ? `<ul class="company-list">${matching.map(company => `
    <li><button type="button" class="company-button" data-company="${escape(company.symbol)}">
      <span class="symbol">${escape(company.symbol)}</span><strong>${escape(company.name)}</strong><span class="company-action">View company</span>
    </button></li>`).join("")}</ul>` : '<p class="empty">No companies match this search.</p>';
}

function sourceDirectory() {
  main.innerHTML = headline("Other") + sectionLinks() + '<h2 class="subhead">Source Directory</h2>' +
    `<div class="source-list">${[["government", "Indian government bodies"], ["channels", "Indian news channels"], ["filings", "Exchanges"], ["us", "U.S. sources"], ["world", "International sources"]].map(([key, label]) =>
      `<section><h3>${label}</h3>${sourcePanel(key)}</section>`).join("")}</div>`;
}

function ledgerAmount(amount) {
  return money.format(amount / 100);
}

function moneyClass(amount) {
  return amount > 0 ? "positive" : amount < 0 ? "negative" : "";
}

function calendar() {
  const entries = ledger.filter(row => row.date.startsWith(displayedMonth + "-"));
  const totals = ledgerSummary(entries);
  const [year, month] = displayedMonth.split("-").map(Number);
  const first = new Date(Date.UTC(year, month - 1, 1));
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const offset = (first.getUTCDay() + 6) % 7;
  const daily = entries.filter(row => row.date === selectedDay);
  main.innerHTML = headline("Other") + sectionLinks() + `<div class="feed-heading"><div><h2>Profit &amp; Loss Calendar</h2><p class="muted">Entries are saved in this browser.</p></div>
    <button class="button" data-export type="button" ${ledger.length ? "" : "disabled"}>Export CSV</button></div>
    <div class="pnl-totals">${[["Profit", totals.profit], ["Loss", totals.loss], ["Net P&amp;L", totals.net]].map(([label, value]) =>
      `<div><span>${label}</span><strong class="${moneyClass(value)}">${ledgerAmount(value)}</strong></div>`).join("")}</div>
    <div class="calendar-layout">
      <section class="calendar"><div class="calendar-header">
        <button type="button" class="button" data-month="-1" aria-label="Previous month">‹</button>
        <h3>${new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }).format(first)}</h3>
        <button type="button" class="button" data-month="1" aria-label="Next month">›</button>
      </div><div class="calendar-grid">
        ${["Mon","Tue","Wed","Thu","Fri","Sat","Sun"].map(label => `<span class="weekday">${label}</span>`).join("")}
        ${'<span class="calendar-blank"></span>'.repeat(offset)}
        ${Array.from({ length: days }, (_, n) => {
          const iso = displayedMonth + "-" + String(n + 1).padStart(2, "0");
          const rows = entries.filter(entry => entry.date === iso);
          const net = ledgerSummary(rows).net;
          return `<button type="button" class="day ${moneyClass(net)}" aria-pressed="${iso === selectedDay}" data-day="${iso}" aria-label="${displayDay(iso)}${rows.length ? ", net " + ledgerAmount(net) : ""}"><span>${n + 1}</span>${rows.length ? `<small>${ledgerAmount(net)}</small>` : ""}</button>`;
        }).join("")}</div></section>
      <section class="ledger"><h3>${displayDay(selectedDay)}</h3>
        ${daily.length ? `<ul class="ledger-items">${daily.map(row => `<li><div><strong class="${moneyClass(row.amount)}">${ledgerAmount(row.amount)}</strong><p>${escape(row.note)}</p></div><span><button type="button" class="text-button" data-edit="${escape(row.id)}">Edit</button><button type="button" class="text-button" data-delete="${escape(row.id)}">Delete</button></span></li>`).join("")}</ul>` : '<p class="muted">No entries for this day.</p>'}
        <form id="ledger-form"><input type="hidden" name="id">
          <label>Date<input type="date" name="date" required value="${selectedDay}"></label>
          <label>P&amp;L in INR<input name="amount" inputmode="decimal" required placeholder="e.g. 1250 or -500"></label>
          <label>Note <span class="muted">(optional)</span><input name="note" maxlength="180" placeholder="Trade or reason"></label>
          <button type="submit" class="button primary">Save entry</button><p role="status" id="ledger-status"></p>
        </form>
      </section>
    </div>`;
}

function selectedHeatmap() {
  if (route.section !== "heatmap") return "";
  if (route.page === "nifty") return "nifty50";
  if (route.page === "sensex") return "sensex30";
  return route.market;
}

function heatmap() {
  const index = selectedHeatmap();
  const state = heatStates[index];
  const showIndexTabs = route.page === "other";
  const name = showIndexTabs ? "Other" : route.page === "nifty" ? "NIFTY" : "SENSEX";
  const checked = state?.checked ? stamp({ publishedAt: state.checked }) : "";
  main.innerHTML = headline(name) + sectionLinks() +
    `<h2 class="subhead">${showIndexTabs ? "EEP Factor Heap" : "Sector map"}</h2>` +
    heatmapMarkup(index, state?.snapshot, { ...state, loading: Boolean(state?.pending), showIndexTabs, checked });
  updateHeatTiles();
}

function updateHeatTiles() {
  const host = main.querySelector("#heat-results");
  const state = heatStates[selectedHeatmap()];
  if (host && state) renderHeatTiles(host, state.snapshot, state.sector, state.query, state.order);
}

function fetchHistory(force = false) {
  if (chartPending) return chartPending;
  chartPending = (async () => {
    try {
      const response = await fetch("./api/history" + (force ? "?refresh=1" : ""), { cache: force ? "no-store" : "default" });
      if (!response.ok) throw new Error("History unavailable");
      const data = await response.json();
      const saved = trendData;
      trendData = {
        brent: data.brent.length ? data.brent : saved?.brent ?? [],
        treasury: Object.fromEntries([1, 2, 3].map(term => [term, data.treasury[term].length ? data.treasury[term] : saved?.treasury[term] ?? []]))
      };
      chartError = !trendData.brent.length && !Object.values(trendData.treasury).some(series => series.length);
      store("sankalan_trends_v1", trendData);
    } catch {
      chartError = true;
    } finally {
      chartPending = undefined;
      if (route.page === "home") drawTrends(main, trendData, chartRange, chartError);
    }
  })();
  return chartPending;
}

function fetchHeatmap(force = false) {
  const index = selectedHeatmap();
  const state = heatStates[index];
  if (!state || state.pending) return state?.pending;
  state.pending = (async () => {
    try {
      const response = await fetch("./api/heatmap/" + index + (force ? "?refresh=1" : ""), { cache: "no-store" });
      if (!response.ok) throw new Error("NSE data unavailable");
      const snapshot = await response.json();
      if (!state.snapshot || snapshot.date >= state.snapshot.date) state.snapshot = snapshot;
      store("sankalan_" + index + "_v1", state.snapshot);
      state.checked = new Date().toISOString();
      state.error = false;
    } catch {
      state.error = true;
    } finally {
      state.pending = undefined;
      if (selectedHeatmap() === index) {
        const active = document.activeElement;
        const selection = active?.id === "heat-query" ? [active.selectionStart, active.selectionEnd] : null;
        const selector = force ? "[data-heat-refresh]" : active?.matches("#heat-query, #heat-sector, #heat-order") ? "#" + active.id : "";
        rerenderKeepingFocus(selector);
        if (selection) main.querySelector("#heat-query")?.setSelectionRange(...selection);
      }
    }
  })();
  if (force) heatmap();
  return state.pending;
}

function renderBody() {
  main.className = "content";
  openLatestDay();
  if (route.section === "heatmap") heatmap();
  else if (route.page === "home") renderHome();
  else if (route.page === "foreign") foreign();
  else if (route.page === "india") india();
  else if (route.page === "other") {
    if (route.section === "sources") sourceDirectory();
    else if (route.section === "left") leftOutList();
    else calendar();
  }
  else companies();
}

function renderRoute(focus = false) {
  route = readRoute();
  term = "";
  session = "";
  header();
  renderBody();
  if (route.page === "home") fetchHistory();
  if (heatStates[selectedHeatmap()]) fetchHeatmap();
  if (route.section !== "heatmap" && !updatedAt && !refreshing) refresh();
  if (!focus) return;
  window.scrollTo({ top: 0, behavior: "instant" });
  const target = route.page === "india" ? document.getElementById(route.section) : main;
  target?.focus({ preventScroll: true });
  if (route.page === "india" && route.section === "rbi") target?.scrollIntoView({ block: "start" });
}

function rerenderKeepingFocus(selector) {
  renderBody();
  if (selector) main.querySelector(selector)?.focus({ preventScroll: true });
}

function updateMarketView() {
  syncRefreshControl();
  if (route.page === "home") {
    main.querySelector(".market-grid").innerHTML = quoteCards();
    main.querySelector(".morning").innerHTML = morningSummary();
    main.querySelector(".checked").innerHTML = newsSummary();
    main.querySelector(".board-status").textContent = quoteStatus;
  }
  if (route.section === "left") leftOutList();
  const results = main.querySelector("#feed-results");
  if (!results) return;
  openLatestDay();
  if (!dayChosen) main.querySelector("#feed-date").value = day;
  const active = document.activeElement;
  const focused = results.contains(active);
  const fromDialog = article.open && results.contains(dialogTrigger);
  results.innerHTML = feedResults();
  if (focused || fromDialog) {
    const previous = focused ? active : dialogTrigger;
    const replacement = [...results.querySelectorAll("button, a")].find(control =>
      control.tagName === previous.tagName && (control.dataset.story || control.href) === (previous.dataset.story || previous.href));
    if (focused) (replacement ?? main).focus({ preventScroll: true });
    else dialogTrigger = replacement ?? main;
  }
}

async function refresh(manual = false) {
  if (refreshing) return refreshing;
  refreshing = (async () => {
    try {
      const response = await fetch(manual ? "./api/market?refresh=1" : "./api/market", { cache: manual ? "no-store" : "default" });
      if (!response.ok) throw new Error("Refresh unavailable");
      const payload = await response.json();
      for (const [id, quote] of Object.entries(payload.observed)) {
        if (!observed[id] || quote.date >= observed[id].date) observed[id] = quote;
      }
      store("sankalan_observations_v1", observed);
      statuses = payload.statuses;
      leftOut = payload.leftOut ?? [];
      checked = payload.checked ?? [];
      team = payload.team || team;
      const dropped = new Set(leftOut.map(item => item.url));
      stories = combineArticles([...stories, ...payload.articles]).filter(item => !dropped.has(item.url));
      store(archiveKey, stories.filter(item => !seedArticles.some(seed => seed.url === item.url)).slice(0, 1200));
      updatedAt = payload.refreshedAt;
      quoteStatus = Object.keys(payload.observed).length
        ? "Sources checked. Observation dates are shown on each quote."
        : "Showing the latest saved observations. The quote feed is unavailable.";
      refreshMessage = statuses.some(status => status.available) ? "" : "The live feeds are unavailable. Saved articles are shown.";
    } catch {
      refreshMessage = "Refresh unavailable. Showing saved data.";
      quoteStatus = refreshMessage;
    } finally {
      refreshing = undefined;
      updateMarketView();
    }
  })();
  syncRefreshControl();
  return refreshing;
}

function openStory(url, trigger) {
  const item = stories.find(record => record.url === url || record.links.some(link => link.url === url));
  if (item) openArticle(item, trigger);
}

function openArticle(item, trigger) {
  const name = item.publisher || (item.group === "filings" ? "Filing issuer unavailable" : item.source);
  const publishedDay = item.publishedAt ? inIndia(item.publishedAt).day : item.dateOnly;
  const updates = item.updatedAt
    ? `<dt>Last updated</dt><dd>${displayDay(inIndia(item.updatedAt).day)} · ${publicationTime({ publishedAt: item.updatedAt })}</dd>` : "";
  const distributedBy = item.group === "filings" || name !== item.source
    ? `<dt>Distributed by</dt><dd>${escape(item.source)}</dd>` : "";
  openDialog(`<div class="story-meta"><span>${escape(visiblePublisher(item))}</span></div>
    <h2 id="article-title">${escape(item.title)}</h2><p>${escape(item.summary)}</p>
    <dl><dt>Publisher</dt><dd>${escape(name)}</dd>
    ${distributedBy}
    <dt>Publication date</dt><dd>${displayDay(publishedDay) || "Unavailable"}</dd>
    <dt>${item.timeLabel === "Exchange broadcast" ? "Exchange broadcast time" : "Publication time"}</dt><dd>${publicationTime(item)}</dd>
    ${item.publicationRaw ? `<dt>Source timestamp</dt><dd>${escape(item.publicationRaw)}${item.publicationZone ? ` · Source local time (${escape(item.publicationZone)})` : ""}</dd>` : ""}
    ${item.receivedAt && item.receivedAt !== item.publishedAt ? `<dt>Exchange receipt</dt><dd>${publicationTime({ publishedAt: item.receivedAt, publicationPrecision: "second" })}</dd>` : ""}
    ${item.checks ? `<dt>Checks</dt><dd>${escape(item.checks)}</dd>` : ""}
    ${item.pramaan ? `<dt>PRAMAAN</dt><dd>${escape(item.pramaan)}</dd>` : ""}
    ${item.tarka ? `<dt>TARKA</dt><dd>${escape(item.tarka)}</dd>` : ""}
    ${updates}</dl>
    <ul class="article-sources">${item.links.map(link => `
      <li><a href="${escape(link.url)}" target="_blank" rel="noopener noreferrer">Read at ${escape(link.name)}</a>
      ${link.publishedAt ? publicationTime(link, link.timeLabel || "Published") : ""}</li>`).join("")}</ul>`, trigger);
}

function openCompany(company, trigger) {
  const list = indexNews(route.page, company.symbol);
  openDialog(`<p class="symbol">${escape(company.symbol)}</p><h2 id="article-title">${escape(company.name)}</h2>
    <div class="source-strip">
      ${company.website ? `<a href="${escape(company.website)}" target="_blank" rel="noopener noreferrer">Company website</a>` : ""}
      <a href="${escape(exchangeUrl(company.symbol))}" target="_blank" rel="noopener noreferrer">NSE filings</a>
      <a href="https://www.bseindia.com/corporates/ann.html" target="_blank" rel="noopener noreferrer">BSE announcements</a>
    </div>
    <h3>Recent articles and disclosures</h3>
    ${list.length ? list.slice(0, 12).map(storyCard).join("") : '<p class="muted">No collected articles for this company yet.</p>'}`, trigger);
}

function openDialog(content, trigger) {
  if (!article.open) dialogTrigger = trigger;
  article.innerHTML = `<div class="dialog-inner"><button type="button" class="button dialog-close" aria-label="Close details" autofocus>×</button>${content}</div>`;
  if (!article.open) article.showModal();
  else article.querySelector(".dialog-close").focus();
}

function navigateMonth(delta) {
  const [year, month] = displayedMonth.split("-").map(Number);
  displayedMonth = new Date(Date.UTC(year, month - 1 + delta, 1)).toISOString().slice(0, 7);
  selectedDay = displayedMonth + "-01";
  rerenderKeepingFocus(`[data-month="${delta}"]`);
}

function deleteEntry(id) {
  const row = ledger.find(entry => entry.id === id);
  if (!row || !confirm(`Delete the entry of ${ledgerAmount(row.amount)} on ${displayDay(row.date)}?`)) return;
  const next = loadLedger().filter(entry => entry.id !== id);
  const saved = persistLedger(next);
  if (saved) ledger = next;
  calendar();
  main.querySelector("#ledger-status").textContent = saved ? "Entry deleted." : "This browser could not delete the entry.";
  main.querySelector("#ledger-form button").focus();
}

function exportLedger() {
  const cell = value => '"' + String(value).replaceAll('"', '""') + '"';
  const safeNote = value => /^[=+@\-\t\r]/.test(value) ? "'" + value : value;
  const rows = ledger.map(row => [row.date, (row.amount / 100).toFixed(2), safeNote(row.note)].map(cell).join(","));
  const url = URL.createObjectURL(new Blob(["\uFEFFDate,Net P&L INR,Note\r\n" + rows.join("\r\n")], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.download = "sankalan-pnl.csv";
  link.href = url;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function setFlyout(entry, open) {
  for (const item of top.querySelectorAll(".nav-entry")) {
    const visible = item === entry && open;
    item.querySelector(".flyout").hidden = !visible;
    item.querySelector(".nav-toggle").setAttribute("aria-expanded", String(visible));
  }
}

top.addEventListener("click", event => {
  const button = event.target.closest(".nav-toggle");
  if (button) setFlyout(button.closest(".nav-entry"), button.getAttribute("aria-expanded") !== "true");
  const menu = event.target.closest(".mobile-menu");
  if (menu) {
    expanding = !expanding;
    menu.setAttribute("aria-expanded", String(expanding));
    top.querySelector("#site-nav").classList.toggle("expanded", expanding);
    if (!expanding) setFlyout(null, false);
  }
  const link = event.target.closest("a");
  if (link && link.hash === location.hash) {
    expanding = false;
    renderRoute(true);
  }
});

top.addEventListener("pointerover", event => {
  const entry = event.target.closest(".nav-entry");
  if (hover.matches && entry && !event.target.closest(".nav-toggle") && !entry.contains(event.relatedTarget)) setFlyout(entry, true);
});
top.addEventListener("pointerout", event => {
  const entry = event.target.closest(".nav-entry");
  if (hover.matches && entry && !entry.contains(event.relatedTarget) && !entry.contains(document.activeElement)) setFlyout(null, false);
});
document.addEventListener("pointerdown", event => {
  if (!top.contains(event.target)) setFlyout(null, false);
});
top.addEventListener("focusout", event => {
  if (event.relatedTarget && !top.contains(event.relatedTarget)) setFlyout(null, false);
});
top.addEventListener("keydown", event => {
  if (event.key !== "Escape") return;
  const active = top.querySelector('.nav-toggle[aria-expanded="true"]');
  setFlyout(null, false);
  active?.focus();
});

window.addEventListener("hashchange", () => { expanding = false; renderRoute(true); });
document.querySelector(".skip").addEventListener("click", event => { event.preventDefault(); main.focus(); });

main.addEventListener("click", event => {
  const sectionLink = event.target.closest(".section-tabs a");
  if (sectionLink?.hash === "#india/rbi" && location.hash === sectionLink.hash) {
    event.preventDefault();
    const target = main.querySelector("#rbi");
    target?.focus({ preventScroll: true });
    target?.scrollIntoView({ block: "start" });
    return;
  }
  const button = event.target.closest("button");
  if (!button) return;
  const data = button.dataset;
  if ("refresh" in data) {
    if (refreshing) return;
    if (route.page === "home") fetchHistory(true);
    refresh(true);
  } else if ("range" in data) {
    chartRange = data.range;
    for (const control of main.querySelectorAll("[data-range]")) control.setAttribute("aria-pressed", String(control === button));
    drawTrends(main, trendData, chartRange, chartError);
  } else if ("heatRefresh" in data) {
    fetchHeatmap(true);
  } else if ("heatReset" in data) {
    Object.assign(heatStates[selectedHeatmap()], { sector: "", query: "", order: "alphabetical" });
    rerenderKeepingFocus("[data-heat-reset]");
  } else if ("session" in data) {
    session = data.session;
    rerenderKeepingFocus(`[data-session="${session}"]`);
  } else if ("story" in data) openStory(data.story, button);
  else if ("company" in data) openCompany(catalogue.find(company => company.symbol === data.company), button);
  else if ("month" in data) navigateMonth(Number(data.month));
  else if ("day" in data) {
    selectedDay = data.day;
    rerenderKeepingFocus(`[data-day="${selectedDay}"]`);
  } else if ("edit" in data) {
    const row = ledger.find(entry => entry.id === data.edit);
    const form = main.querySelector("#ledger-form");
    form.elements.id.value = row.id;
    form.elements.amount.value = (row.amount / 100).toFixed(2);
    form.elements.note.value = row.note;
    form.elements.amount.focus();
  } else if ("delete" in data) deleteEntry(data.delete);
  else if ("export" in data) exportLedger();
});

main.addEventListener("change", event => {
  if (event.target.id === "heat-sector" || event.target.id === "heat-order") {
    const key = event.target.id.slice(5);
    heatStates[selectedHeatmap()][key] = event.target.value;
    updateHeatTiles();
  }
  if (event.target.id === "feed-date" && dateIsValid(event.target.value)) {
    day = event.target.value;
    dayChosen = true;
    // Replacing the input while a year is being typed would discard the remaining digits.
    main.querySelector("#feed-results").innerHTML = feedResults();
  }
});

main.addEventListener("input", event => {
  if (event.target.id === "heat-query") {
    heatStates[selectedHeatmap()].query = event.target.value;
    updateHeatTiles();
  }
  if (event.target.id !== "company-search") return;
  const position = event.target.selectionStart;
  term = event.target.value;
  rerenderKeepingFocus("#company-search");
  main.querySelector("#company-search").setSelectionRange(position, position);
});

main.addEventListener("submit", event => {
  if (!event.target.matches("#ledger-form")) return;
  event.preventDefault();
  const fields = new FormData(event.target);
  const date = fields.get("date");
  const amount = paise(fields.get("amount"));
  const note = String(fields.get("note")).trim().slice(0, 180);
  const status = main.querySelector("#ledger-status");
  if (!dateIsValid(date) || amount === null) {
    status.textContent = "Enter a valid date and an amount with up to two decimal places.";
    return;
  }
  const id = fields.get("id") || entryId();
  const next = [...loadLedger().filter(entry => entry.id !== id), { id, date, amount, note }];
  if (!persistLedger(next)) {
    status.textContent = "This browser could not save the entry.";
    return;
  }
  ledger = next;
  displayedMonth = date.slice(0, 7);
  selectedDay = date;
  calendar();
  main.querySelector("#ledger-status").textContent = "Entry saved.";
  main.querySelector("#ledger-form button").focus();
});

article.addEventListener("click", event => {
  if (event.target === article || event.target.closest(".dialog-close")) article.close();
  const story = event.target.closest("[data-story]");
  if (story) openStory(story.dataset.story, story);
});
article.addEventListener("close", () => { if (dialogTrigger?.isConnected) dialogTrigger.focus(); });

renderRoute();
const initialRbi = main.querySelector("#rbi");
if (initialRbi) {
  window.addEventListener("load", () => {
    requestAnimationFrame(() => {
      if (initialRbi.isConnected) initialRbi.scrollIntoView({ block: "start", behavior: "instant" });
    });
  }, { once: true });
}
setInterval(updateClocks, 1000);
setInterval(() => {
  if (document.hidden) return;
  if (heatStates[selectedHeatmap()]) fetchHeatmap();
  // A page left open overnight still shows this morning's news.
  if (route.page === "home" && !(Date.now() - Date.parse(updatedAt) < 30 * 60_000)) refresh();
}, 5 * 60_000);
