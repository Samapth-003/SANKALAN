# Sankalan

A private market reference, news collector and trading journal for Indian markets.

## Run locally

Run `npm run dev` with Node.js 22 or higher, then open [http://localhost:4173](http://localhost:4173). Run `npm test` for time, feed parser, index and calendar checks. The app has no package dependencies. `npm run build` embeds the browser files in the Sites Worker entrypoint.

## Source data

The market page shows observation dates from FRED or dated reference quotes. Its clocks use Asia/Kolkata and America/New_York. Refresh requests the latest public feed entries and quotes. Sources that only provide a publication date are shown separately from the timed sessions. The server briefly caches public feed results. The browser keeps a limited article archive across refreshes.

The market-session categories use the publication date and time in IST. Pre-market covers midnight to 8:29 AM. Present market covers 8:30 AM through 3:30 PM. Post-market covers the time after 3:30 PM until midnight. These are research categories and apply to each selected calendar date.

The three index views ship dated membership rosters and provide links to the index publishers. Mid-cap and small-cap lists are curated research coverage. Live items depend on what publishers return through their public feeds.

## Profit & Loss Calendar

Add gains as positive INR amounts and losses as negative amounts. You can record multiple entries per day and edit each entry. The app uses integer paise for monthly totals. Entries stay in the same browser profile and can be exported as CSV.
