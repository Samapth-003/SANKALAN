# Sankalan

A private market reference, news collector and trading journal for Indian markets.

This was the page online until 26 December 2026. It is still published at https://samapth-003.github.io/SANKALAN/earlier/. The page now is in `sankalan-2.1`.

## Run locally

Run `npm run dev` with Node.js 22 or higher, then open [http://localhost:4173](http://localhost:4173). Run `npm test` for time, feed parser, index and calendar checks. The server also accepts connections from your home network, so a phone can open `http://<computer address>:4173`. The app has no package dependencies. `npm run build` embeds the browser files in the Sites Worker entrypoint.

## Source data

The market page shows dated observations from the U.S. Treasury, EIA, ECB or FRED. USD/INR is calculated from the ECB’s published USD and INR reference rates when those observations are more recent. Its clocks use Asia/Kolkata and America/New_York. Refresh requests the latest public feed entries and quotes. Sources that only provide a publication date are shown separately from the timed sessions. The server briefly caches public feed results. The browser keeps a limited article archive across refreshes.

The market-session categories use the publication date and time in IST. Pre-market covers midnight to 8:29 AM. Present market covers 8:30 AM through 3:30 PM. Post-market covers the time after 3:30 PM until midnight. These are research categories and apply to each selected calendar date.

The three index views ship dated membership rosters and provide links to the index publishers. Mid-cap and small-cap lists are curated research coverage. Live items depend on what publishers return through their public feeds.

## Profit & Loss Calendar

Add gains as positive INR amounts and losses as negative amounts. You can record multiple entries per day, and edit or delete each entry. The app uses integer paise for monthly totals. Entries stay in the same browser profile and can be exported as CSV.

## Market trends and heatmap

The homepage charts daily EIA Brent spot prices and U.S. Treasury 1-, 2-, and 3-year par yields. The range selector changes the comparison interval. Hover over the chart or use the date slider to inspect published values. Changes are shown as percentages for Brent and basis points for yields.

Open **Other → EEP Factor Heap** to view the official TradingView S&P 500 widget or the NIFTY 500 map. The NIFTY 500 map combines NSE Indices membership and NSE's final equity closing report. Tiles show the percentage change from the prior close by industry. If NSE is unavailable, the app labels the date of the saved closing snapshot.

### Sector maps and article times

The NIFTY and SENSEX menus link to separate sector maps. Each map uses the app's index roster and the final NSE closing report. The SENSEX map values refer to the constituents' NSE listings. Maps update independently of the homepage quotes and use the latest dated closing report available. Sectors can be ordered alphabetically or by the simple average move of their displayed companies.

Article cards show the publisher, distributor where applicable, and publication time converted to IST with the reported precision. The detail view includes the original source timestamp. NSE filings use the exchange broadcast timestamp and show receipt separately when provided. Entries with a missing publication time stay outside the timed trading sessions.
