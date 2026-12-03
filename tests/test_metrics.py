from datetime import date, datetime, timezone
from threading import Event
import time
import unittest
from unittest.mock import patch

from sankalan.metrics import (
    FED, H15, ICE_BRENT, METRICS, TREASURY_XML, TRADINGVIEW_BRENT,
    MarketCache, Published, fetch_observations, parse_treasury, parse_usdinr, parse_yields,
)

TODAY = date(2026, 12, 3)
NOW = datetime(2026, 12, 3, 13, tzinfo=timezone.utc)


class MarketTests(unittest.TestCase):
    def test_filter_treasury_columns_dates_and_missing_values(self):
        data = b"""<table>
        <tr><th>Instruments</th><th>2026Dec3</th><th>2026 Dec 2</th><th>2026Dec4*</th></tr>
        <tr><td>1-year</td><td>27</td><td>27</td><td>27</td></tr>
        <tr><td>Treasury constant maturities</td></tr><tr><td>Nominal 9</td></tr>
        <tr><td>1-year</td><td>4.4</td><td>4.1</td><td>10</td></tr>
        <tr><td>2-year</td><td>.</td><td>4.2</td><td>20</td></tr>
        <tr><td>3-year</td><td>NaN</td><td>4.3</td><td>30</td></tr>
        <tr><td>5-year</td><td>0</td><td>4.4</td><td>40</td></tr>
        <tr><td>10-year</td><td>6.0</td><td>4.5</td><td>50</td></tr>
        <tr><td>Inflation indexed 10</td></tr>
        <tr><td>5-year</td><td>1000</td><td>1000</td><td>1000</td></tr></table>"""
        expected = {"treasury1y": (TODAY, 4.4), "treasury2y": (date(2026,12,2), 4.2),
                    "treasury3y": (date(2026,12,2), 4.3), "treasury5y": (TODAY, 0.0),
                    "treasury10y": (TODAY, 6.0)}
        self.assertEqual(parse_yields(data, TODAY), expected)
        with self.assertRaises(ValueError):
            parse_yields(b"<html>Blocked</html>", TODAY)

    def test_treasury_atom_uses_nominal_constant_maturity_fields_only(self):
        atom = b"""<?xml version="1.0"?>
        <feed xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices"
              xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"
              xmlns="http://www.w3.org/2005/Atom">
         <title>DailyTreasuryYieldCurveRateData</title>
         <entry><content><m:properties><d:NEW_DATE>2026-12-04T00:00:00</d:NEW_DATE>
          <d:BC_1YEAR>9.0</d:BC_1YEAR></m:properties></content></entry>
         <entry><content><m:properties><d:NEW_DATE>2026-12-02T00:00:00</d:NEW_DATE>
          <d:BC_1MONTH>99</d:BC_1MONTH><d:BC_1YEAR>4.72</d:BC_1YEAR><d:BC_2YEAR>4.86</d:BC_2YEAR>
          <d:BC_3YEAR>4.88</d:BC_3YEAR><d:BC_5YEAR>4.91</d:BC_5YEAR>
          <d:TC_10YEAR>15</d:TC_10YEAR><d:BC_10YEAR m:null="true">0.0</d:BC_10YEAR>
         </m:properties></content></entry></feed>"""
        day = date(2026, 12, 2)
        self.assertEqual(parse_treasury(atom, TODAY), {
            "treasury1y": (day, 4.72), "treasury2y": (day, 4.86),
            "treasury3y": (day, 4.88), "treasury5y": (day, 4.91),
        })
        with self.assertRaises(ValueError):
            parse_treasury(atom.replace(b"TreasuryYieldCurve", b"TreasuryRealYieldCurve"), TODAY)

    def test_brent_is_display_only_even_with_unexpected_numeric_observation(self):
        cache = MarketCache(lambda _: {"brent": Published(TODAY, 98.28, TRADINGVIEW_BRENT)})
        cache._refresh(TODAY)
        quote = cache.snapshot(NOW, refresh=False)["brent"]
        self.assertIsNone(quote["value"])
        self.assertIsNone(quote["observationDate"])
        self.assertEqual(quote["status"], "display_only")
        self.assertEqual(quote["symbol"], "ICEEUR:BRN1!")
        self.assertEqual([link["url"] for link in quote["sourceLinks"]], [TRADINGVIEW_BRENT, ICE_BRENT])

    def test_usdinr_uses_india_series_not_missing_or_nonpositive_values(self):
        data = b"""
        <h5>Historical Rates for the Indian Rupee</h5><table class="pubtables">
        <tr><th>Date</th><th>Rate</th></tr>
        <tr><td>25-NOV-26</td><td>92.23</td></tr>
        <tr><td>26-NOV-26</td><td>ND</td></tr>
        <tr><td>27-NOV-26</td><td>92.9900</td></tr>
        <tr><td>30-NOV-26</td><td>-2.0</td></tr></table>"""
        self.assertEqual(parse_usdinr(data, TODAY), {"usdInr": (date(2026, 11, 27), 92.99)})
        with self.assertRaises(ValueError):
            parse_usdinr(data.replace(b"Indian Rupee", b"Sri Lankan Rupee"), TODAY)

    def test_empty_response_does_not_discard_other_publishers(self):
        docs = {
            TREASURY_XML: b"",
            FED: b'<h5>Historical Rates for the Indian Rupee</h5><table class="pubtables">'
                 b"<tr><td>27-NOV-26</td><td>92.99</td></tr></table>",
            H15: b"<table><tr><td>Instruments</td><td>2026Dec1</td></tr>"
                 b"<tr><td>Treasury constant maturities</td></tr><tr><td>Nominal 9</td></tr>"
                 b"<tr><td>1-year</td><td>4.69</td></tr></table>",
        }
        with patch("sankalan.metrics._fetch", side_effect=docs.__getitem__), self.assertLogs(
            "sankalan.metrics", level="WARNING"
        ):
            result = fetch_observations(TODAY)
        self.assertEqual(result, {"usdInr": Published(date(2026,11,27), 92.99, FED),
                                  "treasury1y": Published(date(2026,12,1), 4.69, H15)})

    def test_only_missing_or_old_yields_fall_back_with_per_metric_provenance(self):
        def observe(url, parser, today):
            if url == TREASURY_XML:
                return {"treasury1y": Published(today, 4.72, url),
                        "treasury2y": Published(date(2026,11,20), 4.8, url)}
            if url == H15:
                return {"treasury1y": Published(today, 99, url),
                        "treasury2y": Published(date(2026,12,1), 4.84, url)}
            return {}
        with patch("sankalan.metrics._observe", side_effect=observe) as requests:
            cache = MarketCache(fetch_observations)
            cache._refresh(TODAY)
        self.assertEqual({c.args[0] for c in requests.call_args_list}, {FED, TREASURY_XML, H15})
        snapshot = cache.snapshot(NOW, refresh=False)
        self.assertEqual((snapshot["treasury1y"]["value"], snapshot["treasury1y"]["sourceUrl"]),
                         (4.72, TREASURY_XML))
        self.assertEqual((snapshot["treasury2y"]["value"], snapshot["treasury2y"]["sourceUrl"]),
                         (4.84, H15))
        self.assertIn("fallback", snapshot["treasury2y"]["sourceLabel"])

    def test_complete_primary_yields_skip_fed_fallback(self):
        def observe(url, parser, today):
            if url == TREASURY_XML:
                return {key: Published(today, 4.5, url) for key in METRICS if key.startswith("treasury")}
            return {"usdInr": Published(today, 92.99, url)}
        with patch("sankalan.metrics._observe", side_effect=observe) as requests:
            result = fetch_observations(TODAY)
        self.assertEqual({c.args[0] for c in requests.call_args_list}, {FED, TREASURY_XML})
        self.assertEqual(set(result), METRICS.keys() - {"brent"})

    def test_stale_and_unavailable_are_explicit(self):
        cache = MarketCache(lambda _: {"treasury5y": Published(TODAY, 4.91, TREASURY_XML), "usdInr": Published(date(2026,11,20), 92.99, FED)})
        cache._refresh(TODAY)
        snapshot = cache.snapshot(NOW, refresh=False)
        self.assertEqual(set(snapshot), set(METRICS))
        self.assertEqual(snapshot["treasury5y"]["status"], "latest")
        self.assertEqual(snapshot["usdInr"]["status"], "stale")
        self.assertIsNone(snapshot["treasury1y"]["value"])
        self.assertIsNone(snapshot["treasury1y"]["observationDate"])
        self.assertEqual(snapshot["treasury1y"]["status"], "unavailable")
        cache._fetcher = lambda _: {"treasury5y": Published(date(2026, 12, 1), 4.89, H15)}
        cache._refresh(TODAY)
        snapshot = cache.snapshot(NOW, refresh=False)
        self.assertEqual(snapshot["treasury5y"]["value"], 4.91)
        self.assertEqual(snapshot["treasury5y"]["status"], "stale")

    def test_refresh_is_nonblocking_single_flight_and_respects_backoff(self):
        calls = []
        waiting, release = Event(), Event()

        def fetch(today):
            calls.append(today)
            waiting.set()
            if not release.wait(3):
                raise TimeoutError("Test did not release controlled provider")
            return {"treasury5y": Published(TODAY, 4.91, TREASURY_XML)}

        cache = MarketCache(fetch)
        self.assertEqual(cache.snapshot(NOW)["treasury5y"]["status"], "unavailable")
        try:
            self.assertTrue(waiting.wait(1))
            for _ in range(5):
                self.assertEqual(cache.snapshot(NOW)["treasury5y"]["status"], "unavailable")
            self.assertEqual(calls, [TODAY])
        finally:
            release.set()
        until = time.monotonic() + 2
        while cache.snapshot(NOW, refresh=False)["treasury5y"]["value"] is None and time.monotonic() < until:
            time.sleep(.01)
        self.assertEqual(cache.snapshot(NOW)["treasury5y"]["value"], 4.91)
        self.assertEqual(calls, [TODAY])


if __name__ == "__main__":
    unittest.main()
