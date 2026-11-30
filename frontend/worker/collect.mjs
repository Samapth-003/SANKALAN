import { catalogue, feeds, quotes, seedArticles } from "../web/market-data.mjs";
import { combineArticles, dateIsValid } from "../web/model.mjs";

const htmlEntities = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " " };

function decode(value) {
  return value.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (match, entity) => {
    if (entity[0] !== "#") return htmlEntities[entity] ?? match;
    const point = entity[1].toLowerCase() === "x" ? parseInt(entity.slice(2), 16) : Number(entity.slice(1));
    return point > 0 && point <= 0x10ffff ? String.fromCodePoint(point) : match;
  });
}

function plain(value) {
  return decode(decode(value.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")).replace(/<[^>]*>/g, " "))
    .replace(/\s+/g, " ").trim();
}

function field(chunk, name) {
  return chunk.match(new RegExp("<" + name + "(?:\\s[^>]*)?>([\\s\\S]*?)<\\/" + name + ">", "i"))?.[1] ?? "";
}

function safeLink(raw, base) {
  try {
    const url = new URL(decode(raw).trim(), base);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
  } catch {
    return "";
  }
}

function symbolsFor(text) {
  const normal = text.toLowerCase().replace(/[^a-z0-9&]+/g, " ");
  return catalogue.filter(company => normal.includes(company.name.toLowerCase().replace(/[^a-z0-9&]+/g, " ")) ||
    new RegExp("(?:^|\\s)" + company.symbol.replace(/[^a-z0-9&]+/gi, " ").toLowerCase() + "(?:\\s|$)").test(normal)).map(c => c.symbol);
}

function dated(raw) {
  const date = plain(raw).replace(/\bIST$/i, "+0530");
  if (dateIsValid(date)) return { dateOnly: date };
  // An explicit timezone is required before assigning an IST session.
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2}|GMT|UTC|[ECMP][SD]T)$/i.test(date);
  const time = Date.parse(date);
  return hasZone && Number.isFinite(time)
    ? { publishedAt: new Date(time).toISOString() }
    : { dateOnly: date.match(/^\d{4}-\d{2}-\d{2}/)?.[0] ?? (Number.isFinite(time) ? new Date(time).toISOString().slice(0, 10) : undefined) };
}

export function readFeed(xml, source, collectedAt) {
  if (!/<(?:rss|feed|rdf:RDF)[\s>]/i.test(xml)) throw new Error("Feed response was not XML");
  return [...xml.matchAll(/<(item|entry)(?:\s[^>]*)?>([\s\S]*?)<\/\1>/gi)].slice(0, 95)
    .map(([, , item]) => {
      const title = plain(field(item, "title")).slice(0, 260);
      const summary = plain(field(item, "description") || field(item, "summary")).slice(0, 420);
      const link = field(item, "link") || item.match(/<link\s+(?:[^>]*?\s)?href=["']([^"']+)["']/i)?.[1] || "";
      const publication = field(item, "pubDate") || field(item, "published") || field(item, "dc:date");
      const stamp = publication || field(item, "updated");
      const keywords = title + " " + summary;
      const relatedIndexes = source.group === "channels" ? [
        /\b(?:bank nifty|nifty bank|banking stocks)\b/i.test(keywords) ? "banks" : "",
        /\bnifty\b/i.test(keywords) ? "nifty" : "",
        /\bsensex\b/i.test(keywords) ? "sensex" : ""
      ].filter(Boolean) : [];
      const rawLink = link.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1").trim();
      return {
        title, summary, url: rawLink ? safeLink(rawLink, source.page) : "",
        source: source.name, group: source.group, ...dated(stamp), collectedAt, timeLabel: publication ? "Published" : "Updated",
        symbols: source.group === "filings" || source.group === "channels" ? symbolsFor(keywords) : [], indexes: relatedIndexes
      };
    }).filter(item => item.title && item.url);
}

export function readNse(text, source, collectedAt) {
  const entries = JSON.parse(text);
  if (!Array.isArray(entries)) throw new Error("Unexpected NSE response");
  const months = "jan feb mar apr may jun jul aug sep oct nov dec".split(" ");
  return entries.slice(0, 145).flatMap(entry => {
    const m = String(entry.an_dt ?? entry.sort_date ?? "").match(/^(\d{1,2})-([a-z]{3})-(\d{4}) (\d\d:\d\d:\d\d)/i);
    const date = m && m[3] + "-" + String(months.indexOf(m[2].toLowerCase()) + 1).padStart(2, "0") + "-" + m[1].padStart(2, "0");
    const url = entry.attchmntFile && safeLink(entry.attchmntFile, source.page);
    if (!url || !entry.symbol || !entry.desc) return [];
    const instant = dateIsValid(date) ? Date.parse(date + "T" + m[4] + "+05:30") : NaN;
    return [{
      title: entry.desc + " · " + (entry.sm_name ?? entry.symbol), summary: String(entry.attchmntText ?? "").slice(0, 420),
      url, source: source.name, group: source.group, publishedAt: Number.isFinite(instant) ? new Date(instant).toISOString() : undefined,
      symbols: [entry.symbol], collectedAt
    }];
  });
}

async function fetchText(url, init = {}) {
  const response = await fetch(url, { ...init, signal: AbortSignal.timeout(5200) });
  if (!response.ok) throw new Error("Source returned " + response.status);
  const length = Number(response.headers.get("content-length"));
  if (length > 2_000_000) throw new Error("Response too large");
  return response.text();
}

export function readFred(csv) {
  const [header, ...rows] = csv.trim().split(/\r?\n/);
  const fields = header.split(",");
  if (!fields.some(field => quotes.some(([id]) => id === field))) throw new Error("FRED column unavailable");
  const values = {};
  for (const row of rows) {
    const cells = row.split(",");
    if (!dateIsValid(cells[0])) continue;
    for (const [id] of quotes) {
      const value = cells[fields.indexOf(id)];
      if (value && value !== "." && Number.isFinite(Number(value)) && (!values[id] || cells[0] >= values[id].date)) {
        values[id] = { value: Number(value), date: cells[0], url: "https://fred.stlouisfed.org/series/" + id };
      }
    }
  }
  return values;
}

export async function collectData(now = new Date()) {
  const collectedAt = now.toISOString();
  const cutoff = new Date(+now - 35 * 86_400_000).toISOString().slice(0, 10);
  const feedJobs = feeds.filter(source => source.url).map(async source => {
    try {
      const body = await fetchText(source.url, { headers: { Accept: source.format === "nse" ? "application/json" : "application/rss+xml, application/atom+xml, application/xml, text/xml" } });
      const articles = source.format === "nse" ? readNse(body, source, collectedAt) : readFeed(body, source, collectedAt);
      return { source: source.name, group: source.group, available: true, articles };
    } catch {
      return { source: source.name, group: source.group, available: false, articles: [] };
    }
  });
  const fredJob = fetchText("https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + quotes.map(([id]) => id).join(",") + "&cosd=" + cutoff)
    .then(readFred).catch(() => ({}));
  const [results, observed] = await Promise.all([Promise.all(feedJobs), fredJob]);
  return {
    refreshedAt: collectedAt,
    observed,
    statuses: results.map(({ source, group, available }) => ({ source, group, available })),
    articles: combineArticles([...seedArticles, ...results.flatMap(result => result.articles)])
  };
}
