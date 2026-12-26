# Security

Report a problem privately to the repository's owner, not in a public issue.

## Threat model

Everything that a website sends is untrusted: addresses, headers, markup, text and dates. What must be protected is
the computer and network where DRISHTI runs, its owner's credentials, the websites it visits, and the truth of results.

| Threat | Protection | What remains |
|---|---|---|
| Requests into the private network (SSRF) | All addresses of a host must be public, including IPv4 inside IPv6. Allowed ports only. | None known for direct connections |
| DNS that changes its answer after the check | The connection goes to the checked address, and the certificate is checked for the name | Behind a proxy, the proxy looks names up, so this check is weaker there |
| Unsafe redirects | Every hop passes the same checks and robots.txt; no step from https to http; five at most | |
| Instructions hidden in pages (prompt injection) | No language model reads pages. Text hidden by its own markup is dropped. Page text can never start a request, except links to stories, up to `details`. | Text hidden by a separate stylesheet is not noticed |
| Leaked credentials | None are sent or kept. Cookies are dropped. Addresses with passwords are refused. Tokens in addresses are hidden in logs and errors. | A result's `requested_url` is returned as given |
| Scripts of websites, in the browser | The browser has no network: names do not resolve, and DRISHTI fetches each allowed file itself, by GET, with all checks. New browser for each page, no cookies, no service workers, none of this program's environment variables. One test tries eleven ways out. Another shows that WebSockets get out when the block on names is removed, and do not when it is there. | A flaw in the browser itself. Its sandbox is on, except when the program runs as root on Linux: do not do that with untrusted pages |
| Endless or huge answers | Limits on decoded size, time per download, time and requests per task | One 64 KiB piece of compressed data is unpacked before it is counted |
| Files that attack the parser | Entities are not resolved, external files are not loaded, feeds that define entities are refused | Relies on libxml2 and PDFium, which run inside this program; keep `lxml` and `pypdfium2` up to date |
| Too much load on a website | One request per second to a host, or slower when robots.txt asks; `Retry-After` is followed | Per `Drishti` instance, not shared between programs |
| Made-up values | Every value is derived again from its evidence | The website itself can be wrong: evidence shows what was said, not that it is true |

`DRISHTI_ALLOW_PRIVATE_NETWORK` turns the first protection off. It is for tests.
DRISHTI identifies itself as `DrishtiBot`. Do not change the name to get around a website's refusal.
