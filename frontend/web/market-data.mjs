import { directoryRows } from "./directory.mjs";

export const quotes = [
  ["DCOILBRENTEU", "Brent crude", "USD / barrel · spot", "$", "", 91.8, "2026-11-24", "https://www.eia.gov/dnav/pet/hist/RBRTED.htm"],
  ["DGS1", "U.S. Treasury 1Y", "Constant maturity", "", "%", 4.61, "2026-11-27", "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve"],
  ["DGS5", "U.S. Treasury 5Y", "Constant maturity", "", "%", 4.74, "2026-11-27", "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve"],
  ["DGS10", "U.S. Treasury 10Y", "Constant maturity", "", "%", 4.94, "2026-11-27", "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve"],
  ["DEXINUS", "USD/INR", "Rupees per U.S. dollar", "₹", "", 92.99, "2026-11-27", "https://www.reuters.com/world/india/rupee-rally-faces-oil-test-inflows-positive-sentiment-provide-cushion-2026-11-27/"]
];

export const feeds = [
  { name: "CNBC U.S.", group: "us", url: "https://www.cnbc.com/id/15837362/device/rss/rss.html", page: "https://www.cnbc.com/us-market-news/" },
  { name: "CNBC World", group: "world", url: "https://www.cnbc.com/id/100727362/device/rss/rss.html", page: "https://www.cnbc.com/world/" },
  { name: "BBC Business", group: "world", url: "https://feeds.bbci.co.uk/news/business/rss.xml", page: "https://www.bbc.com/business" },
  { name: "Federal Reserve", group: "us", url: "https://www.federalreserve.gov/feeds/press_all.xml", page: "https://www.federalreserve.gov/newsevents/pressreleases.htm" },
  { name: "U.S. BLS", group: "us", url: "https://www.bls.gov/feed/bls_latest.rss", page: "https://www.bls.gov/bls/newsrels.htm" },
  { name: "U.S. BEA", group: "us", page: "https://www.bea.gov/news" },
  { name: "ECB", group: "world", url: "https://www.ecb.europa.eu/rss/press.html", page: "https://www.ecb.europa.eu/press/pr/date/html/index.en.html" },
  { name: "RBI", group: "government", publicationZone: "IST", url: "https://rbi.org.in/pressreleases_rss.xml", page: "https://www.rbi.org.in/scripts/FS_PressRelease.aspx" },
  { name: "Economic Times", group: "channels", url: "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", page: "https://economictimes.indiatimes.com/markets" },
  { name: "Business Standard", group: "channels", url: "https://www.business-standard.com/rss/markets-106.rss", page: "https://www.business-standard.com/markets" },
  { name: "Moneycontrol", group: "channels", url: "https://www.moneycontrol.com/rss/latestnews.xml", page: "https://www.moneycontrol.com/news/business/markets/" },
  { name: "India's News.Net", group: "channels", url: "https://feeds.indiasnews.net/rss/701ee96610c884a6", page: "https://www.indiasnews.net/category/breaking-business-news" },
  { name: "CNBC-TV18", group: "channels", page: "https://www.cnbctv18.com/market/" },
  { name: "Zee Business", group: "channels", page: "https://www.zeebiz.com/markets" },
  { name: "SEBI", group: "government", page: "https://www.sebi.gov.in/media-and-notifications.html" },
  { name: "PIB", group: "government", page: "https://www.pib.gov.in/AllRelease.aspx?lang=1&reg=1" },
  { name: "MoSPI", group: "government", page: "https://www.mospi.gov.in/press-release" },
  { name: "NSE", group: "filings", url: "https://www.nseindia.in/api/corporate-announcements?index=equities", page: "https://www.nseindia.in/companies-listing/corporate-filings-announcements", format: "nse" },
  { name: "BSE", group: "filings", url: "https://www.bseindia.com/data/xml/announcements.xml", page: "https://www.bseindia.com/corporates/ann.html" }
];

export const seedArticles = [
  ["Reuters", "us", "2026-11-30T01:44:46Z", "U.S. dollar nears a 20-month high ahead of jobs data", "The report tracks the dollar, tighter Fed expectations and U.S. labour-market figures due later in the week.", "https://www.reuters.com/world/africa/dollar-hovers-near-20-month-high-ai-rally-hawkish-fed-bets-2026-11-30/"],
  ["Reuters", "world", "2026-11-30T01:43:14Z", "Oil gains as traders weigh Middle East exports", "Brent and U.S. crude rose in early trading as the market assessed Middle East supply. Both benchmarks were still on track for a monthly decline.", "https://www.reuters.com/business/energy/oil-heads-first-monthly-loss-five-middle-east-exports-2026-11-30/"],
  ["Reuters", "channels", "2026-11-30T02:25:50Z", "Indian shares advance after a strong November", "The report covers the rise in Indian indexes, overseas fund flows, earnings and softer oil prices.", "https://www.reuters.com/world/india/indian-shares-may-open-higher-markets-head-best-month-six-years-2026-11-30/", [], ["nifty", "sensex"]],
  ["Moneycontrol", "channels", "2026-11-30T08:21:00+05:30", "GIFT Nifty points to a firm start for Indian equities", "The opening preview tracks Asian equities, Brent crude and expectations ahead of RBI policy and U.S. economic data.", "https://www.moneycontrol.com/news/business/markets/gift-nifty-rises-150-pts-signals-firm-start-for-sensex-nifty-asian-markets-rally-wall-street-rebounds-14091376.html", [], ["nifty", "sensex"]],
  ["Business Standard", "channels", "2026-11-30T10:25:00+05:30", "Bank buying helps lift the Sensex and NIFTY 50", "The report attributes the intraday rebound to buying in major bank stocks and foreign inflows.", "https://www.business-standard.com/markets/news/sensex-zooms-900pts-intraday-as-bank-stocks-record-fii-inflows-drive-gains-126113000227_1.html", [], ["nifty", "sensex", "banks"], "Updated"],
  ["PIB", "government", "2026-11-27T11:54:00+05:30", "MoSPI schedules GDP, IIP and services data briefing", "The official invitation schedules the briefing for 30 November at 4:30 PM IST. The invitation itself was published on 27 November.", "https://www.pib.gov.in/MediaInvitationShare.aspx?InvitationID=159438&lang=2&reg=48"]
].map(([source, group, stamp, title, summary, url, symbols = [], indexes = [], timeLabel = "Published"]) => ({
  source, group, title, summary, url, symbols, indexes,
  publisher: source === "PIB" ? "Ministry of Statistics & Programme Implementation (MoSPI)" : source,
  ...(timeLabel === "Updated"
    ? { updatedAt: new Date(stamp).toISOString() }
    : { publishedAt: new Date(stamp).toISOString(), publicationRaw: stamp, publicationPrecision: source === "Reuters" ? "second" : "minute" })
}));

const extraBanks = [
  ["BANKBARODA", "Bank of Baroda"], ["PNB", "Punjab National Bank"], ["CANBK", "Canara Bank"],
  ["UNIONBANK", "Union Bank of India"], ["BANKINDIA", "Bank of India"], ["IDFCFIRSTB", "IDFC FIRST Bank"],
  ["INDUSINDBK", "IndusInd Bank"], ["YESBANK", "YES Bank"], ["AUBANK", "AU Small Finance Bank"],
  ["BANDHANBNK", "Bandhan Bank"], ["J&KBANK", "Jammu & Kashmir Bank"], ["SOUTHBANK", "South Indian Bank"],
  ["BANKMAHA", "Bank of Maharashtra"], ["CENTRALBK", "Central Bank of India"], ["IOB", "Indian Overseas Bank"],
  ["UCOBANK", "UCO Bank"], ["PSB", "Punjab & Sind Bank"], ["DCBBANK", "DCB Bank"], ["CSBBANK", "CSB Bank"],
  ["DHANBANK", "Dhanlaxmi Bank"], ["TMB", "Tamilnad Mercantile Bank"], ["UJJIVANSFB", "Ujjivan Small Finance Bank"],
  ["EQUITASBNK", "Equitas Small Finance Bank"], ["JANA", "Jana Small Finance Bank"], ["UTKARSHBNK", "Utkarsh Small Finance Bank"],
  ["ESAFSFB", "ESAF Small Finance Bank"], ["SURYODAY", "Suryoday Small Finance Bank"], ["FINOPB", "Fino Payments Bank"],
  ["KTKBANK", "Karnataka Bank"], ["CITYUNION", "City Union Bank"]
];
const publicBanks = new Set("BANKBARODA PNB CANBK UNIONBANK BANKINDIA SBIN INDIANB BANKMAHA CENTRALBK IOB UCOBANK PSB".split(" "));
const existingBankSymbols = "HDFCBANK ICICIBANK SBIN AXISBANK KOTAKBANK FEDERALBNK INDIANB IDBI KARURVYSYA RBLBANK".split(" ");
export const bankSymbols = new Set([...existingBankSymbols, ...extraBanks.map(([symbol]) => symbol)]);
export const catalogue = [
  ...directoryRows.map(([symbol, name, exchange, cap, website]) => ({ symbol, name, exchange, cap, website })),
  ...extraBanks.map(([symbol, name]) => ({ symbol, name, exchange: "banks", cap: "" }))
].map(company => ({
  ...company,
  bank: bankSymbols.has(company.symbol) ? publicBanks.has(company.symbol) ? "public" : "other" : ""
}));

const sensex = directoryRows.slice(0, 30).map(([symbol]) => symbol);
const nifty = "ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJAJFINSV BAJFINANCE BEL BHARTIARTL BSE CIPLA COALINDIA DRREDDY EICHERMOT ETERNAL GRASIM HCLTECH HDFCBANK HDFCLIFE HINDALCO HINDUNILVR ICICIBANK INDIGO INFY ITC JIOFIN JSWSTEEL KOTAKBANK LT M&M MARUTI MAXHEALTH NESTLEIND NTPC ONGC POWERGRID RELIANCE SBILIFE SBIN SHRIRAMFIN SUNPHARMA TATACONSUM TATASTEEL TCS TECHM TITAN TMPV TRENT ULTRACEMCO".split(" ");
const banks = "AUBANK AXISBANK BANKBARODA CANBK FEDERALBNK HDFCBANK ICICIBANK IDFCFIRSTB INDUSINDBK KOTAKBANK PNB SBIN UNIONBANK YESBANK".split(" ");

export const indexes = {
  banks: { label: "Bank Nifty", symbols: banks, reference: "https://www.niftyindices.com/IndexConstituent/ind_niftybanklist.csv", date: "Saved index roster" },
  nifty: { label: "NIFTY 50", symbols: nifty, reference: "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv", date: "November 2026 roster" },
  sensex: { label: "SENSEX 30", symbols: sensex, reference: "https://www.bseindices.com/Downloads/Factsheet/Factsheet_BSESENSEX_Oct2026.pdf", date: "October 2026 roster, with the change of 21 December 2026" }
};

export const capGroups = [["large", "Large Cap"], ["mid", "Mid Cap"], ["small", "Small Cap"]];
export const macroLinks = [
  ["PPI", "https://www.bls.gov/news.release/ppi.nr0.htm"],
  ["CPI", "https://www.bls.gov/news.release/cpi.nr0.htm"],
  ["PCE", "https://www.bea.gov/data/personal-consumption-expenditures-price-index"],
  ["Federal Reserve", "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"]
];
