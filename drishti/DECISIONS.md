# Decisions

1. **Values come only from places.** See ARCHITECTURE.md. It makes evidence complete by construction.
2. **Rules before models.** Static rules answer in about a millisecond, are free and repeatable, and set the baseline
   that a model must beat before it is added.
3. **An unstated time zone stays unstated.** SANKALAN assumes Indian time for Indian hosts. DRISHTI reports the gap.
4. **An update time is not a publication time.** This includes Atom's `updated`.
5. **robots.txt is always followed, also for feeds.** Errors on the server's side and 429 mean "no"; other 4xx mean
   "no rules" (RFC 9309, stricter for 429).
6. **No kept connections.** Connections go to IP addresses, and a kept one could be reused for another name at the same
   address. The cost is one handshake per request, which the one-second interval hides.
7. **No cookies.** Some websites may need them. Isolation matters more until the browser phase.
8. **`confidence` is null.** Agreement between methods is reported as what it is.
9. **A website that refuses DrishtiBot is reported as blocked.** The name is not changed to get in.
10. **The browser gets no network.** Blocking bad requests one by one would leave ways out. Instead nothing works except
    what DRISHTI fetches itself. The cost: pages that need POST or cookies stay incomplete.
11. **A PDF's own properties are not evidence of its publication date.** They say when the file was made.
12. **A short text in a feed is a summary.** It counts as the article only when it is long and not cut off.
13. **Files only, no Git history.** The owner asked for no commits without approval.
