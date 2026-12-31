import json
import unittest
from datetime import datetime

import price_reader as p

OIL = "observation_date,DCOILBRENTEU,DCOILWTICO\n2026-12-22,80,75\n2026-12-23,.,.\n2026-12-24,82,76\n"
BONDS = "Date,5 Yr,10 Yr,30 Yr\n12/30/2026,3.9,4.1,4.6\n12/29/2026,3.8,4.0,4.5\n"
ECB = '<Cube><Cube time="2026-12-30"><Cube currency="USD" rate="1.25"/><Cube currency="INR" rate="100"/><Cube currency="GBP" rate="0.8"/><Cube currency="JPY" rate="200"/><Cube currency="CNY" rate="8"/></Cube>\n</Cube>'
PPAC = json.dumps({"result": [{"title": "The price of Indian Basket as on 30.12.2026 is $ 81.50/bbl", "november": "79.1", "december": "80.2"}]})


def fake(url, data=None, agent=""):
    return OIL if "fred" in url else BONDS if "treasury" in url else PPAC if "ppac" in url else ECB


class Prices(unittest.TestCase):
    now = datetime(2026, 12, 31, 12, tzinfo=p.IST)

    def test_all(self):
        prices, errors = p.read(self.now, fake)
        got = {x["label"]: x for x in prices}
        self.assertEqual(errors, {})
        self.assertEqual((got["Brent crude"]["value"], got["Brent crude"]["pct"], got["Brent crude"]["time"]), (82, 2.5, "2026-12-24"))
        self.assertEqual((got["US 10-year"]["value"], got["US dollar"]["value"], got["Japanese yen (100)"]["value"]), (4.1, 80, 50))
        self.assertEqual((got["Indian basket crude"]["value"], got["Indian basket crude"]["months"][-1]), (81.5, ["December", 80.2]))

    def test_one_source_fails(self):
        prices, errors = p.read(self.now, lambda url, *a, **k: "" if "ecb" in url else fake(url))
        self.assertEqual(list(errors), ["currencies"])
        self.assertEqual(len(prices), 6)

    def test_a_jump_is_held_back(self):
        with self.assertRaises(ValueError): p.make("oil", "Brent", "$", {"2026-12-29": 80.0, "2026-12-30": 8000.0}, "", "")


if __name__ == "__main__":
    unittest.main()
