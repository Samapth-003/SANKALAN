import { test } from "node:test";
import assert from "node:assert/strict";
import { catalogue, indexes, seedArticles } from "../web/market-data.mjs";
import { combineArticles, dateIsValid, dayArticles, inIndia, ledgerSummary, paise } from "../web/model.mjs";
import { readFeed, readFred } from "../worker/collect.mjs";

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
