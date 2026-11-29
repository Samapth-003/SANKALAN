import { directoryRows } from "./directory.mjs";

export const edition = "2026-11-27";
export const previousDate = "2026-11-26";

export const pages = {
  news: { name: "News Desk", icon: "news", subtitle: "Review official updates and company filings in two publication windows." },
  official: { name: "Indian News", icon: "shield", subtitle: "Follow Indian regulators, government departments and exchange notices." },
  nifty: { name: "NIFTY Companies", icon: "activity", subtitle: "Browse the sample NIFTY coverage by size and open issuer and exchange sources." },
  sensex: { name: "SENSEX Companies", icon: "bars", subtitle: "Browse the sample SENSEX and wider BSE coverage by size and find official filings." },
  banks: { name: "Bank Nifty", icon: "bank", subtitle: "Find filings and issuer links for selected public- and private-sector banks." },
  review: { name: "Feature Review", icon: "review", subtitle: "Inspect the fields captured for each sample and export your review to CSV." },
  sources: { name: "Source Directory", icon: "link", subtitle: "Open publication pages from Indian regulators, government bodies and stock exchanges." }
};

export const windows = [
  { id: "overnight", name: "After hours", time: "After 4:00 PM to next day 9:00 AM", icon: "moon" },
  { id: "session", name: "Day session", time: "9:00 AM to 4:00 PM", icon: "sun" }
];

export const sources = {
  RBI: { name: "Reserve Bank of India", category: "Regulators", color: "mint", url: "https://www.rbi.org.in/scripts/FS_PressRelease.aspx", description: "Monetary policy, banking notices, liquidity operations and regulatory updates." },
  SEBI: { name: "Securities and Exchange Board of India", category: "Regulators", color: "lavender", url: "https://www.sebi.gov.in/sebiweb/home/HomeAction.do?doListing=yes&sid=6&smid=0&ssid=23", description: "Capital-market regulations, investor notices and regulatory announcements." },
  NSE: { name: "National Stock Exchange", category: "Exchanges", color: "sky", url: "https://www.nseindia.in/companies-listing/corporate-filings-announcements", description: "Company announcements and exchange disclosures, searchable by company or symbol." },
  BSE: { name: "BSE India", category: "Exchanges", color: "lavender", url: "https://www.bseindia.com/corporates/ann.html", description: "Corporate announcements, exchange filings and company disclosures." },
  PIB: { name: "Press Information Bureau", category: "Government", color: "amber", url: "https://www.pib.gov.in/AllRelease.aspx?lang=1&reg=1", description: "Official announcements from the Government of India and its ministries." },
  MoSPI: { name: "Ministry of Statistics and Programme Implementation", category: "Government", color: "amber", url: "https://www.mospi.gov.in/press-release", description: "Official statistical releases and updates on national data programmes." }
};
sources.NSE.circulars = "https://www.nseindia.in/resources/exchange-communication-circulars";
sources.BSE.circulars = "https://www.bseindia.com/markets/MarketInfo/NoticesCirculars.aspx";

export const categoryNames = {
  large: "Large-cap", mid: "Mid-cap", small: "Small-cap",
  private: "Private-sector banks", public: "Public-sector banks"
};

const existingBanks = {
  HDFCBANK: "private", ICICIBANK: "private", SBIN: "public", AXISBANK: "private",
  KOTAKBANK: "private", FEDERALBNK: "private", INDIANB: "public", IDBI: "private",
  KARURVYSYA: "private", RBLBANK: "private"
};
const additionalBanks = [
  ["BANKBARODA", "Bank of Baroda", "public", "https://www.bankofbaroda.in/"],
  ["PNB", "Punjab National Bank", "public", "https://www.pnbindia.in/"],
  ["CANBK", "Canara Bank", "public", "https://canarabank.com/"],
  ["UNIONBANK", "Union Bank of India", "public", "https://www.unionbankofindia.co.in/"],
  ["BANKINDIA", "Bank of India", "public", "https://bankofindia.co.in/"],
  ["IDFCFIRSTB", "IDFC FIRST Bank", "private", "https://www.idfcfirstbank.com/"],
  ["INDUSINDBK", "IndusInd Bank", "private", "https://www.indusind.com/"],
  ["YESBANK", "YES Bank", "private", "https://www.yesbank.in/"],
  ["AUBANK", "AU Small Finance Bank", "private", "https://www.au.bank.in/"],
  ["BANDHANBNK", "Bandhan Bank", "private", "https://bandhanbank.com/"],
  ["J&KBANK", "Jammu & Kashmir Bank", "private", "https://www.jkbank.com/"],
  ["SOUTHBANK", "South Indian Bank", "private", "https://www.southindianbank.com/"]
];

export const companies = [
  ...directoryRows.map(([symbol, name, page, category, site]) => {
    const bankCategory = existingBanks[symbol];
    return { symbol, name, page: bankCategory ? "banks" : page, category: bankCategory || category, site };
  }),
  ...additionalBanks.map(([symbol, name, category, site]) => ({ symbol, name, category, site, page: "banks" }))
];
export const companyMap = new Map(companies.map(company => [company.symbol, company]));

export const officialItems = [
  ["ind-1", "RBI", "Liquidity", previousDate, "18:10", "RBI releases the schedule for a variable rate repo auction", "The sample release sets out an auction window, settlement schedule and bidding instructions for eligible counterparties."],
  ["ind-2", "SEBI", "Regulation", previousDate, "20:05", "SEBI publishes a draft update to disclosure timelines", "The sample consultation outlines changes to when listed entities would submit certain material-event disclosures."],
  ["ind-3", "PIB", "Policy", edition, "07:30", "Finance Ministry outlines the agenda for an infrastructure review", "The sample bulletin covers the review timetable and the participating ministries."],
  ["ind-4", "NSE", "Market operations", edition, "08:45", "NSE circulates an update to the monthly derivatives calendar", "The sample circular shows how an exchange communicates a change in the timetable to members."],
  ["ind-5", "MoSPI", "Economic data", edition, "09:00", "MoSPI publishes a calendar for upcoming statistical releases", "The sample calendar lists publication dates for upcoming economic indicators and describes the data series covered."],
  ["ind-6", "BSE", "Market operations", edition, "10:35", "BSE issues a member notice on a settlement schedule change", "The sample notice identifies the settlement cycle affected and the corresponding operational timings."],
  ["ind-7", "SEBI", "Regulation", edition, "13:20", "SEBI opens a consultation on investor grievance reporting", "The sample paper invites comments on standardising how intermediaries report investor complaints."],
  ["ind-8", "RBI", "Liquidity", edition, "16:00", "RBI posts a snapshot of money market operations", "The sample note summarises the previous reporting period’s operations and outstanding liquidity positions."]
].map(([id, source, topic, day, time, title, summary]) => ({ id, source, topic, day, time, title, summary }));

// A shared disclosure ID lets both exchange destinations resolve to the same entry.
const companyItems = [
  ["co-1", "HINDALCO", "Business update", previousDate, "17:50", "Hindalco files an update on a downstream expansion", "The filing scenario describes a project milestone and plans for the next phase.", ["NSE", "BSE"]],
  ["co-2", "DIXON", "Order win", edition, "08:15", "Dixon reports a new electronics manufacturing agreement", "The fixture illustrates an order announcement with scope and expected delivery milestones.", ["NSE", "BSE"]],
  ["co-3", "SONACOMS", "Board meeting", previousDate, "19:40", "Sona Comstar publishes a board meeting notice", "The agenda in this example includes a recurring operating review.", ["NSE"]],
  ["co-4", "ADANIENT", "Business update", edition, "11:25", "Adani Enterprises shares a project commissioning update", "The sample filing outlines the stage reached and the remaining commissioning steps.", ["NSE", "BSE"]],
  ["co-5", "COFORGE", "Order win", edition, "14:10", "Coforge files an update on a technology services agreement", "The sample disclosure describes the service areas covered by a multi-year agreement.", ["NSE"]],
  ["co-6", "CUPID", "Board meeting", edition, "10:30", "Cupid files the agenda for a board meeting", "The illustrative filing lists the meeting date and items for consideration.", ["NSE", "BSE"]],
  ["co-7", "RELIANCE", "Business update", previousDate, "17:35", "Reliance Industries files a capital expenditure update", "The sample disclosure illustrates an update to the timetable for a capital investment programme.", ["NSE", "BSE"]],
  ["co-8", "BHEL", "Order win", previousDate, "19:15", "BHEL files a notice of a power equipment order", "The fixture includes the project scope and an indicative delivery schedule.", ["BSE", "NSE"]],
  ["co-9", "WELCORP", "Order win", edition, "08:40", "Welspun Corp reports an update to its order book", "The sample shows how an issuer can describe product scope and expected execution timing.", ["BSE"]],
  ["co-10", "TCS", "Business update", edition, "10:05", "TCS publishes a note on a technology services partnership", "The example describes the programme scope and planned implementation phases.", ["NSE", "BSE"]],
  ["co-11", "POWERINDIA", "Board meeting", edition, "12:45", "Hitachi Energy India publishes a board meeting intimation", "The fixture includes the meeting schedule and agenda.", ["BSE"]],
  ["co-12", "ASTERDM", "Business update", edition, "15:10", "Aster DM Healthcare files a hospital expansion update", "The sample filing tracks approvals and construction milestones.", ["BSE", "NSE"]],
  ["co-13", "HDFCBANK", "Business update", previousDate, "18:25", "HDFC Bank publishes an update on its branch network", "This fixture describes branch additions and the regions included in the rollout.", ["NSE", "BSE"]],
  ["co-14", "SBIN", "Capital raising", previousDate, "21:10", "State Bank of India files a notice on a proposed bond issue", "The sample describes the kind of terms an issuer may include before a proposed issue.", ["NSE", "BSE"]],
  ["co-15", "ICICIBANK", "Board meeting", edition, "08:25", "ICICI Bank publishes a board meeting schedule", "The fixture shows an advance notice with the agenda and meeting date.", ["NSE"]],
  ["co-16", "BANKBARODA", "Capital raising", edition, "10:20", "Bank of Baroda files an update on debt issuance", "The illustrative disclosure sets out a timetable and approval status.", ["BSE", "NSE"]],
  ["co-17", "FEDERALBNK", "Business update", edition, "13:05", "Federal Bank files an operating update", "The example describes how a bank might present preliminary deposit and advance trends.", ["NSE"]],
  ["co-18", "INDIANB", "Board meeting", edition, "15:30", "Indian Bank publishes a notice of a committee meeting", "The sample sets out the committee date and subject for review.", ["NSE", "BSE"]]
];

export const filings = companyItems.map(([id, symbol, topic, day, time, title, summary, venues]) => ({
  id, symbol, topic, day, time, title, summary, venues, source: venues[0], page: companyMap.get(symbol).page
}));

export function publicationWindow(day, time) {
  if (day === edition && time >= "09:00" && time <= "16:00") return "session";
  if ((day === previousDate && time > "16:00") || (day === edition && time < "09:00")) return "overnight";
  return null;
}

export function nseCompanyUrl(symbol) {
  const url = new URL(sources.NSE.url);
  url.searchParams.set("symbol", symbol);
  url.searchParams.set("tabIndex", "equity");
  return url.href;
}

export const indexReferences = {
  nifty: { label: "NIFTY 50 factsheet", url: "https://www.niftyindices.com/Factsheet/ind_nifty50.pdf" },
  sensex: { label: "BSE SENSEX factsheet", url: "https://www.bseindices.com/Downloads/Factsheet/Factsheet_BSESENSEX_Oct2026.pdf" },
  banks: { label: "NIFTY Bank factsheet", url: "https://www.niftyindices.com/Factsheet/ind_nifty_bank.pdf" }
};

// The directory contains a sample of the indices and broader exchange coverage.
const nifty50Sample = new Set([
  "HINDALCO", "SHRIRAMFIN", "JSWSTEEL", "BAJAJ-AUTO", "GRASIM", "COALINDIA",
  "ADANIENT", "EICHERMOT", "NESTLEIND", "ONGC", "APOLLOHOSP", "SBILIFE",
  "CIPLA", "DRREDDY", "TATACONSUM", "HDFCLIFE"
]);
const bankIndexSample = new Set([
  "HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "FEDERALBNK",
  "BANKBARODA", "PNB", "CANBK", "IDFCFIRSTB", "INDUSINDBK", "AUBANK"
]);

export function inSampleIndex(company) {
  if (company.page === "nifty") return nifty50Sample.has(company.symbol);
  if (company.page === "sensex") return company.category === "large";
  return bankIndexSample.has(company.symbol);
}

export const researchNotes = {
  "ind-1": "Check the auction size and maturity against the previous operation to put the liquidity change in context.",
  "ind-2": "Check which entities and types of disclosure the proposal covers, and when the consultation closes.",
  "ind-3": "Check whether the agenda names specific projects, agencies or spending decisions.",
  "ind-4": "Check which contracts and dates the exchange notice changes.",
  "ind-5": "Note the release dates of the indicators you follow and check for schedule revisions.",
  "ind-6": "Check which settlement cycle and instruments the notice applies to.",
  "ind-7": "Check which intermediaries would report additional information and what the proposed deadlines are.",
  "ind-8": "Compare the net position with the previous report and check which operations contributed to the change.",
  "co-2": "Check the order value, contract duration and whether the issuer disclosed a delivery schedule.",
  "co-7": "Check whether the timeline or capital commitment changed from the previous company disclosure.",
  "co-14": "Check the proposed issue size, tenure, instrument and whether the filing records an approval."
};

const topicNotes = {
  "Order win": "Check order value, execution period and any conditions disclosed by the company.",
  "Board meeting": "Check the agenda and meeting date, then look for an outcome filing.",
  "Business update": "Compare the milestone in this update with the company’s most recent prior disclosure.",
  "Capital raising": "Check the instrument, expected timetable and approval status."
};
export function researchNote(item) {
  return researchNotes[item.id] || topicNotes[item.topic];
}

const secondaryGapMinutes = {
  "co-1": 6, "co-2": 3, "co-4": 11, "co-6": 8, "co-7": 4, "co-8": 2,
  "co-10": 7, "co-12": 5, "co-13": 14, "co-14": 9, "co-16": 3, "co-18": 6
};

export function publicationRecords(item) {
  return (item.venues || [item.source]).map((key, index) => {
    if (index === 0) return { key, day: item.day, time: item.time, first: true };
    // The second exchange has its own sample publication time.
    const timestamp = Date.parse(item.day + "T" + item.time + ":00Z") + secondaryGapMinutes[item.id] * 60_000;
    const local = new Date(timestamp).toISOString();
    return { key, day: local.slice(0, 10), time: local.slice(11, 16), first: false };
  });
}
