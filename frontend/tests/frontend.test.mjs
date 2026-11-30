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
