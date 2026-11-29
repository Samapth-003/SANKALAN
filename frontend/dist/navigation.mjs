import { categoryNames, pages, windows } from "./data.mjs";

const pageLink = (key, href = "#" + key) => [pages[key].name, href, pages[key].subtitle];

const companyGroups = [
  ["NIFTY", "nifty", "Company filings", "Read exchange disclosures for tracked NSE companies."],
  ["SENSEX", "sensex", "BSE filings", "Find announcements by their BSE publication time."],
  ["Bank Nifty", "banks", "Bank disclosures", "Read bank filings and RBI releases together."]
];

const companies = companyGroups.map(([label, key, filings, description]) => ({
  label,
  links: [
    pageLink(key, `#${key}/directory`),
    [filings, `#${key}/filings`, description]
  ]
}));

const publicationLinks = windows.map(({ id, name, time }) => [name, `#news/feed/${id}`, time + " IST"]);

export const navigation = {
  news: {
    label: "News",
    groups: [
      { label: "Indian market", links: [pageLink("news"), pageLink("official")] },
      { label: "Publication windows", links: publicationLinks }
    ]
  },
  us: {
    label: "Us",
    groups: [{
      label: "About SANKALAN",
      description: "SANKALAN is a private workspace for following Indian-market news, exchange filings and official releases.",
      links: [pageLink("sources")]
    }]
  },
  category: {
    label: "Category",
    groups: [
      ...companyGroups.slice(0, 2).map(([name, key]) => ({
        label: name + " by market cap",
        links: ["large", "mid", "small"].map(cap => [
          categoryNames[cap], `#${key}/directory/all/${cap}`, `Browse ${name} coverage in this size group.`
        ])
      })),
      { label: "Bank categories", links: ["public", "private"].map(key => [categoryNames[key], `#banks/directory/all/${key}`]) },
      { label: "Publication windows", links: publicationLinks }
    ]
  },
  companies: { label: "Companies", groups: companies },
  research: {
    label: "Company Research",
    groups: [
      { label: "Exchange filings", links: companyGroups.map(([, key, title, description]) => [title, `#${key}/filings`, description]) },
      { label: "Review and export", links: [pageLink("review"), pageLink("sources")] }
    ]
  }
};

export function menuForRoute({ page, view, category }) {
  if (page === "news" || page === "official") return "news";
  if (page === "review" || (page !== "sources" && view === "filings")) return "research";
  if (page === "sources") return "us";
  return category ? "category" : "companies";
}
