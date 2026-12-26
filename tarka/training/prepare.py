"""Download the open data, clean it, and mark each headline. About 1 GB; the texts stay on this computer.

    python -m training.prepare DATA_FOLDER

News: mveen3/Six_Year_Indian_Stock_Market_Dataset-News_and_Ticker (Hugging Face, marked MIT by its uploader; the
headlines belong to their publishers, so TARKA does not pass them on).
Prices: xxparthparekhxx/indian-stock-market-minute-data (MIT) and, for SENSEX, EduDevCommons/Indian_Stock_Market_Indices.
Published weights, to check ours: AMP4010/Historical_Nifty_50_Constituent_Weights_20Y (CC BY-NC-SA, only read here).
"""

import sys
import urllib.request
import zipfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

from tarka.story import read

HUB = "https://huggingface.co/datasets"
NEWS = f"{HUB}/mveen3/Six_Year_Indian_Stock_Market_Dataset-News_and_Ticker/resolve/main/dataset/raw_dataset"
FILES = {
    **{f"{n}_raw.csv": f"{NEWS}/{n}_raw.csv" for n in ("businessstandard", "economictimes", "financialexpress", "moneycontrol")},
    "day.parquet": f"{HUB}/xxparthparekhxx/indian-stock-market-minute-data/resolve/main/day/train-00000.parquet",
    "idx.zip": f"{HUB}/EduDevCommons/Indian_Stock_Market_Indices-SENSEX_NIFTY_etc/resolve/main/NIFTY%2C%20SENSEX%2C%20BANKNIFTY%20etc.zip",
    "w20.csv": f"{HUB}/AMP4010/Historical_Nifty_50_Constituent_Weights_20Y/resolve/main/weights.csv",
}


def _read(title: str) -> dict:
    return read(title)


def prices(folder: Path) -> None:
    d = pd.read_parquet(folder / "day.parquet", columns=["symbol", "timestamp", "close"])
    d["date"] = (d.timestamp + pd.Timedelta("5h30min")).dt.tz_localize(None).dt.normalize()
    d = d[(d.date >= "2018-06-01") & (d.close > 0)]
    close = d.pivot_table(index="date", columns="symbol", values="close", aggfunc="last")
    with zipfile.ZipFile(folder / "idx.zip") as z, z.open("stock_dataset/SENSEX.csv") as f:
        close["SENSEX"] = pd.read_csv(f, parse_dates=["Date"]).set_index("Date").Close.reindex(close.index)
    close.to_parquet(folder / "close.pq")


def news(folder: Path) -> None:
    parts = []
    for name in ("businessstandard", "economictimes", "financialexpress", "moneycontrol"):
        d = pd.read_csv(folder / f"{name}_raw.csv", usecols=["date", "title"], on_bad_lines="skip", low_memory=False)
        d["source"] = name
        parts.append(d)
    d = pd.concat(parts)
    d["date"] = pd.to_datetime(d.date.astype(str).str.slice(0, 10), errors="coerce")
    d["title"] = d.title.astype(str).str.slice(0, 400).str.replace(r"\s+", " ", regex=True).str.strip()
    d = d.dropna(subset=["date"])
    d["key"] = d.title.str.lower().str.replace(r"[^a-z0-9]", "", regex=True)
    d = d[d.key.str.len() > 15].sort_values("date", kind="stable").drop_duplicates("key").drop(columns="key").reset_index(drop=True)
    with Pool() as pool:
        marks = pd.DataFrame(pool.map(_read, d.title, chunksize=2000))
    pd.concat([d, marks], axis=1).to_parquet(folder / "read.pq")
    print(f"{len(d)} headlines, {d.date.min():%Y-%m-%d} to {d.date.max():%Y-%m-%d}")


def load(folder: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Headlines with the number of their session, closing prices, and daily changes."""
    close = pd.read_parquet(folder / "close.pq")
    close = close.loc[close["NIFTY"].dropna().index]
    d = pd.read_parquet(folder / "read.pq")
    # The date has no time of day, so a story may be from after the close. It counts for the last session on or before it.
    d["session"] = close.index.searchsorted(d.date, side="right") - 1
    return d, close, np.log(close).diff()


if __name__ == "__main__":
    where = Path(sys.argv[1])
    where.mkdir(parents=True, exist_ok=True)
    for file, url in FILES.items():
        if not (where / file).exists():
            print("Downloading", file, flush=True)
            urllib.request.urlretrieve(url, where / file)
    if not (where / "close.pq").exists():
        prices(where)
    news(where)
