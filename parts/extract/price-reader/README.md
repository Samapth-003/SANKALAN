# Price reader

**Main role:** gets market prices from official free sources.

- Oil: Brent and WTI (US Energy Information Administration) and the Indian basket (PPAC, oil ministry).
- Currencies in rupees: dollar, euro, pound, yen, yuan (European Central Bank). US bond yields (US Treasury).
- Each price comes with its last 23 days, its change, its date and its source. A price that jumps by more than 40% in one step is held back.

## Get it

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=parts/extract/price-reader"

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/price-reader.zip), or copy the one file `price_reader.py` into your project.

Needs: Python 3.11 or newer. No other package.

## Use it

```python
from price_reader import read

prices, errors = read()
for p in prices:
    print(p["label"], p["unit"], p["value"], p["pct"], p["time"], p["source"])
print(errors)      # a source that failed does not stop the others
```

These are daily prices. Oil from FRED is two to five days old. There are no share prices here, because no free source was found that allows automatic reading. Show the source beside each price.

To draw them, `p["days"]` fits straight into the [line chart](../../page/line-chart).

Test: `python -m unittest` in this folder.
