import { test } from "node:test";
import assert from "node:assert/strict";
import { catalogue, indexes, seedArticles } from "../web/market-data.mjs";
import { combineArticles, dateIsValid, dayArticles, inIndia, ledgerSummary, paise } from "../web/model.mjs";
import { readEcb, readEia, readFeed, readFred, readTreasury } from "../worker/collect.mjs";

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
