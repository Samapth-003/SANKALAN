import { test } from "node:test";
import assert from "node:assert/strict";
import { catalogue, indexes, seedArticles } from "../web/market-data.mjs";
import { combineArticles, dateIsValid, dayArticles, entryId, inIndia, ledgerSummary, paise, savedArticles, savedHeatmap, savedQuotes, savedTrends } from "../web/model.mjs";
import { readEcb, readEia, readFeed, readFred, readTreasury, symbolsFor } from "../worker/collect.mjs";

test("publication windows use IST across both boundaries and midnight", () => {
  assert.equal(inIndia("2026-11-30T08:29:59+05:30").session, "pre");
  assert.equal(inIndia("2026-11-30T08:30:00+05:30").session, "present");
  assert.equal(inIndia("2026-11-30T15:30:00+05:30").session, "present");
  assert.equal(inIndia("2026-11-30T15:30:01+05:30").session, "post");
  assert.equal(inIndia("2026-11-30T18:29:59Z").day, "2026-11-30");
  assert.equal(inIndia("2026-11-30T18:30:00Z").day, "2026-12-01");
  assert.equal(dayArticles(seedArticles, "2026-11-30", "pre").length, 4);
});
test("index rosters contain unique symbols with company records", () => {
  const symbols = new Set(catalogue.map(company => company.symbol));
  assert.equal(symbols.size, catalogue.length);
  for (const [index, count] of [["nifty", 50], ["sensex", 30], ["banks", 14]]) {
    assert.equal(new Set(indexes[index].symbols).size, count);
    assert.ok(indexes[index].symbols.every(symbol => symbols.has(symbol)));
  }
});
test("Shriram Finance is in SENSEX and Trent is not, from 21 December 2026", () => {
  assert.ok(indexes.sensex.symbols.includes("SHRIRAMFIN"));
  assert.ok(!indexes.sensex.symbols.includes("TRENT"));
  assert.ok(indexes.nifty.symbols.includes("SHRIRAMFIN") && indexes.nifty.symbols.includes("TRENT"));
});
test("publication links retain identifiers while dropping tracking parameters", () => {
  const example = { ...seedArticles[0], url: "https://example.com/release?id=1" };
  assert.equal(combineArticles([example, { ...example, url: example.url + "&utm_source=feed" }, { ...example, url: "https://example.com/release?id=2" }]).length, 2);
});
test("RSS parsers retain an official source link and explicit timestamp", () => {
  const source = { name: "Test", group: "us", page: "https://example.com" };
  const xml = `<rss><channel><item><title>Prices &amp; wages</title><link>/release</link><pubDate>Mon, 30 Nov 2026 03:00:00 GMT</pubDate></item>
  <item><title>No hour</title><link>/date</link><pubDate>Mon, 30 Nov 2026</pubDate></item></channel></rss>`;
  const [a, b] = readFeed(xml, source, "2026-11-30T04:00:00Z");
  assert.equal(a.publishedAt, "2026-11-30T03:00:00.000Z");
  assert.equal(a.title, "Prices & wages");
  assert.equal(a.url, "https://example.com/release");
  assert.equal(b.dateOnly, "2026-11-30");
  assert.equal(b.publishedAt, undefined);
  assert.throws(() => readFeed("<html>error</html>", source));
});
test("RBI descriptions decode punctuation and remove tags with quoted angle brackets", () => {
  const source = { name: "RBI", group: "government", page: "https://www.rbi.org.in" };
  const xml = `<rss><channel>
    <item><title>Release one</title><link>/release/1</link>
    <description><![CDATA[<p>The Bank&rsquo;s report <a title="Real Sector > Prices &amp; Wages">shows</a> 4 &lt; 5.</p>]]></description></item>
    <item><title>Release two</title><link>/release/2</link>
    <description>&lt;p title=&quot;Real Sector &gt; Prices&quot;&gt;One &amp;ndash; two.&lt;/p&gt;</description></item>
  </channel></rss>`;
  const [first, second] = readFeed(xml, source);
  assert.equal(first.summary, "The Bank’s report shows 4 < 5.");
  assert.equal(second.summary, "One – two.");
});

test("saved malformed RBI summaries recover when the same release is fetched", () => {
  const saved = { ...seedArticles[0], source: "RBI", summary: 'The Reserve Bank released Market > Prices."> the report.' };
  assert.equal(combineArticles([saved])[0].summary, "");
  const [updated] = combineArticles([saved, { ...saved, summary: "The Bank&rsquo;s report is available." }]);
  assert.equal(updated.summary, "The Bank’s report is available.");
  assert.equal(updated.url, saved.url);
  assert.equal(updated.publishedAt, saved.publishedAt);
});

test("quotes keep the most recent nonempty observation for each series", () => {
  const values = readFred("observation_date,DGS1,DGS5\n2026-11-25,4.56,4.65\n2026-11-27,,4.63\n");
  assert.equal(values.DGS1.date, "2026-11-25");
  assert.equal(values.DGS5.value, 4.63);
});
test("P&L uses paise, validates dates, and totals gains and losses independently", () => {
  assert.equal(paise("-22.15"), -2215);
  assert.equal(paise(""), null);
  assert.equal(paise("1.003"), null);
  assert.equal(dateIsValid("2026-02-29"), false);
  assert.deepEqual(ledgerSummary([{ amount: paise("100.11") }, { amount: paise("-25.99") }]),
    { profit: 10011, loss: -2599, net: 7412 });
});

test("independent publishers supply yields, Brent and the ECB cross-rate", () => {
  const yields = readTreasury('Date,"1 Yr","5 Yr","10 Yr"\n11/27/2026,4.61,4.74,4.94\n');
  assert.equal(yields.DGS5.value, 4.74);
  assert.equal(yields.DGS10.date, "2026-11-27");
  const oil = readEia("<tr><td class='B6'>&nbsp;2026 Nov-23 to Nov-27</td><td class='B3'>91.20</td><td class='B3'>91.80</td><td class='B3'></td></tr>");
  assert.equal(oil.DCOILBRENTEU.date, "2026-11-24");
  assert.equal(oil.DCOILBRENTEU.value, 91.8);
  const fx = readEcb("<Cube time='2026-11-27'><Cube currency='USD' rate='1.2'/><Cube currency='INR' rate='108'/></Cube>");
  assert.equal(fx.DEXINUS.value, 90);
});

test("trend ranges use the latest observation and keep the term series distinct", async () => {
  const { trendWindow } = await import("../web/trends.mjs");
  const old = { date: "2026-09-28", value: 4 };
  const latest = { date: "2026-11-27", value: 4.65 };
  const input = [{ name: "1Y", points: [old, latest] }, { name: "2Y", points: [latest] }];
  assert.deepEqual(trendWindow(input, 30).map(line => line.points), [[latest], [latest]]);
  assert.deepEqual(trendWindow(input, 90)[0].points, [old, latest]);
});

test("NSE heatmap joins by symbol and series, preserves missing prices and supports quoted companies", async () => {
  const { readNiftyHeatmap } = await import("../worker/heatmap.mjs");
  const members = 'Company Name,Industry,Symbol,Series\n"Example, Inc.",Power,EX,EQ\nOther,Services,OT,EQ';
  const prices = "TckrSymb,SctySrs,ClsPric,PrvsClsgPric,TradDt\nEX,EQ,90,100,2026-11-27\nEX,BE,105,100,2026-11-27";
  const { companies, date } = readNiftyHeatmap(members, prices);
  assert.equal(date, "2026-11-27");
  assert.equal(companies[0].name, "Example, Inc.");
  assert.equal(Math.round(companies[0].change), -10);
  assert.equal(companies[1].change, undefined);
});

test("yield history includes 1-, 2-, and 3-year observations", async () => {
  const { readTreasuryHistory } = await import("../worker/collect.mjs");
  const values = readTreasuryHistory('Date,"1 Yr","2 Yr","3 Yr"\n11/27/2026,4.61,,4.72\n11/25/2026,4.56,4.61,4.64', [1, 2, 3]);
  assert.equal(values.DGS1.at(-1).value, 4.61);
  assert.equal(values.DGS2.length, 1);
  assert.equal(values.DGS3.at(-1).value, 4.72);
});

test("NSE publication uses dissemination and records receipt separately", async () => {
  const { readNse } = await import("../worker/collect.mjs");
  const source = { name: "NSE", group: "filings", page: "https://www.nseindia.in" };
  const row = { symbol: "EX", sm_name: "Example Bank", desc: "Credit rating", attchmntFile: "/sample.pdf", an_dt: "30-Nov-2026 16:22:37" };
  const [published, received] = readNse(JSON.stringify([{ ...row, exchdisstime: "30-Nov-2026 16:22:38" }, row]), source);
  assert.equal(published.publisher, "Example Bank");
  assert.equal(published.publishedAt, "2026-11-30T10:52:38.000Z");
  assert.equal(published.receivedAt, "2026-11-30T10:52:37.000Z");
  assert.equal(published.publicationRaw, "30-Nov-2026 16:22:38 IST");
  assert.equal(received.publishedAt, undefined);
  assert.equal(received.dateOnly, undefined);
  assert.equal(dayArticles([received], "2026-11-30", "").length, 1);
});

test("published time stays separate from update times and retains the source precision", () => {
  const source = { name: "Authority", group: "government", page: "https://example.com" };
  const xml = `<feed><entry><title>First</title><link href="/first"/><published>2026-11-30T16:00+05:30</published><updated>2026-11-30T17:00:32+05:30</updated></entry>
    <entry><title>Second</title><link href="/second"/><updated>2026-11-30T17:15:00+05:30</updated></entry></feed>`;
  const [first, second] = readFeed(xml, source);
  assert.equal(first.publishedAt, "2026-11-30T10:30:00.000Z");
  assert.equal(first.publicationRaw, "2026-11-30T16:00+05:30");
  assert.equal(first.publicationPrecision, "minute");
  assert.equal(first.updatedAt, "2026-11-30T11:30:32.000Z");
  assert.equal(second.publishedAt, undefined);
  assert.deepEqual(dayArticles([first, second], "2026-11-30", "post").map(item => item.title), ["First"]);
});

test("each source retains its timestamp while legacy NSE receipts are migrated", () => {
  const base = { title: "Issuer update", symbols: ["EX"], group: "filings", source: "NSE", url: "https://example.com/nse" };
  const legacy = { ...base, publishedAt: "2026-11-30T10:00:00.000Z" };
  const nse = { ...base, publishedAt: "2026-11-30T10:00:20.000Z", publicationRaw: "30-Nov-2026 15:30:20 IST" };
  const bse = { ...base, source: "BSE", url: "https://example.com/bse", publishedAt: "2026-11-30T10:00:30.000Z" };
  const [item] = combineArticles([legacy, nse, bse]);
  assert.equal(item.publishedAt, nse.publishedAt);
  assert.deepEqual(item.links.map(link => link.publishedAt), [nse.publishedAt, bse.publishedAt]);
});

test("the NIFTY and SENSEX views keep their rosters and source price values", async () => {
  const { indexHeatmap } = await import("../worker/heatmap.mjs");
  const snapshot = { date: "2026-11-27", companies: [{ symbol: "RELIANCE", name: "Reliance", sector: "Oil Gas & Consumable Fuels", close: 1420.2, change: -1.12 }] };
  const nifty = indexHeatmap(snapshot, "nifty50");
  const sensex = indexHeatmap(snapshot, "sensex30");
  assert.equal(nifty.companies.length, 50);
  assert.equal(sensex.companies.length, 30);
  assert.equal(nifty.companies.find(row => row.symbol === "RELIANCE").close, 1420.2);
  assert.equal(sensex.companies.find(row => row.symbol === "RELIANCE").sector, "Energy");
  assert.equal(sensex.companies.find(row => row.symbol === "RELIANCE").change, -1.12);
  assert.equal(snapshot.companies[0].sector, "Oil Gas & Consumable Fuels");
});

test("RBI's local feed time is preserved and converted using the source's IST convention", () => {
  const source = { name: "RBI", group: "government", publicationZone: "IST", page: "https://www.rbi.org.in" };
  const xml = "<rss><item><title>Release</title><link>/r</link><pubDate>Mon, 30 Nov 2026 14:55:00</pubDate></item></rss>";
  const [item] = readFeed(xml, source);
  assert.equal(item.publishedAt, "2026-11-30T09:25:00.000Z");
  assert.equal(item.publicationRaw, "Mon, 30 Nov 2026 14:55:00");
  assert.equal(item.publicationZone, "IST");
  const [withoutZone] = readFeed(xml, { ...source, publicationZone: undefined });
  assert.equal(withoutZone.publishedAt, undefined);
});

test("a date without a clock keeps its published day in every server timezone", () => {
  const source = { name: "Test", group: "us", page: "https://example.com" };
  const original = process.env.TZ;
  try {
    for (const zone of ["Asia/Kolkata", "America/Los_Angeles", "Pacific/Auckland", "UTC"]) {
      process.env.TZ = zone;
      for (const date of ["Mon, 30 Nov 2026", "30-Nov-2026", "November 30, 2026", "30 Nov 2026 GMT", "Mon, 30 Nov 2026 23:55:00"]) {
        const [item] = readFeed(`<rss><item><title>Release</title><link>/r</link><pubDate>${date}</pubDate></item></rss>`, source);
        assert.equal(item.dateOnly, "2026-11-30", zone + " " + date);
        assert.equal(item.publishedAt, undefined);
      }
    }
  } finally {
    if (original === undefined) delete process.env.TZ;
    else process.env.TZ = original;
  }
});

test("company tags need the whole name and never come from part of another name", () => {
  for (const [headline, expected] of [
    ["Nintendo Switch 2 sales jump", []], ["Kitchen appliance makers rally", []], ["A good idea for investors", []],
    ["Sensex ends higher on BSE and NSE", []], ["Reserve Bank of India holds rates", []], ["The titan of trade", []],
    ["State Bank of India raises funds", ["SBIN"]], ["Union Bank of India results", ["UNIONBANK"]],
    ["Bank of India cuts rates", ["BANKINDIA"]], ["ITC shares up", ["ITC"]], ["Vodafone Idea raises funds", ["IDEA"]],
    ["IndiGo adds flights", ["INDIGO"]], ["L&T wins order", ["LT"]], ["BSE Ltd profit rises", ["BSE"]],
    ["Titan Q3 results", ["TITAN"]], ["Eternal and Trent gain", ["ETERNAL", "TRENT"]]
  ]) assert.deepEqual(symbolsFor(headline), expected, headline);
});

test("journal entries get an ID on plain HTTP, where crypto.randomUUID is missing", () => {
  const id = entryId({ getRandomValues: bytes => crypto.getRandomValues(bytes) });
  assert.match(id, /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  assert.notEqual(id, entryId({ getRandomValues: bytes => crypto.getRandomValues(bytes) }));
});

test("CSV rows keep an empty first cell", async () => {
  const { csvFields } = await import("../worker/heatmap.mjs");
  assert.deepEqual(csvFields(',a,"b, c"'), ["", "a", "b, c"]);
  assert.deepEqual(csvFields('"x ""y""",,z'), ['x "y"', "", "z"]);
});

test("the Worker bundle builds from files with Windows line endings", async () => {
  const { cp, mkdtemp, readFile, readdir, rm, writeFile } = await import("node:fs/promises");
  const { tmpdir } = await import("node:os");
  const { join } = await import("node:path");
  const { spawnSync } = await import("node:child_process");
  const { fileURLToPath, pathToFileURL } = await import("node:url");
  const root = fileURLToPath(new URL("..", import.meta.url));
  const copy = await mkdtemp(join(tmpdir(), "sankalan-crlf-"));
  try {
    for (const folder of ["web", "worker", "scripts", ".openai"]) {
      await cp(join(root, folder), join(copy, folder), { recursive: true });
      for (const name of await readdir(join(copy, folder))) {
        if (!name.endsWith(".mjs")) continue;
        const file = join(copy, folder, name);
        await writeFile(file, (await readFile(file, "utf8")).replace(/\r?\n/g, "\r\n"));
      }
    }
    await writeFile(join(copy, "package.json"), '{"type":"module"}');
    const built = spawnSync(process.execPath, ["scripts/build.mjs"], { cwd: copy, encoding: "utf8" });
    assert.equal(built.status, 0, built.stderr);
    const { default: worker } = await import(pathToFileURL(join(copy, "dist/server/index.js")).href);
    const page = await worker.fetch(new Request("http://localhost/"));
    assert.equal(page.status, 200);
  } finally {
    await rm(copy, { recursive: true, force: true });
  }
});

test("damaged browser data is dropped and readable data is kept", () => {
  const good = { ...seedArticles[0], links: [{ name: "X", url: "https://example.com/a" }, null, { url: "bad" }] };
  const rows = savedArticles([null, 5, "x", {}, { title: "No link", url: "bad url" }, { title: 7, url: "https://a.b" },
    { title: "Script", url: "javascript:alert(1)" }, { title: "Bare", url: "https://a.b/c", symbols: null, publishedAt: 5 }, good]);
  assert.deepEqual(rows.map(row => row.title), ["Bare", good.title]);
  assert.deepEqual(rows[0].symbols, []);
  assert.equal(rows[0].publishedAt, undefined);
  assert.equal(rows[1].links.length, 1);
  assert.equal(combineArticles(rows).length, 2);
  assert.deepEqual(savedArticles({}), []);
  const saved = combineArticles(seedArticles);
  assert.deepEqual(combineArticles(savedArticles(JSON.parse(JSON.stringify(saved)))).map(row => row.url), saved.map(row => row.url));

  assert.deepEqual(savedQuotes([]), {});
  assert.deepEqual(savedQuotes({ A: { value: 1, date: "2026-11-27" }, B: { value: "x", date: "2026-11-27" }, C: null }), { A: { value: 1, date: "2026-11-27" } });
  assert.equal(savedTrends({ brent: 5 }), null);
  assert.deepEqual(savedTrends({ brent: [null, { date: "2026-11-27", value: 2 }], treasury: {} }),
    { brent: [{ date: "2026-11-27", value: 2 }], treasury: { 1: [], 2: [], 3: [] } });
  assert.equal(savedHeatmap({}), null);
  assert.equal(savedHeatmap({ date: "2026-11-27", companies: [null] }), null);
  assert.ok(savedHeatmap({ date: "2026-11-27", companies: [{ symbol: "A", name: "A", sector: "B" }] }));
  assert.ok(Object.is(paise("-0"), 0));
});

test("checked news reaches the page with its section, companies and checks", async () => {
  const { marketPayload } = await import("../scripts/publish.mjs");
  const item = { id: 1, source_name: "NSE", title: "Torrent Power Limited: Dividend", summary: "", url: "https://example.com/1", published: "2026-12-24T10:00:05+00:00",
    found: "2026-12-24T10:10:00+00:00", also: [], reasons: ["You rated NSE as high trust"], score: 75, status: "published" };
  const view = { last_refresh: { at: "2026-12-24T10:10:00+00:00", sources: { n: { error: null }, b: { error: "down" } } },
    settings: { sources: [{ id: "n", name: "NSE", kind: "filings" }, { id: "b", name: "BBC Business", kind: "news" }, { id: "c", name: "Alt News", kind: "checker" }] },
    items: [item, { ...item, source_name: "Business Standard", title: "Nifty ends higher", url: "https://example.com/2", published: "2026-12-23T18:30:00+00:00" },
      { ...item, url: "https://example.com/3", status: "fake" }, { ...item, url: "https://example.com/4", status: "off_topic" }] };
  const payload = marketPayload(view, {});
  assert.deepEqual(payload.articles.map(story => story.group), ["filings", "channels"]);
  assert.equal(payload.articles[0].publisher, "Torrent Power Limited");
  assert.deepEqual(payload.articles[1].indexes, ["nifty"]);
  assert.equal(payload.articles[1].dateOnly, "2026-12-24");
  assert.equal("pramaan" in payload.articles[0], false);
  assert.equal(marketPayload({ ...view, items: [{ ...item, pramaan: "Verified." }] }, {}).articles[0].pramaan, "Verified.");
  assert.deepEqual(payload.leftOut.map(story => story.url), ["https://example.com/3"]);
  assert.deepEqual(payload.statuses, [{ source: "NSE", group: "filings", available: true }, { source: "BBC Business", group: "world", available: false }]);
});

test("a new PRAMAAN result reaches a story that was saved earlier", () => {
  const saved = { title: "Rates cut", url: "https://example.com/1", source: "Mint", group: "channels", publishedAt: "2026-12-24T10:00:00.000Z", symbols: [], links: [] };
  assert.equal(combineArticles([saved, { ...saved, pramaan: "Verified." }])[0].pramaan, "Verified.");
  assert.equal(combineArticles([{ ...saved, pramaan: "Verified." }, saved])[0].pramaan, "Verified.");
  assert.equal(savedArticles([{ ...saved, pramaan: "Verified." }])[0].pramaan, "Verified.");
});

test("a news section opens on its latest day with stories", async () => {
  const { latestDay } = await import("../web/model.mjs");
  const rows = [{ publishedAt: "2026-12-24T19:00:00Z" }, { dateOnly: "2026-12-20" }, { publishedAt: "2026-12-30T00:00:00Z" }];
  assert.equal(latestDay(rows, "2026-12-26"), "2026-12-25");
  assert.equal(latestDay([], "2026-12-26"), "2026-12-26");
});

test("the news summary uses the shortest recent period that has stories", async () => {
  const { checkedSummary } = await import("../web/model.mjs");
  const now = Date.parse("2026-12-26T12:00:00Z");
  const rows = [["2026-12-26T10:00:00Z", "published"], ["2026-12-26T09:00:00Z", "off_topic"], ["2026-12-26T08:00:00Z", "fake"], ["2026-12-24T09:00:00Z", "unsure"]];
  assert.deepEqual(checkedSummary(rows, now), { days: 1, total: 3, published: 1, unsure: 0, fake: 1, other: 1 });
  assert.equal(checkedSummary(rows.slice(3), now).days, 3);
  assert.equal(checkedSummary([], now), null);
});

test("TARKA's rating reaches the page and survives a later copy without one", async () => {
  const { marketPayload } = await import("../scripts/publish.mjs");
  const rating = { tarka: "Matters. Why.", tarkaVerdict: "Matters", tarkaSize: "about 56 NIFTY points" };
  const item = { title: "A", summary: "", url: "https://example.com/t", source_name: "BBC", published: "2026-12-24T05:00:00Z", found: "2026-12-24T06:00:00Z", also: [], score: 75, reasons: ["x"], status: "published" };
  const view = { last_refresh: { at: "2026-12-24T06:00:00Z", sources: {} }, settings: { sources: [], team: "our team" }, items: [{ ...item, ...rating }] };
  assert.equal(marketPayload(view, {}).articles[0].tarkaSize, rating.tarkaSize);
  assert.equal("tarka" in marketPayload({ ...view, items: [item] }, {}).articles[0], false);
  const saved = { ...seedArticles[0], ...rating };
  assert.equal(savedArticles([saved])[0].tarkaVerdict, "Matters");
  assert.equal(combineArticles([saved, seedArticles[0]])[0].tarkaVerdict, "Matters");
  assert.equal(combineArticles([saved, { ...saved, tarkaVerdict: "Watch" }])[0].tarkaVerdict, "Watch");
});

test("the morning summary covers the time from the last close to the next opening", async () => {
  const { openingWindow } = await import("../web/model.mjs");
  const days = now => { const { closed, day } = openingWindow(new Date(now)); return [closed, day]; };
  assert.deepEqual(days("2026-12-26T12:00:00+05:30"), ["2026-12-24", "2026-12-28"]); // after the Christmas holiday
  assert.deepEqual(days("2026-12-28T15:29:59+05:30"), ["2026-12-24", "2026-12-28"]);
  assert.deepEqual(days("2026-12-28T15:30:00+05:30"), ["2026-12-28", "2026-12-29"]);
  assert.equal(openingWindow(new Date("2026-12-28T08:00:00+05:30")).to, Date.parse("2026-12-28T03:45:00Z"));
});

test("the morning summary takes the largest stories rated Matters", async () => {
  const { morningStories, openingWindow } = await import("../web/model.mjs");
  const span = openingWindow(new Date("2026-12-28T08:00:00+05:30"));
  const row = (title, points, more) => ({ title, tarkaVerdict: "Matters", tarkaSize: `about ${points} NIFTY points`, publishedAt: "2026-12-26T05:00:00Z", ...more });
  const found = morningStories([row("small", 40), row("large", 60), row("bank", 90, { tarkaSize: "about 90 Bank Nifty points" }),
    row("before the close", 99, { publishedAt: "2026-12-24T09:59:00Z" }), row("after the opening", 99, { publishedAt: "2026-12-28T03:46:00Z" }),
    row("watch", 99, { tarkaVerdict: "Watch" }), row("not rated", 99, { tarkaVerdict: undefined }),
    row("old date", 99, { publishedAt: undefined, dateOnly: "2026-12-23", collectedAt: "2026-12-26T05:00:00Z" }),
    row("date", 50, { publishedAt: undefined, dateOnly: "2026-12-26", collectedAt: "2026-12-26T05:00:00Z" })], span, 3);
  assert.deepEqual(found.stories.map(item => item.title), ["large", "date", "small"]);
  assert.deepEqual([found.more, found.watch], [1, 1]);
});

test("the page and TARKA know the same market holidays", async () => {
  const { holidays } = await import("../web/model.mjs");
  const { readFile } = await import("node:fs/promises");
  assert.deepEqual(holidays, JSON.parse(await readFile("../tarka/config/settings.json", "utf8")).holidays);
});

test("the NSE's daily files are asked for at most every 30 minutes", async () => {
  const { resting } = await import("../scripts/publish.mjs");
  const now = Date.parse("2026-12-28T10:30:00Z");
  assert.equal(resting("2026-12-28T10:15:00Z", now), true);
  assert.equal(resting("2026-12-28T10:00:00Z", now), false);
  assert.equal(resting(undefined, now), false);
});
