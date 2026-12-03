// The legacy page is served byte for byte. Bind its existing news panels from the parent.
"use strict";
const frame = document.querySelector("#workspace");
async function request(path, options) {
  const response = await fetch(path, {cache: "no-store", ...options});
  if (!response.ok) throw new Error(response.status === 404 ? "This release has expired." : "The backend is unavailable. Try again shortly.");
  return response;
}
frame.addEventListener("load", () => {
  const win = frame.contentWindow;
  const doc = frame.contentDocument;
  if (!doc || !doc.querySelector("#main")) return;
  const main = doc.querySelector("#main");
  const dialog = doc.querySelector("#article");
  // crypto.randomUUID is secure-context-only; the LAN launcher serves HTTP.
  // getRandomValues is available there and still generates random UUID v4 IDs.
  if (!win.crypto.randomUUID) Object.defineProperty(win.crypto, "randomUUID", {
    configurable:true, value() {
      const bytes = win.crypto.getRandomValues(new Uint8Array(16));
      bytes[6] = (bytes[6] & 15) | 64;
      bytes[8] = (bytes[8] & 63) | 128;
      const hex = Array.from(bytes, x => x.toString(16).padStart(2, "0")).join("");
      return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
    }
  });
  let selectedDate = "", paneVersion = 0, dialogVersion = 0, questionVersion = 0, trigger;
  let companySymbol = "";
  const watchKey = "sankalan_watchlist_v1", layoutKey = "sankalan_dashboard_visibility_v1";
  const editableNav = {foreign:"Foreign", india:"India", banks:"Bank Nifty", nifty:"NIFTY", sensex:"SENSEX"};
  const marketKeys = {
    "Brent crude": "brent", "U.S. Treasury 1Y": "treasury1y",
    "U.S. Treasury 5Y": "treasury5y", "U.S. Treasury 10Y": "treasury10y", "USD/INR": "usdInr"
  };
  const editableQuotes = Object.keys(marketKeys);
  let undoLayout = null;
  let editingScope = "", heatHost;
  function readLocal(key, fallback) {
    try { return JSON.parse(win.localStorage.getItem(key)) ?? fallback; }
    catch { return fallback; }
  }
  function saveLocal(key, value) {
    try { win.localStorage.setItem(key, JSON.stringify(value)); return true; }
    catch { return false; }
  }
  function watchlist() {
    const rows = readLocal(watchKey, []);
    return Array.isArray(rows) ? rows.filter(row => row && typeof row.name === "string" &&
      typeof row.symbol === "string" && /^[A-Z0-9&._-]{1,35}$/.test(row.symbol)) : [];
  }
  function layout() {
    const values = readLocal(layoutKey, {});
    return values && typeof values === "object" && !Array.isArray(values) ? values : {};
  }
  function node(tag, text, className) {
    const element = doc.createElement(tag);
    if (text) element.textContent = text;
    if (className) element.className = className;
    return element;
  }
  function button(label, handler, className = "button") {
    const control = node("button", label, className);
    control.type = "button";
    control.addEventListener("click", handler);
    return control;
  }
  function applyLayout() {
    const settings = layout();
    for (const key of Object.keys(editableNav)) {
      const entry = doc.querySelector('#site-nav .nav-entry > a[href="#' + key + '"]')?.closest(".nav-entry");
      if (entry) entry.style.display = settings["nav:" + key] === false ? "none" : "";
    }
    main.querySelectorAll(".market-grid .quote").forEach(quote => {
      const key = quote.dataset.marketName || quote.querySelector("h2")?.textContent.trim();
      quote.style.display = settings["quote:" + key] === false ? "none" : "";
    });
    applyItemLayout(settings);
  }
  function applyItemLayout(settings) {
    const heat = main.querySelector("#heat-results");
    if (heat !== heatHost) {
      heatObserver.disconnect();
      heatHost = heat;
      if (heat) heatObserver.observe(heat, {childList:true});
    }
    const scope = win.location.hash;
    const directory = /^#(?:other\/sources|sources|review)$/.test(scope) ? main.querySelector(".source-list") : null;
    const targets = [];
    if (directory) {
      for (const link of directory.querySelectorAll(".source-strip a")) {
        targets.push({el:link, key:"source:" + link.href, name:link.textContent.trim(), place:"after"});
      }
    }
    if (heat) {
      const map = scope.split("/").slice(0, 3).join("/");
      for (const sector of heat.querySelectorAll(".heat-sector")) {
        const name = sector.querySelector("h3 > span")?.textContent.trim();
        if (name) targets.push({el:sector, key:"sector:" + map + ":" + name, name, place:"prepend"});
        let hiddenCompanies = false;
        for (const tile of sector.querySelectorAll(".heat-tile")) {
          const symbol = tile.querySelector("strong")?.textContent.trim();
          if (!symbol) continue;
          const key = "company:" + map + ":" + symbol;
          targets.push({el:tile, key, name:symbol, place:"after"});
          hiddenCompanies ||= settings[key] === false;
        }
        const aggregate = sector.querySelector(".sector-average");
        if (aggregate) aggregate.title = hiddenCompanies ? "Original sector average and count, including hidden companies"
          : "Simple average of displayed companies";
      }
    }
    const header = main.querySelector(".page-head");
    if (!header || (!heat && !directory)) return;
    let toggle = header.querySelector("[data-edit-visibility]");
    if (!toggle) {
      toggle = button("", () => {
        editingScope = editingScope === scope ? "" : scope;
        applyLayout();
      });
      toggle.dataset.editVisibility = "true";
      header.append(toggle);
    }
    const editing = editingScope === scope;
    toggle.textContent = editing ? "Done editing" : "Edit visibility";
    toggle.setAttribute("aria-pressed", String(editing));
    targets.forEach(({el, key, name, place}) => {
      const hidden = settings[key] === false;
      el.style.display = hidden && (place !== "prepend" || !editing) ? "none" : "";
      el.style.opacity = hidden && editing && place === "prepend" ? "0.68" : "";
      const sibling = place === "prepend" ? el.firstElementChild : el.nextElementSibling;
      const existing = sibling?.dataset.layoutItem === key ? sibling : null;
      if (!editing) { existing?.remove(); return; }
      if (existing) {
        existing.textContent = (hidden ? "Restore " : "Hide ") + name;
        return;
      }
      const option = button((hidden ? "Restore " : "Hide ") + name, () => {
        const previous = layout();
        if (!saveLocal(layoutKey, {...previous, [key]:previous[key] === false})) return;
        undoLayout = previous;
        applyLayout();
      });
      option.dataset.layoutItem = key;
      if (place === "prepend") el.prepend(option);
      else el.after(option);
    });
  }
  const heatObserver = new MutationObserver(() => applyLayout());
  function customization(container) {
    const status = node("p", "", "muted");
    status.setAttribute("role", "status");
    const controls = node("div", "", "source-strip");
    const choices = node("div", "", "source-list");
    function renderChoices() {
      const settings = layout();
      choices.replaceChildren();
      for (const [group, pairs] of [
        ["Navigation", Object.entries(editableNav).map(([key, name]) => ["nav:" + key, name])],
        ["Home widgets", editableQuotes.map(name => ["quote:" + name, name])]
      ]) {
        const section = node("section");
        section.append(node("h3", group));
        for (const [key, name] of pairs) {
          const row = node("p");
          const visible = settings[key] !== false;
          const control = button((visible ? "Hide " : "Restore ") + name, () => {
            const previous = layout();
            if (!saveLocal(layoutKey, {...previous, [key]:!visible})) {
              status.textContent = "This browser could not save the display settings."; return;
            }
            undoLayout = previous;
            applyLayout(); renderChoices();
            status.textContent = name + (visible ? " hidden." : " restored.");
            choices.querySelector('[data-layout-key="' + CSS.escape(key) + '"]')?.focus();
          });
          control.dataset.layoutKey = key;
          row.append(control);
          section.append(row);
        }
        choices.append(section);
      }
      undo.disabled = undoLayout === null;
    }
    const undo = button("Undo last change", () => {
      if (undoLayout === null) return;
      if (!saveLocal(layoutKey, undoLayout)) {
        status.textContent = "This browser could not restore the display settings."; return;
      }
      undoLayout = null; applyLayout(); renderChoices(); status.textContent = "Last change undone.";
    });
    const restore = button("Restore all", () => {
      const previous = layout();
      if (!saveLocal(layoutKey, {})) {
        status.textContent = "This browser could not restore the display settings."; return;
      }
      undoLayout = previous; applyLayout(); renderChoices(); status.textContent = "All display settings restored.";
    });
    controls.append(undo, restore);
    container.append(node("p", "Hide or restore display items without deleting data. Changes apply only in this browser.", "muted"),
      controls, status, choices);
    renderChoices();
  }
  function showWatchlist(container, focusedSymbol = "") {
    container.replaceChildren(node("p", "Add companies from their directory details. This list is stored in this browser.", "muted"));
    const list = node("ul", "", "company-list");
    list.setAttribute("aria-label", "Saved companies");
    const rows = watchlist();
    if (!rows.length) container.append(node("p", "No companies in your watchlist.", "empty"));
    for (const row of rows) {
      const li = node("li");
      const open = button(row.name + " (" + row.symbol + ")", () => {
        trigger = open;
        companySymbol = row.symbol;
        const inner = node("div", "", "dialog-inner");
        const title = node("h2", row.name);
        title.id = "article-title";
        const close = button("×", () => {}, "button dialog-close");
        close.setAttribute("aria-label", "Close details");
        const heading = node("h3", "Recent articles and disclosures");
        inner.append(close, title, heading);
        dialog.replaceChildren(inner);
        dialog.showModal();
        close.focus();
        companyReleases(row.symbol);
      });
      const remove = button("Remove " + row.symbol, () => {
        if (!saveLocal(watchKey, watchlist().filter(entry => entry.symbol !== row.symbol))) {
          status.textContent = "This browser could not update the watchlist."; return;
        }
        showWatchlist(container, row.symbol);
      });
      li.append(open, remove);
      list.append(li);
    }
    const status = node("p", focusedSymbol ? focusedSymbol + " removed." : "", "muted");
    status.setAttribute("role", "status");
    container.append(list, status);
    if (focusedSymbol) (list.querySelector("button") || main).focus();
  }
  function extraRoutes() {
    const active = {"#other/watchlist":"Watchlist", "#other/customize":"Customize"}[win.location.hash];
    for (const parent of doc.querySelectorAll("#submenu-other, .section-tabs[aria-label='Other sections']")) {
      for (const [href, label] of [["#other/watchlist","Watchlist"], ["#other/customize","Customize"]]) {
        if (parent.querySelector('a[href="' + href + '"]')) continue;
        const a = node("a", label);
        a.href = href;
        if (active === label) a.setAttribute("aria-current", "location");
        if (parent.tagName === "UL") { const li = node("li"); li.append(a); parent.append(li); }
        else parent.append(a);
      }
      if (active) parent.querySelector('[aria-current="location"]:not([href="' + win.location.hash + '"])')?.removeAttribute("aria-current");
    }
    const lookupHref = "#nifty/companies";
    for (const parent of doc.querySelectorAll("#submenu-nifty, .section-tabs[aria-label='NIFTY sections']")) {
      if (!parent.querySelector('a[href="' + lookupHref + '"]')) {
        const a = node("a", "Company lookup");
        a.href = lookupHref;
        if (parent.tagName === "UL") { const li = node("li"); li.append(a); parent.append(li); }
        else parent.append(a);
      }
      if (win.location.hash.toLowerCase() === lookupHref) {
        parent.querySelector('[aria-current="location"]')?.removeAttribute("aria-current");
        parent.querySelector('a[href="' + lookupHref + '"]').setAttribute("aria-current", "location");
      }
    }
    if (win.location.hash.toLowerCase() === lookupHref) {
      const lookupLabel = main.querySelector(".directory-top > div > h2");
      if (lookupLabel) lookupLabel.textContent = "Company lookup";
      main.querySelector("#company-count")?.remove();
    }
    if (active && !main.querySelector("[data-extra-screen]")) {
      const title = main.querySelector(".page-head"), visibleNav = main.querySelector(".section-tabs");
      const panel = node("section");
      panel.dataset.extraScreen = active;
      const content = node("div");
      panel.append(node("h2", active, "subhead"), content);
      if (active === "Watchlist") showWatchlist(content);
      else customization(content);
      main.replaceChildren(...[title, visibleNav, panel].filter(Boolean));
    }
    applyLayout();
  }
  function setWatchControl(symbol, name) {
    const label = () => watchlist().some(row => row.symbol === symbol)
      ? "Remove from watchlist" : "Add to watchlist";
    const status = node("span", "", "muted");
    status.setAttribute("role", "status");
    const toggle = button(label(), () => {
      const rows = watchlist();
      const saved = rows.some(row => row.symbol === symbol);
      const next = saved ? rows.filter(row => row.symbol !== symbol) : [...rows, {symbol, name}];
      if (!saveLocal(watchKey, next)) {
        status.textContent = "This browser could not update the watchlist."; return;
      }
      toggle.textContent = label();
      status.textContent = saved ? "Removed from this browser’s watchlist." : "Saved to this browser’s watchlist.";
    });
    const holder = node("div", "", "source-strip");
    holder.append(toggle, status);
    dialog.querySelector(".dialog-inner > h3")?.before(holder);
  }
  const formatMarket = new Intl.NumberFormat("en-IN", {maximumFractionDigits:4});
  const brentLinks = [
    {name:"TradingView", url:"https://www.tradingview.com/symbols/ICEEUR-BRN1%21/"},
    {name:"ICE Futures Europe", url:"https://www.ice.com/products/219/Brent-Crude-Futures/data"}
  ];
  function renderBrentFutures(quote, observed) {
    const output = quote.querySelector(".quote-value");
    const oldLink = quote.querySelector("a.observation");
    const chartHeader = quote.querySelector("h2");
    const blurb = quote.querySelector("p");
    if (chartHeader) chartHeader.textContent = "Brent crude futures";
    if (output) {
      output.textContent = "—";
      output.setAttribute("aria-label", "Futures price unavailable in SANKALAN");
    }
    if (blurb) blurb.textContent = "Quote unavailable in SANKALAN. View the contract at its source.";
    oldLink?.remove();
    let links = quote.querySelector("[data-brent-sources]");
    if (!links) {
      links = node("div", "", "source-strip");
      links.dataset.brentSources = "true";
      quote.append(links);
    }
    // Only use the verified vendor destinations and never an alternative spot/CFD URL.
    const sources = Array.isArray(observed?.sourceLinks) ? observed.sourceLinks : [];
    for (const vendor of brentLinks) {
      if ([...links.children].some(a => a.textContent === vendor.name)) continue;
      const link = node("a", vendor.name);
      const reported = sources.find(s => s?.url === vendor.url);
      link.href = reported?.url || vendor.url; link.target = "_blank"; link.rel = "noopener noreferrer";
      links.append(link);
    }
  }
  function marketWidgets() {
    const header = main.querySelector(".board-heading");
    const grid = main.querySelector(".market-grid");
    const status = main.querySelector(".board-status");
    if (!header || !grid || !status || header.querySelector("[data-market-refresh]")) return;
    let sequence = 0;
    const spot = main.querySelector("#brent-trend");
    if (spot) {
      const labelSpot = () => {
        const title = spot.querySelector("h3");
        if (title && title.textContent !== "Saved Brent spot history") title.textContent = "Saved Brent spot history";
      };
      labelSpot();
      new MutationObserver(labelSpot).observe(spot, {childList:true, subtree:true});
    }
    function render(observed) {
      let available = 0;
      for (const quote of grid.querySelectorAll(".quote")) {
        quote.dataset.marketName ||= quote.querySelector("h2")?.textContent.trim() || "";
        const key = marketKeys[quote.dataset.marketName];
        const data = Object.hasOwn(observed, key) ? observed[key] : null;
        if (key === "brent") { renderBrentFutures(quote, data); continue; }
        const output = quote.querySelector(".quote-value");
        const reference = quote.querySelector(".observation");
        if (!output || !reference) continue;
        const usable = Number.isFinite(data?.value) && /^\d{4}-\d{2}-\d{2}$/.test(data.observationDate);
        let url;
        try { if (typeof data?.sourceUrl === "string") url = new URL(data.sourceUrl); } catch {}
        const linked = url?.protocol === "https:" && !url.username && !url.password;
        if (linked) reference.href = url.href;
        else reference.removeAttribute("href");
        if (linked && typeof data.sourceLabel === "string" && data.sourceLabel.trim()) reference.title = data.sourceLabel.trim();
        else reference.removeAttribute("title");
        output.textContent = usable ? ({"USD/barrel":"$", "INR/USD":"₹"}[data.unit] || "") +
          formatMarket.format(data.value) + (data.unit === "%" ? "%" : "") : "—";
        reference.textContent = usable ? data.observationDate + (data.status === "stale" ? " · Stale" : "") : "No verified observation";
        if (usable) available++;
      }
      return available;
    }
    async function refresh(manual) {
      const token = ++sequence;
      refreshButton.disabled = true;
      status.textContent = "Checking published observations…";
      try {
        // The service may be filling an empty cache in the background.
        for (let attempt = 0; attempt < 3; attempt++) {
          const {observed = {}} = await (await request("/api/quotes")).json();
          if (!grid.isConnected || token !== sequence) return;
          const count = render(observed);
          const requested = grid.querySelectorAll('.quote:not([data-market-name="Brent crude"])').length;
          if (count === requested || attempt === 2) {
            status.textContent = count ? "Latest available published reference observations. Dates are shown on each card."
              : "Published observations are currently unavailable.";
            return;
          }
          await new Promise(resolve => window.setTimeout(resolve, manual ? 900 : 1500));
          if (!grid.isConnected || token !== sequence) return;
        }
      } catch {
        if (grid.isConnected && token === sequence) status.textContent = "Could not refresh published observations.";
      } finally {
        if (token === sequence) refreshButton.disabled = false;
      }
    }
    const refreshButton = button("Refresh observations", () => refresh(true));
    refreshButton.dataset.marketRefresh = "true";
    header.append(refreshButton);
    render({});
    refresh(false);
  }
  const today = () => {
    const parts = Object.fromEntries(new Intl.DateTimeFormat("en-GB", {
      timeZone:"Asia/Kolkata", year:"numeric", month:"2-digit", day:"2-digit"
    }).formatToParts(new Date()).map(x => [x.type, x.value]));
    return [parts.year, parts.month, parts.day].join("-");
  };
  let lastDay = today();

  function currentSection() {
    const [page, section] = win.location.hash.slice(1).toLowerCase().split("/");
    if (page === "foreign") return ["us","world"].includes(section) ? section : "foreign";
    if (page === "news") return "us";
    if (["nifty", "sensex", "banks"].includes(page)) return page;
    return ["rbi","channels"].includes(section) ? section : "government";
  }
  const niftyRoutes = {
    index:["nifty50", "NIFTY 50"],
    large:["large", "Large Cap"],
    mid:["mid", "Mid Cap"],
    small:["small", "Small Cap"],
    news:["nifty50", "NIFTY news"],
    filings:["nifty50", "NIFTY news"]
  };
  function niftyView() {
    const [page, section = "index"] = win.location.hash.slice(1).toLowerCase().split("/");
    return page === "nifty" && Object.hasOwn(niftyRoutes, section) ? niftyRoutes[section] : null;
  }
  function mountNiftyFeed() {
    const view = niftyView();
    if (!view || main.querySelector("[data-nifty-feed]")) return false;
    const [scope, title] = view;
    const heading = main.querySelector(".page-head");
    const nav = main.querySelector(".section-tabs");
    if (!heading || !nav) return false;
    const subtitle = heading.querySelector("p");
    if (subtitle) subtitle.textContent = "Extracted market news from verified sources.";
    const wrap = node("section");
    wrap.dataset.niftyFeed = scope;
    const intro = node("div", "", "feed-heading");
    intro.append(node("h2", title));
    const toolbar = node("div", "", "story-toolbar");
    const dateLabel = node("label", "Publication date ");
    const dateField = node("input");
    dateField.id = "feed-date";
    dateField.type = "date";
    dateField.max = today();
    dateField.value = selectedDate;
    dateLabel.append(dateField);
    const choices = node("div", "", "session-tabs");
    choices.setAttribute("role", "group");
    choices.setAttribute("aria-label", "Market session");
    for (const [period, label, hours] of [
      ["", "All sessions", "All publication times"],
      ["day", "Market hours", "9:00 AM to 4:00 PM IST"],
      ["overnight", "Overnight", "After 4:00 PM to next day 9:00 AM IST"]
    ]) {
      const control = button(label, () => {
        for (const option of choices.children) option.setAttribute("aria-pressed", String(option === control));
        updatePane();
      }, "");
      control.dataset.feedPeriod = period;
      control.title = hours;
      control.setAttribute("aria-pressed", String(!period));
      choices.append(control);
    }
    toolbar.append(dateLabel, choices, node("span", "IST", "time-zone"));
    const panel = node("div");
    panel.id = "feed-results";
    panel.setAttribute("aria-live", "polite");
    wrap.append(intro, toolbar, panel);
    main.replaceChildren(heading, nav, wrap);
    return true;
  }

  function configureSessions() {
    // Retain the original page's internal click tokens so its focus handling
    // and standalone snapshot do not need to be changed.
    const day = main.querySelector('[data-session="present"]');
    const overnight = main.querySelector('[data-session="pre"]');
    const obsolete = main.querySelector('[data-session="post"]');
    if (!day || !overnight) return;
    day.textContent = "Market hours";
    day.title = "9:00 AM to 4:00 PM IST";
    overnight.textContent = "Overnight";
    overnight.title = "After 4:00 PM to next day 9:00 AM IST";
    obsolete?.remove();
    if (day.nextElementSibling !== overnight) day.after(overnight);
  }

  async function updatePane(background = false) {
    const panel = doc.querySelector("#feed-results");
    const token = ++paneVersion;
    if (!panel) return;
    const dateControl = doc.querySelector("#feed-date");
    if (!dateControl) return;
    if (!background) configureSessions();
    const selectedSession = main.querySelector('[data-session][aria-pressed="true"]')?.dataset.session || "";
    const scopedTime = main.querySelector('[data-feed-period][aria-pressed="true"]')?.dataset.feedPeriod;
    const period = scopedTime ?? ({present:"day", pre:"overnight", post:"overnight"}[selectedSession] || "");
    const params = new URLSearchParams({section:currentSection(), period});
    const scoped = niftyView();
    if (scoped) params.set("scope", scoped[0]);
    if (selectedDate) params.set("day", selectedDate);
    if (!background) panel.textContent = "Reading stored releases…";
    try {
      const data = await (await request("/ui/feed?" + params)).json();
      if (token !== paneVersion || !panel.isConnected) return;
      if (typeof data.day === "string") dateControl.value = data.day;
      const html = typeof data.html === "string" ? data.html : "";
      // The server escapes every source field before producing these fragments.
      if (panel.dataset.rendered !== html || !background || !panel.firstElementChild) {
        const focused = panel.contains(doc.activeElement) ? doc.activeElement : null;
        const oldTrigger = panel.contains(trigger) ? trigger : null;
        if (html) panel.innerHTML = html;
        else panel.replaceChildren(node("p", "No results found", "empty"));
        panel.dataset.rendered = html;
        const correspondingButton = old => old?.dataset.newsId && Array.from(panel.querySelectorAll("[data-news-id]"))
          .find(x => x.dataset.newsId === old.dataset.newsId && x.className === old.className);
        if (focused) (correspondingButton(focused) || main).focus({preventScroll:true});
        if (oldTrigger) trigger = correspondingButton(oldTrigger) || main;
      }
    } catch (err) {
      if (token === paneVersion && panel.isConnected && (!background || !panel.dataset.rendered)) {
        delete panel.dataset.rendered;
        panel.textContent = err.message;
      }
    }
  }

  async function answer(form, question) {
    const area = dialog.querySelector("[data-answer]");
    if (!area) return;
    const token = ++questionVersion;
    area.textContent = "Reading the cited releases…";
    try {
      const result = await (await request("/api/news/" + form.dataset.newsChat + "/ask", {
        method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({question})
      })).json();
      if (!area.isConnected || token !== questionVersion) return;
      area.replaceChildren();
      const label = doc.createElement("p");
      label.textContent = result.message || result.mode;
      area.append(label);
      for (const part of result.parts) {
        const p = doc.createElement("p");
        const a = doc.createElement("a");
        a.href = part.url; a.target = "_blank"; a.rel = "noopener noreferrer";
        a.textContent = part.publisher;
        p.append(part.text + " ", a); area.append(p);
      }
    } catch (err) { if (area.isConnected && token === questionVersion) area.textContent = err.message; }
  }

  async function openStory(button) {
    const token = ++dialogVersion;
    companySymbol = "";
    if (!dialog.open) { trigger = button; dialog.showModal(); }
    const close = doc.createElement("button");
    close.type = "button"; close.className = "button dialog-close"; close.textContent = "Close";
    dialog.replaceChildren(close, doc.createTextNode(" Reading release…"));
    try {
      const html = await (await request("/ui/story/" + encodeURIComponent(button.dataset.newsId))).text();
      if (!dialog.open || token !== dialogVersion) return;
      dialog.innerHTML = html;
      dialog.querySelector(".dialog-close")?.focus();
      const form = dialog.querySelector("[data-news-chat]");
      if (form) await answer(form, "Summarize what changed.");
    } catch (err) { if (dialog.open && token === dialogVersion) dialog.replaceChildren(close, doc.createTextNode(err.message)); }
  }

  async function companyReleases(symbol) {
    const heading = dialog.querySelector(".dialog-inner > h3");
    if (!heading) return;
    while (heading.nextElementSibling) heading.nextElementSibling.remove();
    const body = doc.createElement("div");
    heading.after(body); body.textContent = "Reading stored releases…";
    try {
      const data = await (await request("/ui/feed?symbol=" + encodeURIComponent(symbol))).json();
      if (body.isConnected && companySymbol === symbol) body.innerHTML = data.html;
    } catch (err) { if (body.isConnected) body.textContent = err.message; }
  }

  // The built-in navigation replaces the direct children of #main. Its clock
  // and our feed rendering change descendants, so neither triggers a render loop.
  function updateView() {
    extraRoutes();
    marketWidgets();
    if (mountNiftyFeed()) return; // The child-list observer will refresh the mounted feed.
    updatePane();
  }
  new MutationObserver(updateView).observe(main, {childList:true});
  main.addEventListener("change", e => {
    if (e.target.id === "feed-date") {
      if (e.target.closest("[data-nifty-feed]")) {
        // The preserved offline page would otherwise replace this scoped view on change.
        e.stopPropagation();
        if (e.target.validity.valid) {
          selectedDate = e.target.value;
          updatePane();
        }
        return;
      }
      selectedDate = e.target.validity.valid ? e.target.value : selectedDate;
      // The standalone dashboard does not re-render when the date is cleared.
      if (!selectedDate) updatePane();
    }
  }, true);
  doc.addEventListener("click", e => {
    const landing = e.target.closest("#site-nav .nav-entry > a");
    if (landing && /^#(nifty|sensex|banks)$/.test(landing.hash) && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey) {
      e.preventDefault();
      win.location.hash = landing.hash + "/news";
      return;
    }
    const article = e.target.closest("[data-news-id]");
    if (article) { e.preventDefault(); openStory(article); return; }
    const company = e.target.closest("[data-company]");
    if (company && dialog.open) {
      companySymbol = company.dataset.company;
      trigger = company;
      setWatchControl(companySymbol, company.querySelector("strong")?.textContent.trim() || companySymbol);
      companyReleases(companySymbol);
    }
  });
  dialog.addEventListener("submit", e => {
    if (!e.target.matches("[data-news-chat]")) return;
    e.preventDefault();
    const question = e.target.elements.question.value.trim();
    if (question) answer(e.target, question);
  });
  dialog.addEventListener("close", () => {
    ++dialogVersion; ++questionVersion; companySymbol = "";
    if (trigger?.isConnected) trigger.focus();
  });
  win.addEventListener("hashchange", () => {
    if (location.hash !== win.location.hash) history.replaceState(null, "", location.pathname + location.search + win.location.hash);
  });
  const outerHashChanged = () => {
    if (location.hash !== win.location.hash) win.location.replace("/Sankalan.html" + location.hash);
  };
  window.addEventListener("hashchange", outerHashChanged);
  win.addEventListener("pagehide", () => window.removeEventListener("hashchange", outerHashChanged), {once:true});
  function poll() {
    if (doc.hidden) return;
    if (today() !== lastDay) {
      lastDay = today();
      if (dialog.open) dialog.close();
      updatePane();
    } else updatePane(true);
    if (dialog.open && companySymbol) companyReleases(companySymbol);
  }
  win.setInterval(poll, 30000);
  doc.addEventListener("visibilitychange", poll);
  updateView();
});
frame.src = "/Sankalan.html" + location.hash;
