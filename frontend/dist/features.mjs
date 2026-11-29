import { companyMap, nseCompanyUrl, publicationRecords, publicationWindow, sources } from "./data.mjs";

export function sourcePages(item) {
  const company = companyMap.get(item.symbol);
  if (company) {
    return publicationRecords(item).map(record => ({
      ...record,
      label: record.key === "NSE" ? "NSE company filings" : "BSE corporate announcements",
      url: record.key === "NSE" ? nseCompanyUrl(company.symbol) : sources.BSE.url
    }));
  }

  const publisher = sources[item.source];
  return [{
    ...publicationRecords(item)[0],
    label: item.topic === "Market operations" ? item.source + " circulars" : publisher.name,
    url: (item.topic === "Market operations" && publisher.circulars) || publisher.url
  }];
}

export function featureRecord(item, reviewed = false) {
  const company = companyMap.get(item.symbol);
  return {
    record_id: item.id,
    headline: item.title,
    event_type: item.topic,
    record_type: company ? "company_filing" : "official_release",
    publishers: (item.venues || [item.source]).join(" | "),
    published_at_ist: item.day + "T" + item.time + ":00+05:30",
    publication_window: publicationWindow(item.day, item.time),
    company: company?.name || "",
    symbol: company?.symbol || "",
    company_category: company?.category || "",
    summary: item.summary,
    source_urls: sourcePages(item).map(source => source.url).join(" | "),
    source_publication_times_ist: publicationRecords(item).map(source => source.key + " " + source.day + "T" + source.time + ":00+05:30").join(" | "),
    source_link_type: "publication_portal",
    review_status: reviewed ? "reviewed" : "pending",
    sample: true
  };
}

export function featureCsv(items, reviewed) {
  if (!items.length) return "";
  const records = items.map(item => featureRecord(item, reviewed.has(item.id)));
  const fields = Object.keys(records[0]);
  const quote = value => '"' + String(value ?? "").replaceAll('"', '""') + '"';
  return [fields.join(","), ...records.map(record => fields.map(field => quote(record[field])).join(","))].join("\r\n");
}
