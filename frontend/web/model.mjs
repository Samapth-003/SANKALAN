const ist = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23"
});

export const sessions = [
  ["pre", "Pre-market", "Before 8:30 AM"],
  ["present", "Present market", "8:30 AM to 3:30 PM"],
  ["post", "Post-market", "After 3:30 PM"]
];

export function inIndia(instant = new Date()) {
  const date = new Date(instant);
  if (!Number.isFinite(+date)) return null;
  const p = Object.fromEntries(ist.formatToParts(date).map(({ type, value }) => [type, value]));
  return {
    day: p.year + "-" + p.month + "-" + p.day,
    time: p.hour + ":" + p.minute + ":" + p.second,
    session: p.hour + p.minute < "0830" ? "pre" : p.hour + p.minute + p.second <= "153000" ? "present" : "post"
  };
}

export const dateIsValid = date => typeof date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(date)
  && Number.isFinite(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date;

export function paise(value) {
  const amount = String(value).trim();
  if (!/^[+-]?\d{1,10}(?:\.\d{1,2})?$/.test(amount)) return null;
  return Math.round(Number(amount) * 100);
}

export function ledgerSummary(rows) {
  return rows.reduce((totals, row) => {
    totals.net += row.amount;
    if (row.amount > 0) totals.profit += row.amount;
    if (row.amount < 0) totals.loss += row.amount;
    return totals;
  }, { net: 0, profit: 0, loss: 0 });
}

function storyUrl(raw) {
  const link = new URL(raw);
  link.hash = "";
  for (const key of [...link.searchParams.keys()]) {
    if (key.startsWith("utm_") || key === "cmpid") link.searchParams.delete(key);
  }
  return link.href.replace(/\/$/, "");
}

export function combineArticles(records) {
  const stories = new Map();
  for (const record of records) {
    if (!record.url || !record.title) continue;
    const day = record.publishedAt ? inIndia(record.publishedAt)?.day : record.dateOnly ?? "";
    const filing = record.group === "filings" && record.symbols.length === 1;
    const key = filing
      ? "filing:" + day + ":" + record.symbols[0] + ":" + record.title.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim()
      : storyUrl(record.url);
    const prior = stories.get(key);
    const links = [...(prior?.links ?? []), ...(record.links ?? [{ name: record.source, url: record.url }])];
    const first = !prior || (record.publishedAt && (!prior.publishedAt || record.publishedAt < prior.publishedAt)) ? record : prior;
    stories.set(key, { ...first, links: [...new Map(links.map(link => [link.url, link])).values()] });
  }
  return [...stories.values()].sort((left, right) =>
    (right.publishedAt ?? right.dateOnly ?? "").localeCompare(left.publishedAt ?? left.dateOnly ?? ""));
}

export function dayArticles(rows, date, session) {
  return rows.filter(item => {
    const stamp = item.publishedAt && inIndia(item.publishedAt);
    return (stamp?.day ?? item.dateOnly) === date && (!session || stamp?.session === session);
  });
}
