import { dateIsValid, inIndia } from "../web/model.mjs";
import { catalogue, indexes } from "../web/market-data.mjs";

export const niftyMembersUrl = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv";
const nseArchive = "https://nsearchives.nseindia.com/content/cm/";

export function csvFields(line) {
  // The leading comma gives an empty first cell its own match.
  return [...("," + line).matchAll(/,(?:"((?:""|[^"])*)"|([^,]*))/g)].map(([, quoted, raw]) =>
    (quoted === undefined ? raw : quoted.replaceAll('""', '"')).trim());
}

export function readNiftyHeatmap(membershipCsv, reportCsv) {
  const [membershipHeading, ...membershipRows] = membershipCsv.trim().split(/\r?\n/);
  const [reportHeading, ...reportRows] = reportCsv.trim().split(/\r?\n/);
  const memberColumns = csvFields(membershipHeading.replace(/^\uFEFF/, ""));
  const quoteColumns = csvFields(reportHeading.replace(/^\uFEFF/, ""));
  const member = {
    symbol: memberColumns.indexOf("Symbol"), name: memberColumns.indexOf("Company Name"),
    sector: memberColumns.indexOf("Industry"), series: memberColumns.indexOf("Series")
  };
  const quote = {
    symbol: quoteColumns.indexOf("TckrSymb"), series: quoteColumns.indexOf("SctySrs"),
    close: quoteColumns.indexOf("ClsPric"), previous: quoteColumns.indexOf("PrvsClsgPric"), day: quoteColumns.indexOf("TradDt")
  };
  if ([...Object.values(member), ...Object.values(quote)].includes(-1)) throw new Error("NSE report format changed");

  const closes = new Map();
  let date = "";
  for (const line of reportRows) {
    const row = csvFields(line);
    if (!dateIsValid(row[quote.day])) continue;
    date ||= row[quote.day];
    const close = Number(row[quote.close]);
    const previous = Number(row[quote.previous]);
    if (close > 0 && previous > 0) {
      closes.set(row[quote.symbol] + ":" + row[quote.series], { close, change: (close / previous - 1) * 100 });
    }
  }
  if (!date) throw new Error("NSE report had no trading date");

  const companies = new Map();
  for (const line of membershipRows) {
    const row = csvFields(line);
    const symbol = row[member.symbol];
    if (!symbol || !row[member.name]) continue;
    companies.set(symbol, {
      symbol, name: row[member.name], sector: row[member.sector] || "Unclassified",
      ...closes.get(symbol + ":" + row[member.series])
    });
  }
  if (!companies.size || ![...companies.values()].some(company => Number.isFinite(company.change))) {
    throw new Error("NSE report had no matching constituents");
  }
  return { date, companies: [...companies.values()] };
}

export async function unzipNseReport(buffer) {
  // NSE delivers the final report as a single CSV inside a ZIP archive.
  const view = new DataView(buffer);
  let centralEnd = view.byteLength - 22;
  const floor = Math.max(0, centralEnd - 65_535);
  while (centralEnd >= floor && view.getUint32(centralEnd, true) !== 0x06054b50) centralEnd--;
  if (centralEnd < floor) throw new Error("Invalid NSE archive");
  const entry = view.getUint32(centralEnd + 16, true);
  if (entry + 46 > view.byteLength || view.getUint32(entry, true) !== 0x02014b50) throw new Error("Invalid NSE archive entry");
  const compressedLength = view.getUint32(entry + 20, true);
  const expandedLength = view.getUint32(entry + 24, true);
  const local = view.getUint32(entry + 42, true);
  const method = view.getUint16(entry + 10, true);
  if (expandedLength > 5_000_000 || local + 30 > view.byteLength || view.getUint32(local, true) !== 0x04034b50) throw new Error("Invalid NSE report length");
  const start = local + 30 + view.getUint16(local + 26, true) + view.getUint16(local + 28, true);
  if (start + compressedLength > view.byteLength) throw new Error("Incomplete NSE report");
  const bytes = new Uint8Array(buffer, start, compressedLength);
  if (method === 0) return new TextDecoder().decode(bytes);
  if (method !== 8) throw new Error("Unsupported NSE archive compression");
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
  return new Response(stream).text();
}

async function downloadNse(url) {
  const response = await fetch(url, { signal: AbortSignal.timeout(10000) });
  if (!response.ok || Number(response.headers.get("content-length")) > 2_000_000) throw new Error("NSE report unavailable");
  return response;
}

export async function collectNiftyHeatmap() {
  const now = new Date();
  const days = [];
  for (let offset = 0; offset < 10 && days.length < 4; offset++) {
    const date = inIndia(+now - offset * 86_400_000).day;
    const weekday = new Date(date).getUTCDay();
    if (weekday !== 0 && weekday !== 6) days.push(date);
  }
  const [members, reports] = await Promise.all([
    downloadNse(niftyMembersUrl).then(response => response.text()),
    Promise.allSettled(days.map(async date => {
      const file = "BhavCopy_NSE_CM_0_0_0_" + date.replaceAll("-", "") + "_F_0000.csv.zip";
      const url = nseArchive + file;
      const response = await downloadNse(url);
      return { url, data: await unzipNseReport(await response.arrayBuffer()) };
    }))
  ]);
  for (const report of reports) {
    if (report.status !== "fulfilled") continue;
    try {
      return { ...readNiftyHeatmap(members, report.value.data), source: report.value.url };
    } catch {
      // When a report is unavailable or malformed, look for the previous session.
    }
  }
  throw new Error("No recent NSE closing report");
}

const sensexSectors = {
  "Automobile and Auto Components": "Consumer Discretionary",
  "Capital Goods": "Industrials",
  "Construction": "Industrials",
  "Construction Materials": "Commodities",
  "Consumer Durables": "Consumer Discretionary",
  "Consumer Services": "Consumer Discretionary",
  "Metals & Mining": "Commodities",
  "Oil Gas & Consumable Fuels": "Energy",
  "Power": "Utilities"
};

export function indexHeatmap(snapshot, index) {
  if (index === "nifty500") return snapshot;
  const roster = indexes[index === "nifty50" ? "nifty" : "sensex"];
  const quotesBySymbol = new Map(snapshot.companies.map(company => [company.symbol, company]));
  const names = new Map(catalogue.map(company => [company.symbol, company.name]));
  const companies = roster.symbols.map(symbol => {
    const row = quotesBySymbol.get(symbol) ?? { symbol, name: names.get(symbol) ?? symbol, sector: "Unclassified" };
    return {
      ...row,
      sector: index === "sensex30" ? sensexSectors[row.sector] ?? row.sector : row.sector
    };
  });
  return { ...snapshot, companies };
}
