# What version 0.2 can and cannot read

DRISHTI does not work on every website, and does not claim to.

| Content | State |
|---|---|
| RSS 0.9x, 1.0, 2.0 and Atom | Works |
| Article pages: JSON-LD, meta elements, plain HTML, old table layouts | Works; see BENCHMARKS.md |
| Full article text, with rows of data tables | Works; see BENCHMARKS.md |
| Listing pages: headings, cards, tables, plain lists, dated groups | Works; needs headlines of about four words or more |
| Labelled values in definition lists, two-column tables and label/value pairs | Works when the label is stated once |
| Opening listed stories, one level deep, also when they are PDFs or show one | Works, only as many as `--details` allows |
| JSON lists and single objects; CSV | Works; field names must be in English or asked for by name |
| Pages built by JavaScript | Works for many; not when the page needs POST requests, cookies, frames or a click |
| PDF with text | Text, title by letter size, date when it stands alone on a line. Tables come as lines of text |
| PDF that holds pictures (scans) | Reported, not read |
| Dates in English, ISO and e-mail form; 21/12/2026 | Works |
| Dates in Hindi and other languages, "2 hours ago", 03/04/2026 | Reported as missing, on purpose |
| Web tables with several columns, as data | Not yet |
| Following menus, tabs and next pages | Not yet |
| Filtering by topic or period | Not yet: a warning says it was not applied |
| Logins, CAPTCHAs, paywalls | Never bypassed |
