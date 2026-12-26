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

// Weekdays on which NSE and BSE stay shut. Add the next year's list when NSE publishes it in December,
// here and in tarka/config/settings.json (a test compares the two).
export const holidays = ["2026-12-25", "2027-01-26", "2027-03-10", "2027-03-22", "2027-03-26", "2027-04-14",
  "2027-04-15", "2027-04-19", "2027-05-17", "2027-06-16", "2027-10-29"];

// From the last close (3:30 PM) to the next opening (9:15 AM). Today's opening counts until today's close.
export function openingWindow(now = new Date()) {
  const shift = (day, by) => new Date(Date.parse(day) + by * 86_400_000).toISOString().slice(0, 10);
  const trades = day => ![0, 6].includes(new Date(day).getUTCDay()) && !holidays.includes(day);
  const { day: today, time } = inIndia(now);
  let day = time < "15:30:00" ? today : shift(today, 1);
  while (!trades(day)) day = shift(day, 1);
  let closed = shift(day, -1);
  while (!trades(closed)) closed = shift(closed, -1);
  return { day, closed, from: Date.parse(closed + "T15:30:00+05:30"), to: Date.parse(day + "T09:15:00+05:30") };
}

// The stories since the last close that TARKA rates Matters, the largest typical move first.
export function morningStories(rows, { from, to }, most = 5) {
  const inWindow = rows.filter(item => {
    // Of a story with a date only, SANKALAN knows when it first found it.
    const at = Date.parse(item.publishedAt ?? (item.dateOnly ? item.collectedAt : undefined));
    return at > from && at <= to && !(item.dateOnly < inIndia(from).day);
  });
  const points = item => (/ NIFTY /.test(item.tarkaSize) ? 1e6 : 0) + (parseFloat(item.tarkaSize?.replace(/[^\d.]/g, "")) || 0);
  const matter = inWindow.filter(item => item.tarkaVerdict === "Matters").sort((a, b) => points(b) - points(a));
  return { stories: matter.slice(0, most), more: Math.max(0, matter.length - most),
    watch: inWindow.filter(item => item.tarkaVerdict === "Watch").length };
}

export const dateIsValid = date => typeof date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(date)
  && Number.isFinite(Date.parse(date)) && new Date(date).toISOString().slice(0, 10) === date;

export function paise(value) {
  const amount = String(value).trim();
  if (!/^[+-]?\d{1,10}(?:\.\d{1,2})?$/.test(amount)) return null;
  return Math.round(Number(amount) * 100) + 0; // never negative zero
}

// crypto.randomUUID exists only on HTTPS and localhost. A phone on the home network uses plain HTTP.
export function entryId(source = globalThis.crypto) {
  if (source.randomUUID) return source.randomUUID();
  const bytes = source.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  const hex = Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}

export function ledgerSummary(rows) {
  return rows.reduce((totals, row) => {
    totals.net += row.amount;
    if (row.amount > 0) totals.profit += row.amount;
    if (row.amount < 0) totals.loss += row.amount;
    return totals;
  }, { net: 0, profit: 0, loss: 0 });
}

const feedEntities = {
  amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ",
  lsquo: "‘", rsquo: "’", ldquo: "“", rdquo: "”", ndash: "–", mdash: "—",
  hellip: "…", bull: "•", middot: "·", copy: "©", reg: "®", trade: "™",
  minus: "−", times: "×", deg: "°", euro: "€", pound: "£", yen: "¥"
};

export function decodeFeedEntities(value) {
  return value.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (match, entity) => {
    if (Object.hasOwn(feedEntities, entity)) return feedEntities[entity];
    if (entity[0] !== "#") return match;
    const point = entity[1].toLowerCase() === "x" ? parseInt(entity.slice(2), 16) : Number(entity.slice(1));
    return point > 0 && point <= 0x10ffff ? String.fromCodePoint(point) : match;
  });
}

export function feedText(value) {
  const markup = /<!--[\s\S]*?-->|<\/?[a-z][\w:-]*(?=[\s/>])(?:[^"'<>]|"[^"]*"|'[^']*')*>/gi;
  const strip = text => text.replace(markup, " ");
  const unwrapped = value.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1");
  return decodeFeedEntities(strip(decodeFeedEntities(strip(unwrapped)))).replace(/\s+/g, " ").trim();
}

function articleSummary(item) {
  const summary = feedText(item.summary ?? "");
  // Older RBI summaries can contain fragments of attributes whose opening tags were discarded.
  return item.source === "RBI" && /["']>/.test(summary) ? "" : summary;
}

function storyUrl(raw) {
  const link = new URL(raw);
  link.hash = "";
  for (const key of [...link.searchParams.keys()]) {
    if (key.startsWith("utm_") || key === "cmpid") link.searchParams.delete(key);
  }
  return link.href.replace(/\/$/, "");
}

function normalizePublication(record) {
  if (record.timeLabel === "Updated") {
    return { ...record, publishedAt: undefined, updatedAt: record.updatedAt || record.publishedAt, timeLabel: undefined };
  }
  // An earlier NSE collector saved the exchange receipt as publication.
  if (record.group === "filings" && record.source === "NSE" && record.publishedAt && !record.publicationRaw) {
    return { ...record, receivedAt: record.publishedAt, publishedAt: undefined };
  }
  return record;
}

function mergePublicationLinks(prior, record) {
  const primary = {
    name: record.source, url: record.url, publisher: record.publisher,
    publishedAt: record.publishedAt, publicationRaw: record.publicationRaw,
    publicationPrecision: record.publicationPrecision, timeLabel: record.timeLabel
  };
  const links = new Map();
  for (const link of [...(prior?.links ?? []), ...(record.links ?? []), primary]) {
    const key = (link.name ?? "") + ":" + storyUrl(link.url);
    if (!links.has(key) || link.publishedAt) links.set(key, link);
  }
  return [...links.values()];
}

const isObject = value => value !== null && typeof value === "object" && !Array.isArray(value);
const isUrl = value => {
  try { return typeof value === "string" && /^https?:$/.test(new URL(value).protocol); }
  catch { return false; }
};
const textFields = ["title", "url", "summary", "source", "group", "publisher", "publishedAt", "updatedAt", "receivedAt",
  "collectedAt", "dateOnly", "publicationRaw", "publicationZone", "publicationPrecision", "timeLabel", "checks", "pramaan", "tarka", "tarkaVerdict", "tarkaSize"];

// Browser storage can hold data from an older version or a half-finished write. Keep what is readable.
export function savedArticles(rows) {
  if (!Array.isArray(rows)) return [];
  const strings = value => Array.isArray(value) ? value.filter(entry => typeof entry === "string") : [];
  return rows.filter(row => isObject(row) && typeof row.title === "string" && isUrl(row.url)).map(row => ({
    ...Object.fromEntries(textFields.filter(key => typeof row[key] === "string").map(key => [key, row[key]])),
    symbols: strings(row.symbols), indexes: strings(row.indexes),
    links: Array.isArray(row.links) ? row.links.filter(link => isObject(link) && isUrl(link.url)) : []
  }));
}

export function savedQuotes(rows) {
  return isObject(rows) ? Object.fromEntries(Object.entries(rows).filter(([, quote]) =>
    isObject(quote) && Number.isFinite(quote.value) && dateIsValid(quote.date))) : {};
}

export function savedTrends(data) {
  const points = rows => Array.isArray(rows)
    ? rows.filter(point => isObject(point) && Number.isFinite(point.value) && dateIsValid(point.date)) : [];
  return isObject(data) && isObject(data.treasury)
    ? { brent: points(data.brent), treasury: Object.fromEntries([1, 2, 3].map(term => [term, points(data.treasury[term])])) } : null;
}

export function savedHeatmap(snapshot) {
  return isObject(snapshot) && dateIsValid(snapshot.date) && Array.isArray(snapshot.companies)
    && snapshot.companies.length && snapshot.companies.every(row => isObject(row)
      && ["symbol", "name", "sector"].every(key => typeof row[key] === "string")) ? snapshot : null;
}

export function combineArticles(records) {
  const stories = new Map();
  const urlKeys = new Map();
  for (const raw of records) {
    if (!raw.url || !raw.title) continue;
    const record = { ...normalizePublication(raw), summary: articleSummary(raw) };
    const reference = record.publishedAt || record.receivedAt;
    const day = reference ? inIndia(reference)?.day : record.dateOnly;
    const filing = record.group === "filings" && record.symbols.length === 1;
    const url = storyUrl(record.url);
    const key = urlKeys.get(url) ?? (filing && day
      ? "filing:" + day + ":" + record.symbols[0] + ":" + record.title.toLowerCase().replace(/[^a-z0-9]+/g, " ").trim()
      : url);
    urlKeys.set(url, key);
    const prior = stories.get(key);
    const earlier = !prior || (record.publishedAt && (!prior.publishedAt || record.publishedAt < prior.publishedAt));
    const wellSourced = prior && record.publishedAt === prior.publishedAt
      && ((record.publicationRaw && !prior.publicationRaw) || (record.publisher && !prior.publisher));
    const basis = earlier || wellSourced ? record : prior;
    const summary = basis.summary || (basis.source === record.source && basis.url === record.url ? record.summary : "");
    const newestUpdate = [prior?.updatedAt, record.updatedAt].filter(Boolean).sort().at(-1);
    // The latest check counts, also for a story that this browser saved earlier.
    const rated = record.tarka ? record : prior; // the newest rating, all three parts from one copy
    stories.set(key, { ...basis, summary, pramaan: record.pramaan ?? prior?.pramaan,
      tarka: rated?.tarka, tarkaVerdict: rated?.tarkaVerdict, tarkaSize: rated?.tarkaSize, updatedAt: newestUpdate, links: mergePublicationLinks(prior, record) });
  }
  return [...stories.values()].sort((left, right) =>
    (right.publishedAt ?? right.dateOnly ?? right.updatedAt ?? "").localeCompare(left.publishedAt ?? left.dateOnly ?? left.updatedAt ?? ""));
}

// Weekends and holidays have little news, so a section opens on its latest day that has some.
export function latestDay(rows, today) {
  return rows.reduce((latest, item) => {
    const date = item.publishedAt ? inIndia(item.publishedAt)?.day : item.dateOnly;
    return date && date <= today && date > latest ? date : latest;
  }, "") || today;
}

// How many stories were read and what became of them, over the shortest recent period that has any.
export function checkedSummary(checked, now = Date.now()) {
  for (const days of [1, 3, 7, 30]) {
    const recent = checked.filter(([at]) => now - Date.parse(at) < days * 86_400_000);
    if (!recent.length) continue;
    const count = (...statuses) => recent.filter(([, status]) => statuses.includes(status)).length;
    return { days, total: recent.length, published: count("published"), unsure: count("unsure"), fake: count("fake"),
      other: count("off_topic", "duplicate", "hidden") };
  }
  return null;
}

export function dayArticles(rows, date, session) {
  return rows.filter(item => {
    const stamp = item.publishedAt && inIndia(item.publishedAt);
    if (session) return stamp?.day === date && stamp.session === session;
    const observed = item.receivedAt || item.updatedAt || item.collectedAt;
    return (stamp?.day ?? item.dateOnly ?? (observed ? inIndia(observed)?.day : undefined)) === date;
  });
}
