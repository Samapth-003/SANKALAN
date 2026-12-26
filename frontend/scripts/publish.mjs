// Writes this app as plain files, for hosting without a server:
//   node scripts/publish.mjs --news ../news --out ../site --previous https://name.github.io/repository/
// The news comes from sankalan-2/publish.py, which has already checked it. Quotes, charts and
// heatmaps come from this app's own collector. Older dated values never replace newer ones online.
import { copyFile, mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { feeds } from "../web/market-data.mjs";
import { collectQuotes, indexesFor, symbolsFor } from "../worker/collect.mjs";

// The NSE's daily files are asked for at most every 30 minutes. Three minutes are allowed for uneven starts.
export const resting = (asked, now = Date.now()) => now - Date.parse(asked) < 27 * 60_000;

function publication(iso, group) {
  if (!iso) return {};
  // Midnight in UTC or India means that the website gave a date without a time.
  if (/T00:00:00/.test(iso)) return { dateOnly: iso.slice(0, 10) };
  if (/T18:30:00/.test(iso)) return { dateOnly: new Date(Date.parse(iso) + 19_800_000).toISOString().slice(0, 10) };
  return { publishedAt: new Date(iso).toISOString(), publicationPrecision: group === "filings" ? "second" : "minute" };
}

export function marketPayload(view, observed) {
  const groups = Object.fromEntries(feeds.map(feed => [feed.name, feed.group]));
  const settings = view.settings.sources.filter(source => source.kind !== "checker");
  const story = item => {
    const group = groups[item.source_name] ?? "world";
    const text = item.title + " " + item.summary;
    const local = group === "filings" || group === "channels";
    return {
      title: item.title, summary: item.summary, url: item.url, source: item.source_name, group,
      publisher: group === "filings" ? item.title.split(/: | \(\d+\)/)[0] : item.source_name,
      ...publication(item.published, group), collectedAt: item.found,
      timeLabel: item.source_name === "NSE" ? "Exchange broadcast" : group === "filings" ? "Exchange feed publication" : "Published",
      symbols: local ? symbolsFor(group === "filings" ? item.title : text) : [],
      indexes: group === "channels" ? indexesFor(text) : [],
      links: item.also.map(other => ({ name: other.name, url: other.url })),
      checks: `Credibility ${item.score} of 100. ` + item.reasons.join(". ") + ".",
      ...(item.pramaan ? { pramaan: item.pramaan } : {}),
      ...(item.tarka ? { tarka: item.tarka, tarkaVerdict: item.tarkaVerdict, tarkaSize: item.tarkaSize } : {})
    };
  };
  return {
    refreshedAt: view.last_refresh.at, observed,
    statuses: settings.map(source => ({
      source: source.name, group: groups[source.name] ?? "world", available: !view.last_refresh.sources[source.id]?.error
    })),
    team: view.settings.team,
    checked: view.items.map(item => [item.published ?? item.found, item.status]),
    articles: view.items.filter(item => item.status === "published").map(story),
    leftOut: view.items.filter(item => item.status === "fake" || item.status === "unsure")
      .map(item => ({ ...story(item), verdict: item.status }))
  };
}

async function main(args) {
  const option = name => args[args.indexOf("--" + name) + 1];
  const out = option("out") + "/";
  const previous = args.includes("--previous") ? option("previous") : "";
  const earlier = async path => {
    if (!previous) return null;
    const reply = await fetch(new URL(path, previous), { cache: "no-store" }).catch(() => null);
    return reply?.ok ? reply.json().catch(() => null) : null;
  };
  const save = (path, value) => writeFile(out + path, JSON.stringify(value));

  await mkdir(out + "api/heatmap", { recursive: true });
  for (const name of await readdir("web")) await copyFile("web/" + name, out + name);
  await copyFile(option("news") + "/state.json", out + "state.json");

  const observed = await collectQuotes();
  for (const [id, quote] of Object.entries((await earlier("api/market"))?.observed ?? {})) {
    if (!observed[id] || quote.date > observed[id].date) observed[id] = quote;
  }
  const view = JSON.parse(await readFile(option("news") + "/view.json", "utf8"));
  const market = marketPayload(view, observed);
  await save("api/market", market);

  await import("./build.mjs");
  const { default: worker } = await import("../dist/server/index.js");
  const ask = async path => (await worker.fetch(new Request("http://localhost/" + path))).json();
  const history = await ask("api/history");
  const before = await earlier("api/history");
  const later = (now, then = []) => (then.at(-1)?.date ?? "") > (now.at(-1)?.date ?? "") ? then : now;
  history.brent = later(history.brent, before?.brent);
  for (const term of Object.keys(history.treasury)) history.treasury[term] = later(history.treasury[term], before?.treasury?.[term]);
  await save("api/history", history);
  for (const index of ["nifty500", "nifty50", "sensex30"]) {
    const then = await earlier("api/heatmap/" + index);
    const now = resting(then?.asked) ? then : { ...await ask("api/heatmap/" + index), asked: new Date().toISOString() };
    await save("api/heatmap/" + index, then?.date > now.date ? { ...then, asked: now.asked } : now);
    console.log(index, "heatmap of", then?.date > now.date ? then.date : now.date);
  }
  console.log(market.articles.length, "stories,", market.leftOut.length, "left out as fake or not confirmed; quotes:",
    Object.entries(observed).map(([id, quote]) => id + " " + quote.date).join(", "));
}

if (process.argv[1] === fileURLToPath(import.meta.url)) await main(process.argv.slice(2));
