import { catalogue, feeds, quotes, seedArticles } from "../web/market-data.mjs";
import { combineArticles, dateIsValid, decodeFeedEntities, feedText } from "../web/model.mjs";

function field(chunk, name) {
  return chunk.match(new RegExp("<" + name + "(?:\\s[^>]*)?>([\\s\\S]*?)<\\/" + name + ">", "i"))?.[1] ?? "";
}

function safeLink(raw, base) {
  try {
    const url = new URL(decodeFeedEntities(raw).trim(), base);
    return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
  } catch {
    return "";
  }
}

const wordText = text => " " + text.replace(/[^a-z0-9&]+/gi, " ").trim() + " ";
// Exchanges appear in most market stories, so only the full company name identifies them.
const exchangeSymbols = new Set(["BSE", "MCX"]);
// These tickers are ordinary words or initials. They count only when written in capitals.
const wordSymbols = new Set(["IDEA", "LT", "NH", "BEL", "GLAND", "ANTHEM"]);
// These companies share a single common word with their ticker. "Titan" counts and "titan" does not.
const properNames = new Map([["TITAN", "Titan"], ["TRENT", "Trent"], ["ETERNAL", "Eternal"], ["CUPID", "Cupid"]]);
const companyNames = [
  // The central bank's name contains "Bank of India", which is a listed company.
  ["reserve bank of india", null], ["l&t", "LT"],
  ...catalogue.filter(({ symbol, name }) => properNames.get(symbol) !== name)
    .flatMap(({ symbol, name }) => [name, name.replace(/\s*\([^)]*\)/, "")].map(value => [wordText(value).toLowerCase().trim(), symbol]))
].sort(([left], [right]) => right.length - left.length);

export function symbolsFor(text) {
  const original = wordText(text);
  let remaining = original.toLowerCase();
  const found = new Set();
  // Longest names first. Each match is removed so "State Bank of India" is not also "Bank of India".
  for (const [name, symbol] of companyNames) {
    if (!remaining.includes(" " + name + " ")) continue;
    remaining = remaining.replaceAll(" " + name + " ", " | ");
    if (symbol) found.add(symbol);
  }
  for (const { symbol } of catalogue) {
    if (exchangeSymbols.has(symbol)) continue;
    const ticker = wordText(symbol);
    const matches = wordSymbols.has(symbol) || properNames.has(symbol)
      ? original.includes(ticker) || original.includes(wordText(properNames.get(symbol) ?? symbol))
      : original.toLowerCase().includes(ticker.toLowerCase());
    if (matches) found.add(symbol);
  }
  return catalogue.filter(company => found.has(company.symbol)).map(company => company.symbol);
}

export function indexesFor(text) {
  return [
    /\b(?:bank nifty|nifty bank|banking stocks)\b/i.test(text) ? "banks" : "",
    /\bnifty\b/i.test(text) ? "nifty" : "",
    /\bsensex\b/i.test(text) ? "sensex" : ""
  ].filter(Boolean);
}

function dated(raw, zone) {
  const original = feedText(raw);
  if (dateIsValid(original)) return { dateOnly: original };
  let date = original.replace(/\bIST$/i, "+0530");
  const clock = date.match(/\b\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?/);
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2}|GMT|UTC|[ECMP][SD]T)$/i.test(date);
  const useSourceZone = !hasZone && zone === "IST" && Boolean(clock);
  if (useSourceZone) date += " +0530";
  const time = Date.parse(date);
  if (clock && (hasZone || useSourceZone) && Number.isFinite(time)) {
    return {
      publishedAt: new Date(time).toISOString(),
      publicationRaw: original,
      publicationZone: useSourceZone ? zone : undefined,
      publicationPrecision: clock[0].split(":").length === 3 ? "second" : "minute"
    };
  }
  // With a missing clock or timezone the source can support a date only.
  const day = date.match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  if (dateIsValid(day)) return { dateOnly: day };
  // Date.parse reads a date without a zone in the server's own timezone. Pin it to UTC so the
  // published day never moves, for example to the previous day on a computer set to IST.
  const calendar = Date.parse(original.replace(/\s+(?:Z|GMT|UTC|IST|[ECMP][SD]T|[+-]\d{2}:?\d{2})$/i, "") + " UTC");
  return { dateOnly: Number.isFinite(calendar) ? new Date(calendar).toISOString().slice(0, 10) : undefined };
}

function nseStamp(value) {
  const raw = String(value ?? "").trim();
  const local = raw.match(/^(\d{1,2})-([a-z]{3})-(\d{4}) (\d\d:\d\d:\d\d)$/i);
  const iso = raw.match(/^(\d{4}-\d{2}-\d{2})[ T](\d\d:\d\d:\d\d)$/);
  const day = iso?.[1] ?? (local && local[3] + "-" + String(months.indexOf(local[2].toLowerCase()) + 1).padStart(2, "0") + "-" + local[1].padStart(2, "0"));
  const instant = dateIsValid(day) ? Date.parse(day + "T" + (iso?.[2] ?? local[4]) + "+05:30") : NaN;
  if (!Number.isFinite(instant)) return {};
  return { publishedAt: new Date(instant).toISOString(), publicationRaw: raw + " IST", publicationPrecision: "second" };
}

export function readFeed(xml, source, collectedAt) {
  if (!/<(?:rss|feed|rdf:RDF)[\s>]/i.test(xml)) throw new Error("Feed response was not XML");
  return [...xml.matchAll(/<(item|entry)(?:\s[^>]*)?>([\s\S]*?)<\/\1>/gi)].slice(0, 95)
    .map(([, , item]) => {
      const title = feedText(field(item, "title")).slice(0, 260);
      const summary = feedText(field(item, "description") || field(item, "summary")).slice(0, 420);
      const link = field(item, "link") || item.match(/<link\s+(?:[^>]*?\s)?href=["']([^"']+)["']/i)?.[1] || "";
      const publication = field(item, "pubDate") || field(item, "published") || field(item, "dc:date");
      const timestamp = dated(publication, source.publicationZone);
      const updatedAt = dated(field(item, "updated")).publishedAt;
      const keywords = title + " " + summary;
      const relatedIndexes = source.group === "channels" ? indexesFor(keywords) : [];
      const rawLink = link.replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1").trim();
      const issuer = source.group === "filings"
        ? feedText(field(item, "companyName") || field(item, "company") || field(item, "issuer")) : "";
      const publisher = issuer || (source.group === "filings" ? "" : source.name);
      return {
        title, summary, url: rawLink ? safeLink(rawLink, source.page) : "",
        source: source.name, group: source.group, publisher, ...timestamp, updatedAt, collectedAt,
        timeLabel: source.group === "filings" ? "Exchange feed publication" : "Published",
        symbols: source.group === "filings" || source.group === "channels" ? symbolsFor(keywords) : [], indexes: relatedIndexes
      };
    }).filter(item => item.title && item.url);
}

export function readNse(text, source, collectedAt) {
  const entries = JSON.parse(text);
  if (!Array.isArray(entries)) throw new Error("Unexpected NSE response");
  return entries.slice(0, 145).flatMap(entry => {
    const broadcast = nseStamp(entry.exchdisstime);
    const receipt = nseStamp(entry.an_dt ?? entry.sort_date);
    const url = entry.attchmntFile && safeLink(entry.attchmntFile, source.page);
    if (!url || !entry.symbol || !entry.desc) return [];
    return [{
      title: entry.desc + " · " + (entry.sm_name ?? entry.symbol), summary: String(entry.attchmntText ?? "").slice(0, 420),
      url, source: source.name, group: source.group, publisher: entry.sm_name ?? entry.symbol,
      ...broadcast,
      receivedAt: receipt.publishedAt, timeLabel: "Exchange broadcast",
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

const treasuryPage = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve";
const eiaPage = "https://www.eia.gov/dnav/pet/hist/RBRTED.htm";
const ecbPage = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml";
const months = "jan feb mar apr may jun jul aug sep oct nov dec".split(" ");

export function readTreasuryHistory(csv, terms = [1, 2, 3, 5, 10]) {
  const [header, ...rows] = csv.trim().split(/\r?\n/);
  const columns = header.replaceAll('"', "").split(",");
  const values = Object.fromEntries(terms.map(term => ["DGS" + term, []]));
  for (const row of rows) {
    const cells = row.split(",");
    const [month, day, year] = cells[0].split("/");
    const date = year + "-" + month.padStart(2, "0") + "-" + day?.padStart(2, "0");
    if (!dateIsValid(date)) continue;
    for (const term of terms) {
      const value = cells[columns.indexOf(term + " Yr")]?.trim();
      if (value && Number.isFinite(Number(value))) {
        values["DGS" + term].push({ value: Number(value), date, url: treasuryPage });
      }
    }
  }
  for (const series of Object.values(values)) series.sort((a, b) => a.date.localeCompare(b.date));
  return values;
}

export function readTreasury(csv) {
  return Object.fromEntries(Object.entries(readTreasuryHistory(csv, [1, 5, 10])).flatMap(([id, rows]) =>
    rows.length ? [[id, rows.at(-1)]] : []));
}

export function readEiaHistory(html) {
  const series = [];
  for (const [, year, month, day, values] of html.slice(-100_000).matchAll(/<td class=['"]B6['"]>[^\d]*(\d{4}) ([A-Za-z]{3})-\s*(\d{1,2})[^<]*<\/td>([\s\S]*?)<\/tr>/g)) {
    const monthIndex = months.indexOf(month.toLowerCase());
    if (monthIndex < 0) continue;
    const first = Date.UTC(Number(year), monthIndex, Number(day));
    const cells = [...values.matchAll(/<td class=['"]B3['"]>\s*([^<]*)<\/td>/g)];
    cells.forEach(([, value], index) => {
      if (!value.trim() || !Number.isFinite(Number(value))) return;
      const date = new Date(first + index * 86_400_000).toISOString().slice(0, 10);
      series.push({ value: Number(value), date, url: eiaPage });
    });
  }
  return series.sort((a, b) => a.date.localeCompare(b.date));
}

export function readEia(html) {
  const record = readEiaHistory(html).at(-1);
  return record ? { DCOILBRENTEU: record } : {};
}

function treasuryCsvUrl(year) {
  return "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/" + year + "/all?type=daily_treasury_yield_curve&field_tdr_date_value=" + year + "&_format=csv";
}

export async function collectHistory(now = new Date()) {
  const cutoff = new Date(+now - 370 * 86_400_000).toISOString().slice(0, 10);
  const years = [...new Set([Number(cutoff.slice(0, 4)), now.getUTCFullYear()])];
  const [brent, yields] = await Promise.all([
    fetchText(eiaPage).then(readEiaHistory).catch(() => []),
    Promise.all(years.map(year => checkedQuote(treasuryCsvUrl(year), csv => readTreasuryHistory(csv, [1, 2, 3]))))
  ]);
  return {
    brent: brent.filter(row => row.date >= cutoff),
    treasury: Object.fromEntries([1, 2, 3].map(term => {
      const series = yields.flatMap(result => result["DGS" + term] ?? []).filter(row => row.date >= cutoff);
      return [term, series.sort((a, b) => a.date.localeCompare(b.date))];
    }))
  };
}

export function readEcb(xml) {
  const date = xml.match(/\btime=['"](\d{4}-\d{2}-\d{2})['"]/)?.[1];
  const usd = Number(xml.match(/currency=['"]USD['"]\s+rate=['"]([0-9.]+)['"]/)?.[1]);
  const inr = Number(xml.match(/currency=['"]INR['"]\s+rate=['"]([0-9.]+)['"]/)?.[1]);
  return dateIsValid(date) && usd > 0 && inr > 0 ? { DEXINUS: { value: inr / usd, date, url: ecbPage } } : {};
}

function checkedQuote(url, parse) {
  return fetchText(url).then(parse).catch(() => ({}));
}

export async function collectQuotes(now = new Date()) {
  const cutoff = new Date(+now - 35 * 86_400_000).toISOString().slice(0, 10);
  const fredCsv = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=" + quotes.map(([id]) => id).join(",") + "&cosd=" + cutoff;
  const snapshots = await Promise.all([
    checkedQuote(fredCsv, readFred), checkedQuote(treasuryCsvUrl(now.getUTCFullYear()), readTreasury),
    checkedQuote(eiaPage, readEia), checkedQuote(ecbPage, readEcb)
  ]);
  const observed = {};
  for (const snapshot of snapshots) {
    for (const [id, record] of Object.entries(snapshot)) {
      if (!observed[id] || record.date >= observed[id].date) observed[id] = record;
    }
  }
  return observed;
}

export async function collectData(now = new Date()) {
  const collectedAt = now.toISOString();
  const feedJobs = feeds.filter(source => source.url).map(async source => {
    try {
      const body = await fetchText(source.url, { headers: { Accept: source.format === "nse" ? "application/json" : "application/rss+xml, application/atom+xml, application/xml, text/xml" } });
      const articles = source.format === "nse" ? readNse(body, source, collectedAt) : readFeed(body, source, collectedAt);
      return { source: source.name, group: source.group, available: true, articles };
    } catch {
      return { source: source.name, group: source.group, available: false, articles: [] };
    }
  });
  const [results, observed] = await Promise.all([Promise.all(feedJobs), collectQuotes(now)]);
  return {
    refreshedAt: collectedAt,
    observed,
    statuses: results.map(({ source, group, available }) => ({ source, group, available })),
    articles: combineArticles([...seedArticles, ...results.flatMap(result => result.articles)])
  };
}
