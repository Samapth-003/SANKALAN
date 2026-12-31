# News in Hindi, Telugu and Marathi

Writes the page's news headlines and company announcements in Hindi, Telugu and Marathi, free, on GitHub's own machine. The page is in English until the reader chooses a language at the top. The English headline always stands under the translation, marked as the original. Under an announcement the English original opens with a click. The menu, titles, buttons, company names and news summaries stay in English. Malayalam, Kannada and Tamil were removed on 1 January 2027 (Sam's wish); the tests below still name them.

## How one headline is translated

1. `translate.py` puts headline language into plain words ("tanks 10%" becomes "falls 10%").
2. IndicTrans2 writes five versions.
3. `checks.py` compares each version with the English headline: numbers and units, per cent, money, company names, up against down, "not", words with two meanings, words left in English.
4. The first three versions that pass are translated back to English by a second model. PRAMAAN's language model says how surely the two English texts say the same. Under 90% (`SURE`), the page keeps the English headline.

`page.py` does this for new headlines only, at most 120 per update. After the first start it takes several updates until all are done. If anything fails, the page shows English.

## Company announcements

An announcement has about three long sentences, so `filings.py` puts each sentence into plain words and has it translated and checked by itself. A sentence that is not safe stays in English between the translated ones.

The translations are in `data/company-hi.json`, `company-te.json` and `company-mr.json`, one file per language, which the page loads only for a reader who chose that language. Each entry carries a number made from the English text (`mark()`, `stamp()` in the page), so a translation never appears with another text. The update takes the files over from the page online and translates only what is new: companies of the Nifty, Sensex and Bank Nifty first. Headlines and announcements together get 4.5 minutes per update (`--minutes`).

Test of 1 January 2027: 34 announcements with 83 sentences that were not used while writing the rules, read by Claude, **not by a native speaker**. In three languages that is 249 sentences: 184 were translated, 65 stayed in English, and 16 of the 184 were wrong or garbled. Examples: a falling rock that "struck" miners as an attack, debt "instruments" as devices, "Please find attached" as an order to search. These causes were corrected and those sentences read again, but no new sample was tested. No figure was changed.

When the rules for announcements change, raise `FILINGS` in `page.py`.

## Tests of 31 December 2026

Headlines of the page that were not used while building it, drawn at random. Claude read every translation shown. **No native speaker has checked them yet.** Hindi and Telugu were tested on 100 headlines, the other four on another 80.

| | Hindi | Telugu | Malayalam | Kannada | Tamil | Marathi |
|---|---|---|---|---|---|---|
| Translated | 67 of 100 | 68 of 100 | 50 of 80 | 51 of 80 | 45 of 80 | 45 of 80 |
| Translated with a wrong meaning | 4 | 3 | 2 | 3 | 1 | 1 |

The rest stay in English, because a check failed or was not sure. No figure was changed and no company name was wrong. One Kannada headline got a direction wrong ("caps price gains" read as a further rise), and one Malayalam headline said "10% to 52 weeks" for a 52-week high.

Examples of the wrong ones: "arms quit" (the subsidiaries of Vedanta) as weapons, "surrenders" of insurance policies as giving oneself up, "as prices correct" as "the price is right", "mandates a warning" as "warns". These phrases were put into plain words afterwards, which corrected most of these headlines. Others like them will come. The changes after the tests were not measured again. Roughly one translation in seven is right but clumsy.

### After the first evening online

Reading the live page showed more mistakes: the company Eternal became the word for "everlasting" (the exchange writes ETERNAL, so its name was not checked), a man appealing against SEBI's penalty read as SEBI being fined, and "eyes its longest losing streak" read as aiming for it. These causes were corrected. Then 60 headlines without a translation yet were translated and read by Claude:

| | Hindi | Telugu | Malayalam | Kannada | Tamil | Marathi |
|---|---|---|---|---|---|---|
| Translated, of 60 | 46 | 39 | 38 | 39 | 30 | 40 |
| Translated with a wrong or garbled meaning | 3 | 4 | 1 | 3 | 4 | 4 |

Examples: sea mines as pits, "fuel fears" as fuel. These were corrected afterwards too, and the whole test was not repeated. Expect that about one translation in twelve is still wrong or garbled when a headline uses a phrase nobody has seen yet.

When the rules change, raise `RULES` in `page.py`: every headline is then translated again, over several updates.

A smaller model (200 million numbers instead of 1 billion) was tested before and made more mistakes.

## Models and licences

- IndicTrans2 (AI4Bharat, IIT Madras), MIT licence, in the version with rotary positions, converted by Adalat AI, MIT licence. `get_models.py` downloads fixed versions, checks them and makes them small: 4.2 GB becomes 1.1 GB. GitHub's cache keeps them.
- PRAMAAN's language model, which the update already uses.
- Not usable: NLLB (Meta) is non-commercial, Sarvam-Translate is GPL and 8 GB.

## Tests

    python3 languages/tests/test_languages.py
