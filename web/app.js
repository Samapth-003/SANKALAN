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
  let selectedDate = "", paneVersion = 0, dialogVersion = 0, questionVersion = 0, trigger;
  let companySymbol = "";
  const today = () => new Intl.DateTimeFormat("en-CA", {timeZone:"Asia/Kolkata", year:"numeric", month:"2-digit", day:"2-digit"}).format(new Date());
  let lastDay = today();

  function currentSection() {
    const [page, section] = win.location.hash.slice(1).toLowerCase().split("/");
    if (page === "foreign") return ["us","world"].includes(section) ? section : "foreign";
    if (page === "news") return "us";
    if (["nifty", "sensex", "banks"].includes(page)) return page;
    return ["rbi","channels"].includes(section) ? section : "government";
  }

  async function updatePane(background = false) {
    const panel = doc.querySelector("#feed-results");
    const token = ++paneVersion;
    if (!panel) return;
    const dateControl = doc.querySelector("#feed-date");
    const period = main.querySelector('[data-session][aria-pressed="true"]')?.dataset.session || "";
    const params = new URLSearchParams({section:currentSection(), period});
    if (selectedDate) params.set("day", selectedDate);
    if (!background) panel.textContent = "Reading stored releases…";
    try {
      const data = await (await request("/ui/feed?" + params)).json();
      if (token !== paneVersion || !panel.isConnected) return;
      dateControl.value = data.day;
      // The server escapes every source field before producing these fragments.
      if (panel.dataset.rendered !== data.html || !background) {
        const focused = panel.contains(doc.activeElement) ? doc.activeElement : null;
        panel.innerHTML = data.html;
        panel.dataset.rendered = data.html;
        if (focused?.dataset.newsId) {
          const candidates = panel.querySelectorAll("[data-news-id]");
          Array.from(candidates).find(x => x.dataset.newsId === focused.dataset.newsId && x.className === focused.className)?.focus({preventScroll:true});
        }
      }
    } catch (err) {
      if (token === paneVersion) panel.textContent = err.message;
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
      const html = await (await request("/ui/story/" + button.dataset.newsId)).text();
      if (!dialog.open || token !== dialogVersion) return;
      dialog.innerHTML = html;
      dialog.querySelector(".dialog-close").focus();
      await answer(dialog.querySelector("form"), "Summarize what changed.");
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
  new MutationObserver(() => updatePane()).observe(main, {childList:true});
  main.addEventListener("change", e => {
    if (e.target.id === "feed-date") selectedDate = e.target.value;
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
  window.addEventListener("hashchange", () => {
    if (location.hash !== win.location.hash) win.location.replace("/Sankalan.html" + location.hash);
  });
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
  updatePane();
});
frame.src = "/Sankalan.html" + location.hash;
