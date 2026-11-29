import { test } from "node:test";
import assert from "node:assert/strict";
import { companies, companyMap, edition, filings, inSampleIndex, officialItems, previousDate, publicationRecords, publicationWindow } from "../dist/data.mjs";
import { featureCsv, featureRecord, sourcePages } from "../dist/features.mjs";

test("publication windows use the date and both IST boundaries", () => {
  assert.equal(publicationWindow(previousDate, "16:00"), null);
  assert.equal(publicationWindow(previousDate, "16:01"), "overnight");
  assert.equal(publicationWindow(edition, "00:00"), "overnight");
  assert.equal(publicationWindow(edition, "08:59"), "overnight");
  assert.equal(publicationWindow(edition, "09:00"), "session");
  assert.equal(publicationWindow(edition, "16:00"), "session");
  assert.equal(publicationWindow(edition, "16:01"), null);
  assert.equal(publicationWindow("2026-11-28", "08:59"), null);
  assert.ok([...officialItems, ...filings].every(item => publicationWindow(item.day, item.time)));
});

test("company coverage and stories use one entry per symbol or filing ID", () => {
  assert.equal(companyMap.size, companies.length);
  assert.equal(new Set([...officialItems, ...filings].map(item => item.id)).size, officialItems.length + filings.length);
  assert.equal(companyMap.get("HDFCBANK").page, "banks");
  const dixon = filings.filter(item => item.symbol === "DIXON");
  assert.equal(dixon.length, 1);
  assert.deepEqual(dixon[0].venues, ["NSE", "BSE"]);
  assert.equal(sourcePages(dixon[0]).length, 2);
  assert.deepEqual(publicationRecords(dixon[0]).map(({ key, time }) => [key, time]), [["NSE", "08:15"], ["BSE", "08:18"]]);
  assert.equal(inSampleIndex(companyMap.get("HINDALCO")), true);
  assert.equal(inSampleIndex(companyMap.get("DIXON")), false);
});

test("CSV preserves timestamps, source provenance, sample labels and review status", () => {
  const item = { ...filings[0], title: 'Sample, with "quotes"' };
  const record = featureRecord(item, true);
  assert.match(record.published_at_ist, /\+05:30$/);
  assert.match(record.source_urls, /symbol=HINDALCO/);
  assert.equal(record.source_link_type, "publication_portal");
  assert.equal(record.review_status, "reviewed");
  assert.equal(record.sample, true);
  const csv = featureCsv([item, officialItems[0]], new Set([item.id]));
  assert.match(csv, /"Sample, with ""quotes"""/);
  assert.match(csv, /"reviewed","true"\r\n/);
  assert.match(csv, /"pending","true"$/);
  assert.equal(featureCsv([], new Set()), "");
});
