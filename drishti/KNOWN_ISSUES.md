# Known issues

- **Three of SANKALAN's websites do not answer DRISHTI, and do answer SANKALAN's reader.** On 2026-12-26 Business
  Standard and BSE answered DrishtiBot with 403, and NSE did not answer in time. SANKALAN's own reader got stories from
  all three on the same computer. The cause was not investigated, because trying other names or headers until one gets
  in would be going around a refusal. So DRISHTI must not replace SANKALAN's reader for these three.
- Economic Times and Moneycontrol could not be tried: the network where this was built does not allow them. CNBC answered 403 to both readers.
- NSE let its robots.txt be read but never sent its list of announcements. The JSON reader
  was tested with made-up announcements in NSE's form, not with NSE's own.
- The ECB's list of publications stays empty in the browser, although its data arrives. Its feed works.
- The Federal Reserve's list is read, but without the dates. Its feed has them.
- Three of the ten latest SEBI notices are scanned PDFs, which cannot be read.
- Texts from PDFs keep the page's own order of lines, so headers in two languages and columns can be mixed.
- A text taken from the page data (JSON-LD) can lose its paragraph breaks, as on Business Today: "report.The". No words are lost.
- A headline of three words or fewer can be missed in a plain list without headings.
- When a page has no clear heading, the title can be the page title, with the website's name in it.
- The Docker image was not built (no Docker service was available), and nothing was run on Windows, including the browser
  part with Edge. CI is written for Windows and Linux, and has not run.
- The labelled pages are short and were written by the author of the rules. See BENCHMARKS.md.
