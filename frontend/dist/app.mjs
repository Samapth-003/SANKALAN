import {
  categoryNames, companies, companyMap, edition, filings, indexReferences, inSampleIndex, nseCompanyUrl,
  officialItems, pages, publicationRecords, publicationWindow, researchNote, sources, windows
} from "./data.mjs";
import { featureCsv, featureRecord, sourcePages } from "./features.mjs";
import { menuForRoute, navigation } from "./navigation.mjs";

const paths = {
  layers: '<path d="m12 3 9 5-9 5-9-5zM3 12l9 5 9-5M3 16l9 5 9-5"/>',
  news: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 7h8M8 11h8M8 15h5"/>',
  activity: '<path d="M3 18h18M4 14l5-5 4 3 6-7M16 5h3v3"/>',
  bars: '<path d="M3 20h18M7 16v-5m5 5V5m5 11V8"/>',
  bank: '<path d="m3 9 9-6 9 6H3Zm2 2v7m5-7v7m4-7v7m5-7v7M3 21h18"/>',
  link: '<path d="M10 13a4 4 0 0 0 6 .5l3-3a4 4 0 1 0-6-6l-1.5 1.5m.5 5a4 4 0 0 0-6-.5l-3 3a4 4 0 1 0 6 6l1.5-1.5"/>',
  calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18m-12 4h3m-3 3h5"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/>',
  moon: '<path d="M20.4 15.2A9 9 0 1 1 8.8 3.6a7 7 0 0 0 11.6 11.6Z"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  right: '<path d="m9 6 6 6-6 6"/>',
  open: '<path d="M14 3h7v7m0-7-10 10m-1-8H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>',
  shield: '<path d="m12 22 2.7-1.4C18.6 18.6 21 15 21 11V5l-9-3-9 3v6c0 4 2.4 7.6 6.3 9.6Z"/><path d="m9 12 2 2 4-4"/>',
  lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3m-4 4v2"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  building: '<path d="M4 21h16m-14 0V7l6-4 6 4v14M10 10h4m-4 4h4m-4 4h4"/>',
  review: '<path d="M9 4H6a2 2 0 0 0-2 2v14h16V6a2 2 0 0 0-2-2h-3M9 3h6v4H9zM8 13l3 3 5-5"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  download: '<path d="M12 3v13m-5-5 5 5 5-5M4 17v4h16v-4"/>',
  list: '<path d="M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"/>'
};

function icon(name) {
  return `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name]}</svg>`;
}

function safe(value) {
  return String(value).replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[character]);
}

const topbar = document.querySelector("#topbar");
const workspaceMeta = document.querySelector("#workspace-meta");
const header = document.querySelector("#page-header");
const filters = document.querySelector("#filters");
const content = document.querySelector("#content");
const main = document.querySelector("#main-content");
const detail = document.querySelector("#detail");
const compact = window.matchMedia("(max-width: 880px)");
const storageKey = "sankalan-reviewed-sample-v1";

const sortedItems = [...officialItems, ...filings].sort((a, b) => (b.day + b.time).localeCompare(a.day + a.time));
const itemMap = new Map(sortedItems.map(item => [item.id, item]));
const companyPages = {
  nifty: { index: "NIFTY 50 sample", categories: ["large", "mid", "small"], directory: "Companies", filings: "Company filings", initialView: "directory" },
  sensex: { index: "SENSEX 30 sample", categories: ["large", "mid", "small"], directory: "Companies", filings: "BSE filings", initialView: "filings" },
  banks: { index: "NIFTY Bank sample", categories: ["public", "private"], directory: "Bank coverage", filings: "Bank disclosures", initialView: "directory" }
};
const priority = new Set(["co-2", "ind-2", "co-14", "co-4", "co-16", "ind-8"]);
const sourceGroups = ["Regulators", "Exchanges", "Government"];
const dateFormat = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "Asia/Kolkata" });
const editionLabel = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" }).format(new Date(edition));
const reviewed = loadReview();
let state;
let trigger;
let dialogRecord;
let openMenu;

function loadReview() {
  try {
    const stored = JSON.parse(localStorage.getItem(storageKey));
    return new Set(Array.isArray(stored) ? stored.filter(id => itemMap.has(id)) : []);
  } catch {
    return new Set();
  }
}

function saveReview() {
  try {
    localStorage.setItem(storageKey, JSON.stringify([...reviewed]));
    return true;
  } catch {
    return false;
  }
}

function currentRoute() {
  const [segment, view, window, category] = location.hash.slice(1).split("/");
  const page = Object.hasOwn(pages, segment) ? segment : "news";
  const company = companyPages[page];
  return {
    page,
    view: company && ["directory", "filings"].includes(view) ? view : company?.initialView ?? "directory",
    window: windows.some(period => period.id === window) ? window : "",
    category: company?.categories.includes(category) ? category : ""
  };
}

function renderNavigation() {
  openMenu = undefined;
  const active = menuForRoute(state);
  topbar.innerHTML = `
    <div class="topbar-inner">
      <a class="brand" href="#news"><span class="brand-mark">${icon("layers")}</span><span>SANKALAN <small>2.0</small></span></a>
      <nav class="primary-nav" aria-label="Main navigation">
        ${Object.entries(navigation).map(([key, menu]) => `
          <button type="button" class="nav-trigger ${key === active ? "is-current" : ""}" data-menu="${key}" aria-controls="menu-panel" aria-expanded="false">${menu.label}</button>
        `).join("")}
        <div class="menu-panel" id="menu-panel" hidden></div>
      </nav>
    </div>`;
  workspaceMeta.innerHTML = `
    <div class="breadcrumb"><span>Workspace</span>${icon("right")}<strong>${pages[state.page].name}</strong></div>
    <div class="top-meta"><time datetime="${edition}">${icon("calendar")} ${editionLabel} · IST</time><span class="demo-badge">Sample data</span></div>`;
}

function menuButton(key) {
  return topbar.querySelector(`[data-menu="${key}"]`);
}

function setMenu(key) {
  if (openMenu) menuButton(openMenu).setAttribute("aria-expanded", "false");
  openMenu = key;
  const panel = topbar.querySelector("#menu-panel");
  panel.hidden = !key;
  if (!key) return;

  menuButton(key).setAttribute("aria-expanded", "true");
  const { label, groups } = navigation[key];
  panel.innerHTML = `
    <div class="menu-rail" role="group" aria-label="${label} sections">
      ${groups.map((group, index) => `
        <button type="button" data-menu-section="${index}" aria-pressed="${index === 0}" aria-controls="menu-links">${group.label}</button>
      `).join("")}
    </div>
    <section class="menu-links" id="menu-links" aria-labelledby="menu-title"></section>`;
  renderMenuSection(0);
  panel.scrollTop = 0;
  panel.querySelector("[data-menu-section]").focus({ preventScroll: true });
}

function renderMenuSection(index) {
  const group = navigation[openMenu].groups[index];
  for (const button of topbar.querySelectorAll("[data-menu-section]")) {
    button.setAttribute("aria-pressed", String(Number(button.dataset.menuSection) === index));
  }
  topbar.querySelector("#menu-links").innerHTML = `
    <h2 id="menu-title">${group.label}</h2>
    ${group.description ? `<p class="menu-intro">${group.description}</p><span class="menu-private">${icon("lock")} Private workspace</span>` : ""}
    <ul class="menu-link-grid">${group.links.map(([title, href, description]) => `
      <li><a href="${href}"><strong>${title}</strong>${description ? `<span>${description}</span>` : ""}</a></li>
    `).join("")}</ul>`;
}

function renderHeader() {
  const page = pages[state.page];
  const reference = indexReferences[state.page];
  const companyPage = companyPages[state.page];
  if (state.page === "news") {
    header.innerHTML = `
      <section class="hero">
        <div class="hero-copy">
          <div class="hero-context">${icon("calendar")} Sample edition · ${editionLabel}</div>
          <h1>News Desk</h1>
          <p>${page.subtitle}</p>
        </div>
        <div class="session-graphic" aria-label="Publication windows in Indian Standard Time">
          <div class="graphic-label">Publication windows <span>IST</span></div>
          <div class="session-bar" aria-hidden="true"><span></span><span></span><span></span></div>
          <div class="session-ticks" aria-hidden="true"><span>12 AM</span><span>9 AM</span><span>4 PM</span></div>
          <div class="session-key"><span><i></i> After hours</span><span><i></i> Day session</span></div>
        </div>
      </section>
      <div class="metrics" aria-label="Edition summary">
        ${metric(sortedItems.length, "Unique updates", "news", "green")}
        ${metric(Object.keys(sources).length, "Official sources", "shield", "blue")}
        ${metric(filings.filter(item => item.venues.length > 1).length, "Cross-listed filings", "link", "gold")}
      </div>`;
    return;
  }

  header.innerHTML = `<div class="page-heading"><div><h1>${page.name}</h1><p>${page.subtitle}</p></div>
    ${state.page === "review" ? `<button class="primary-button" type="button" data-export>${icon("download")} Export CSV</button>` : ""}
    ${reference ? `<a class="secondary-button" href="${safe(reference.url)}" target="_blank" rel="noopener noreferrer">${reference.label} ${icon("open")}</a>` : ""}
    </div>`;
  if (companyPage) {
    header.insertAdjacentHTML("beforeend", `
      <nav class="view-tabs" aria-label="Company page view">
        <a href="#${state.page}/directory" ${state.view === "directory" ? 'aria-current="page"' : ""}>${icon("building")} ${companyPage.directory}</a>
        <a href="#${state.page}/filings" ${state.view === "filings" ? 'aria-current="page"' : ""}>${icon("news")} ${companyPage.filings}</a>
      </nav>`);
  }
}
function metric(value, label, mark, color) {
  return `<div class="metric"><span class="metric-mark ${color}">${icon(mark)}</span><div><strong>${value}</strong><span>${label}</span></div></div>`;
}

function selectField(name, label, entries) {
  return `<label class="select-field"><select aria-label="${safe(label)}" data-filter="${name}">
    ${entries.map(([value, text]) => `<option value="${safe(value)}" ${value === state[name] ? "selected" : ""}>${safe(text)}</option>`).join("")}
    </select>${icon("down")}</label>`;
}

function searchField(placeholder) {
  return `<label class="search-field">${icon("search")}
    <input id="search" type="search" aria-label="${placeholder}" placeholder="${placeholder}" value="${safe(state.term)}" autocomplete="off">
  </label>`;
}

function chipGroup(group, label, entries) {
  return `<div class="chip-row" role="group" aria-label="${label}">
    ${entries.map(([value, text, mark]) => `<button class="chip" type="button" data-chip="${group}" data-value="${value}" aria-pressed="${value === state[group]}">${mark ? icon(mark) : ""}${text}</button>`).join("")}
  </div>`;
}

function categoryFilter() {
  const { categories, index } = companyPages[state.page];
  return chipGroup("category", "Company category", [["", "All companies"], ["index", index], ...categories.map(key => [key, categoryNames[key]])]);
}

function feedItems() {
  if (state.page === "official") return sortedItems.filter(item => !item.symbol);
  if (state.page === "sensex") return sortedItems.filter(item => item.page === "sensex" && item.venues.includes("BSE"));
  if (state.page === "banks") return sortedItems.filter(item => item.page === "banks" || item.source === "RBI");
  if (companyPages[state.page]) return sortedItems.filter(item => item.page === state.page);
  return sortedItems;
}

function renderFilters() {
  if (state.page === "sources") {
    filters.innerHTML = `<div class="toolbar">${searchField("Search official sources")}
      ${selectField("source", "Source category", [["", "All categories"], ...sourceGroups.map(name => [name, name])])}</div>`;
    return;
  }
  if (companyPages[state.page] && state.view === "directory") {
    filters.innerHTML = `<div class="toolbar">${searchField("Search by company or symbol")}</div>${categoryFilter()}`;
    return;
  }

  const items = feedItems();
  const topics = [...new Set(items.map(item => item.topic))].sort();
  const publishers = [...new Set(items.flatMap(item => item.venues || [item.source]))].sort();
  filters.innerHTML = `<div class="toolbar">
    ${searchField(state.page === "official" ? "Search official releases" : "Search headlines, companies or symbols")}
    ${selectField("source", "Filter by source", [["", "All sources"], ...publishers.map(key => [key, key])])}
    ${selectField("topic", "Filter by event type", [["", "All event types"], ...topics.map(key => [key, key])])}
    ${state.page === "news" || state.page === "banks" ? selectField("kind", "Filter by update type", [["", "All updates"], ["official", state.page === "banks" ? "RBI releases" : "Official releases"], ["filing", state.page === "banks" ? "Bank filings" : "Company filings"]]) : ""}
    ${state.page === "review" ? selectField("status", "Filter by review status", [["", "All statuses"], ["pending", "Pending"], ["reviewed", "Reviewed"]]) : ""}
  </div>
  <div class="filter-groups">
    ${chipGroup("window", "Publication window", [["", "All windows", "list"], ...windows.map(window => [window.id, window.name, window.icon])])}
    ${companyPages[state.page] ? categoryFilter() : ""}
  </div>`;
}

function matches(...fields) {
  const haystack = fields.filter(Boolean).join(" ").toLowerCase();
  return state.term.trim().toLowerCase().split(/\s+/).every(word => haystack.includes(word));
}

function displayPublication(item) {
  return state.page === "sensex" ? publicationRecords(item).find(record => record.key === "BSE") : item;
}

function matchesCategory(company) {
  return !state.category || (company && (state.category === "index" ? inSampleIndex(company) : company.category === state.category));
}

function filteredItems() {
  return feedItems().filter(item => {
    const company = companyMap.get(item.symbol);
    const publishers = item.venues || [item.source];
    const stamp = displayPublication(item);
    return (!state.source || publishers.includes(state.source)) &&
      (!state.topic || item.topic === state.topic) &&
      matchesCategory(company) && (!state.kind || (company ? "filing" : "official") === state.kind) &&
      (!state.window || publicationWindow(stamp.day, stamp.time) === state.window) &&
      (!state.status || reviewed.has(item.id) === (state.status === "reviewed")) &&
      matches(item.title, item.summary, item.topic, publishers.map(key => key + " " + sources[key].name).join(" "), company?.name, company?.symbol);
  }).sort((left, right) => {
    const a = displayPublication(left);
    const b = displayPublication(right);
    return (b.day + b.time).localeCompare(a.day + a.time);
  });
}

function pill(label, color = "") {
  return `<span class="pill ${color}">${safe(label)}</span>`;
}

function prettyTime(time) {
  const [hours, minutes] = time.split(":").map(Number);
  return `${hours % 12 || 12}:${String(minutes).padStart(2, "0")} ${hours >= 12 ? "PM" : "AM"}`;
}

function timeLabel(item, full = false) {
  return `<time datetime="${item.day}T${item.time}:00+05:30">${dateFormat.format(new Date(item.day))} · ${prettyTime(item.time)}${full ? " IST" : ""}</time>`;
}

function sourceTags(item) {
  return (item.venues || [item.source]).map(key => pill(key, sources[key].color)).join("");
}

function storyRow(item) {
  const company = companyMap.get(item.symbol);
  return `<li><button class="story" type="button" data-item="${item.id}" aria-pressed="${item.id === state.selected}">
    <span class="story-meta"><span class="inline-tags">${sourceTags(item)}</span>${timeLabel(displayPublication(item))}</span>
    <span class="story-title">${safe(item.title)}</span>
    <span class="story-bottom"><span>${safe(company ? company.symbol + " · " + item.topic : item.topic)}</span>${priority.has(item.id) ? '<span class="priority" title="Review priority" aria-label="Review priority">★</span>' : icon("right")}</span>
  </button></li>`;
}

function storyWindow(window, items) {
  const subset = items.filter(item => {
    const stamp = displayPublication(item);
    return publicationWindow(stamp.day, stamp.time) === window.id;
  });
  return `<section class="window" aria-labelledby="window-${window.id}">
    <div class="window-header">
      <span class="window-icon ${window.id}">${icon(window.icon)}</span>
      <div><h2 id="window-${window.id}">${window.name}</h2><p>${window.time} IST</p></div>
      <span class="count">${subset.length}</span>
    </div>
    ${subset.length ? `<ul class="story-list">${subset.map(storyRow).join("")}</ul>` : '<p class="empty">No matching updates in this window.</p>'}
  </section>`;
}

function sourceLink(label, url, publication = "") {
  return `<li><a href="${safe(url)}" target="_blank" rel="noopener noreferrer">
    <span>${safe(label)}<small>${publication || safe(new URL(url).hostname)}</small></span>${icon("open")}
  </a></li>`;
}

function reviewStatus(item) {
  return reviewed.has(item.id) ? pill("Reviewed", "mint") : pill("Pending");
}

function renderInspector(item, id = "inspector-title") {
  const record = featureRecord(item, reviewed.has(item.id));
  const company = companyMap.get(item.symbol);
  const window = windows.find(window => window.id === record.publication_window);
  return `<div class="inspection-body">
    <div class="inline-tags">${sourceTags(item)}${reviewStatus(item)}</div>
    <h2 id="${id}">${safe(item.title)}</h2>
    <p class="summary">${safe(item.summary)}</p>
    <h3>Captured fields</h3>
    <dl class="record">
      <dt>First published</dt><dd>${timeLabel(item, true)}</dd>
      <dt>Window</dt><dd>${window.name}</dd>
      <dt>Event type</dt><dd>${safe(record.event_type)}</dd>
      ${company ? `<dt>Company</dt><dd>${safe(company.name)} <span class="record-code">${safe(company.symbol)}</span></dd>
      <dt>Category</dt><dd>${categoryNames[company.category]}</dd>` : ""}
    </dl>
    <details class="research-note"><summary>What to check</summary><p>${safe(researchNote(item))}</p></details>
    <h3>Publication trail</h3>
    <ul class="detail-links">${sourcePages(item).map(source => sourceLink(source.label, source.url, timeLabel(source, true))).join("")}</ul>
    <p class="detail-note">This sample headline and timestamp are fictional. Links open official publication portals.</p>
    <button type="button" class="secondary-button review-button" data-review="${item.id}" aria-pressed="${reviewed.has(item.id)}">${icon("check")} ${reviewed.has(item.id) ? "Mark as pending" : "Mark as reviewed"}</button>
    <p class="review-message" role="status"></p>
  </div>`;
}

function renderFeed(items) {
  const displayedWindows = state.window ? windows.filter(window => window.id === state.window) : windows;
  if (!items.some(item => item.id === state.selected)) {
    state.selected = displayedWindows.map(window => items.find(item => {
      const stamp = displayPublication(item);
      return publicationWindow(stamp.day, stamp.time) === window.id;
    })).find(Boolean)?.id;
  }
  const selected = itemMap.get(state.selected);
  const heading = state.page === "sensex" ? "BSE filing register" : state.page === "banks" ? "Bank disclosures and RBI releases" : "Publication feed";
  content.innerHTML = `
    <div class="results-heading"><h2>${heading}</h2><p role="status">${items.length} ${items.length === 1 ? "update" : "updates"}</p></div>
    <div class="desk">
      <div class="card feed">${displayedWindows.map(window => storyWindow(window, items)).join("")}</div>
      <aside class="card inspector" aria-label="Story inspector">
        <div class="inspector-head">${icon("review")} Story inspector</div>
        <div id="inspector">${selected ? renderInspector(selected) : '<p class="empty">Select an update to inspect its fields.</p>'}</div>
      </aside>
    </div>`;
}

function showCompany(company, button) {
  const companyFilings = sortedItems.filter(item => item.symbol === company.symbol);
  showDialog("Company profile", `<div class="inspection-body">
    <div class="inline-tags">${pill(company.symbol, "mint")}${pill(categoryNames[company.category])}</div>
    <h2 id="detail-title">${safe(company.name)}</h2>
    <h3>Official links</h3>
    <ul class="detail-links">
      ${sourceLink("Company website", company.site)}
      ${sourceLink("NSE company filings", nseCompanyUrl(company.symbol))}
      ${sourceLink("BSE corporate announcements", sources.BSE.url)}
    </ul>
    <p class="detail-note">Search BSE announcements for ${safe(company.name)}.</p>
    <h3>Sample filings</h3>
    ${companyFilings.length ? `<ul class="related-list">${companyFilings.map(item => `<li><button class="text-button" type="button" data-related="${item.id}">${safe(item.title)}</button></li>`).join("")}</ul>` : '<p class="detail-note">This edition has no sample filings for this company.</p>'}
    </div>`, button);
}

function renderCompanies() {
  const { index } = companyPages[state.page];
  const list = companies.filter(company => company.page === state.page && matchesCategory(company) &&
    matches(company.name, company.symbol, categoryNames[company.category]));
  if (state.page === "banks") {
    renderBankDirectory(list, index);
    return;
  }
  content.innerHTML = `
    <div class="results-heading"><h2>Company directory</h2><p role="status">${list.length} companies</p></div>
    ${list.length ? `<div class="card table-wrap"><table class="company-table">
      <thead><tr><th scope="col">Company</th><th scope="col">Category</th><th scope="col">Issuer and exchange links</th></tr></thead>
      <tbody>${list.map(company => `<tr>
        <td><strong>${safe(company.name)}</strong><small>${safe(company.symbol)}</small></td>
        <td><div class="inline-tags">${pill(categoryNames[company.category])}${inSampleIndex(company) ? pill(index, "mint") : ""}</div></td>
        <td><button class="secondary-button" type="button" data-company="${safe(company.symbol)}" aria-label="View sources for ${safe(company.name)}">${icon("link")} View sources</button></td>
      </tr>`).join("")}</tbody>
    </table></div>` : '<p class="card empty">No companies match these filters.</p>'}`;
}

function renderBankDirectory(list, index) {
  const sections = companyPages.banks.categories.map(category => {
    const banks = list.filter(bank => bank.category === category);
    return banks.length ? `<section class="card bank-section">
      <h3>${categoryNames[category]}</h3>
      <ul>${banks.map(bank => `<li>
        <div><strong>${safe(bank.name)}</strong><small>${safe(bank.symbol)}</small>${inSampleIndex(bank) ? pill(index, "mint") : ""}</div>
        <button class="secondary-button" type="button" data-company="${safe(bank.symbol)}" aria-label="View sources for ${safe(bank.name)}">${icon("link")} Sources</button>
      </li>`).join("")}</ul>
    </section>` : "";
  }).join("");

  content.innerHTML = `<div class="results-heading"><h2>Bank directory</h2><p role="status">${list.length} banks</p></div>
    <div class="bank-watch">${icon("bank")} <strong>Banking watch</strong>
      <button class="text-button" type="button" data-item="ind-1">RBI repo auction schedule</button>
      <button class="text-button" type="button" data-item="co-14">SBI proposed bond issue</button>
    </div>
    ${sections ? `<div class="bank-grid">${sections}</div>` : '<p class="card empty">No banks match these filters.</p>'}`;
}

function renderSources() {
  const entries = Object.entries(sources).filter(([key, source]) => (!state.source || source.category === state.source) &&
    matches(key, source.name, source.category, source.description));
  content.innerHTML = `
    <div class="results-heading"><h2>Official publication pages</h2><p role="status">${entries.length} sources</p></div>
    ${entries.length ? sourceGroups.map(group => {
      const subset = entries.filter(([, source]) => source.category === group);
      return subset.length ? `<section class="source-section"><h3>${group}</h3>
        <ul class="source-grid">${subset.map(([key, source]) => `
          <li class="card source-card">
            ${pill(key, source.color)}<h4>${safe(source.name)}</h4><p>${safe(source.description)}</p>
            <ul class="detail-links">${sourceLink("Official publication page", source.url)}
            ${source.circulars ? sourceLink("Exchange circulars", source.circulars) : ""}</ul>
          </li>`).join("")}</ul></section>` : "";
    }).join("") : '<p class="card empty">No sources match these filters.</p>'}`;
}

function renderReview(items) {
  header.querySelector("[data-export]").disabled = !items.length;
  content.innerHTML = `
    <div class="results-heading"><h2>Sample records</h2><p role="status">${items.filter(item => reviewed.has(item.id)).length} of ${items.length} reviewed</p></div>
    ${items.length ? `<div class="card table-wrap"><table class="review-table">
      <thead><tr><th scope="col">Headline</th><th scope="col">Event type</th><th scope="col">Published (IST)</th><th scope="col">Status</th></tr></thead>
      <tbody>${items.map(item => `<tr>
        <td><button type="button" class="text-button" data-item="${item.id}">${safe(item.title)}</button><div class="inline-tags">${sourceTags(item)}</div></td>
        <td>${safe(item.topic)}</td>
        <td>${timeLabel(item)}</td>
        <td>${reviewStatus(item)}</td>
      </tr>`).join("")}</tbody>
    </table></div>` : '<p class="card empty">No records match these filters.</p>'}
    <p class="local-note">CSV export includes the filtered sample records. Review status is saved in this browser.</p>`;
}

function renderContent() {
  if (state.page === "sources") renderSources();
  else if (state.page === "review") renderReview(filteredItems());
  else if (companyPages[state.page] && state.view === "directory") renderCompanies();
  else renderFeed(filteredItems());
}

function showDialog(label, body, control) {
  trigger = control;
  detail.innerHTML = `<div class="detail-header"><strong>${label}</strong>
    <button class="icon-btn" type="button" data-close aria-label="Close details" autofocus>${icon("close")}</button></div>${body}`;
  if (detail.open) detail.querySelector("[data-close]").focus();
  else detail.showModal();
}

function showItem(item, button) {
  const inspector = document.querySelector("#inspector");
  if (inspector) {
    state.selected = item.id;
    for (const control of content.querySelectorAll("[data-item]")) {
      control.setAttribute("aria-pressed", String(control.dataset.item === item.id));
    }
    inspector.innerHTML = renderInspector(item);
    if (!compact.matches) return;
  }
  dialogRecord = item.id;
  showDialog("Story inspector", renderInspector(item, "detail-title"), button);
}

function toggleReview(control) {
  const id = control.dataset.review;
  const item = itemMap.get(id);
  if (reviewed.has(id)) reviewed.delete(id);
  else reviewed.add(id);
  const saved = saveReview();
  const focusWasInDialog = detail.contains(control);
  const status = getReviewMessage(id, saved);
  if (state.page === "review") renderReview(filteredItems());
  if (document.querySelector("#inspector") && state.selected === id) {
    document.querySelector("#inspector").innerHTML = renderInspector(item);
  }
  if (focusWasInDialog) {
    detail.querySelector(".inspection-body").outerHTML = renderInspector(item, "detail-title");
    detail.querySelector(".review-message").textContent = status;
    detail.querySelector("[data-review]").focus();
  } else {
    content.querySelector(".review-message").textContent = status;
    content.querySelector("[data-review]").focus();
  }
}

function getReviewMessage(id, saved) {
  if (!saved) return "Review updated for this visit.";
  return reviewed.has(id) ? "Marked as reviewed." : "Marked as pending.";
}

function exportFeatures() {
  const csv = featureCsv(filteredItems(), reviewed);
  if (!csv) return;
  const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "SANKALAN_sample_features.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function renderPage(focus = false) {
  const previous = state;
  state = { ...currentRoute(), term: "", source: "", topic: "", kind: "", status: "", selected: undefined };
  if (detail.open) detail.close();
  document.title = `SANKALAN 2.0 | ${pages[state.page].name}`;
  renderNavigation();
  renderHeader();
  renderFilters();
  renderContent();
  if (focus && previous.page === state.page && previous.view !== state.view) {
    header.querySelector('[aria-current="page"]')?.focus();
  } else if (focus) {
    main.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }
}

window.addEventListener("hashchange", () => {
  if (location.hash !== "#main-content") renderPage(true);
});

document.querySelector(".skip-link").addEventListener("click", event => {
  event.preventDefault();
  main.focus();
});

document.addEventListener("keydown", event => {
  if (event.key !== "Escape" || !openMenu) return;
  const button = menuButton(openMenu);
  setMenu(undefined);
  button.focus();
});

document.addEventListener("pointerdown", event => {
  if (openMenu && !topbar.contains(event.target)) setMenu(undefined);
});

topbar.addEventListener("focusout", event => {
  if (openMenu && event.relatedTarget && !topbar.contains(event.relatedTarget)) setMenu(undefined);
});

topbar.addEventListener("click", event => {
  const button = event.target.closest("[data-menu]");
  if (button) {
    setMenu(openMenu === button.dataset.menu ? undefined : button.dataset.menu);
    return;
  }
  const section = event.target.closest("[data-menu-section]");
  if (section) {
    renderMenuSection(Number(section.dataset.menuSection));
    return;
  }
  const link = event.target.closest("a");
  if (!link || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  if (openMenu) setMenu(undefined);
  if (link.hash === location.hash) {
    renderPage(true);
  }
});

header.addEventListener("click", event => {
  if (event.target.closest("[data-export]")) exportFeatures();
});

filters.addEventListener("input", event => {
  if (event.target.id !== "search") return;
  state.term = event.target.value;
  renderContent();
});

filters.addEventListener("change", event => {
  const filter = event.target.dataset.filter;
  if (!filter) return;
  state[filter] = event.target.value;
  renderContent();
});

filters.addEventListener("click", event => {
  const button = event.target.closest("[data-chip]");
  if (!button) return;
  const group = button.dataset.chip;
  state[group] = button.dataset.value;
  for (const control of filters.querySelectorAll(`[data-chip="${group}"]`)) {
    control.setAttribute("aria-pressed", String(control === button));
  }
  renderContent();
});

content.addEventListener("click", event => {
  const item = event.target.closest("[data-item]");
  const company = event.target.closest("[data-company]");
  const review = event.target.closest("[data-review]");
  if (item) showItem(itemMap.get(item.dataset.item), item);
  else if (company) showCompany(companyMap.get(company.dataset.company), company);
  else if (review) toggleReview(review);
});

detail.addEventListener("click", event => {
  const related = event.target.closest("[data-related]");
  const review = event.target.closest("[data-review]");
  if (related) showItem(itemMap.get(related.dataset.related), trigger);
  else if (review) toggleReview(review);
  else if (event.target.closest("[data-close]") || event.target === detail) detail.close();
});

detail.addEventListener("close", () => {
  if (trigger?.isConnected) trigger.focus();
  else if (dialogRecord && state.page === "review") {
    (content.querySelector(`[data-item="${dialogRecord}"]`) || filters.querySelector("#search")).focus();
  }
  trigger = undefined;
  dialogRecord = undefined;
});

renderPage();
