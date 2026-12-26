# SANKALAN 2.0

The page online, https://samapth-003.github.io/SANKALAN/, is in `sankalan-2.1`. This folder reads more news websites for it, and `sankalan-2.1/build/join.py` adds their stories. The page in `web/` here is only used by `run.py`.

One page with the news that affects your readers. On the public page, those are retail traders in India. The app reads the websites you choose, leaves out likely fake news and stories on other subjects, and publishes the rest.

## Start it

You need Python 3.11 or newer. There is nothing else to install.

    python3 run.py

Then open http://localhost:8000. On Windows, use `py run.py`.

To try it with made-up stories and no internet:

    python3 run.py --sample

## Make it yours

Open **Websites and topics** in the app. The starting websites, companies and topics come from version 1 of SANKALAN and cover Indian markets. Set:

- **Websites**: a news feed, or a page with headlines. Give each one a trust level.
  The app reads the first 40 stories of each. For a long feed that mixes subjects, set `"read"` in `defaults.json`, up to 200.
- **Fact-checkers**: websites that are only used to catch false stories.
- **Company filings**: exchange announcements. They are kept when the title names a company or word you follow.
- **Topics**: the words that mean a story affects the team.

## How a story is judged

1. **Extract.** The app reads the website's feed. If there is none, it reads the headlines on the page and opens up to 12 articles for their summary and date. It follows the website's robots.txt when it reads pages. It keeps only the headline, a short summary, the date and the link. Paid releases that news agencies pass on are left out.
2. **Check.** Each story gets a credibility score from 0 to 100. It starts from your trust level (high 75, medium 50, low 25). Another website with the same story adds 15, up to 30. Only another website that is not low trust counts. Clickbait, pressure to share, shouting headlines and missing or future dates lower it. A matching fact-check sets it to 10 or less.
3. **Choose.** 60 or more is publishable, 35 to 59 waits for a person, and under 35 is treated as likely fake. Only stories that mention one of your topics are published. The same story from two websites appears once.

On the live page, DRISHTI opens new notices of the Federal Reserve and the European Central Bank, whose feeds give only a headline, and adds their first sentences as the summary. See the `drishti` folder.

On the live page, PRAMAAN also compares each news headline with the stories of the other websites and shows what it found in the story window. It does not change the score or the choice. See the `pramaan` folder.

The checks look for warning signs. They do not prove that a story is true or false, so every decision shows its reasons and a person can overrule it. Two headlines count as the same story when they share enough words, so stories in different languages are not matched.

## Put it online for free, without a server

GitHub reads the websites and hosts the page. `news-timer.yml` starts an update about every 15 minutes. It needs the environment `news-timer` with a wait timer of 15 minutes (Settings, Environments). A website with `every` in `defaults.json` is read only after that many minutes. GitHub's own schedule is only a backup, because it skips most runs. To update at once, open Actions, Publish SANKALAN 2.0 news, and press Run workflow. The schedule is in `.github/workflows/publish-news.yml` at the top of this repository. In the repository's Settings, Pages, set the source to GitHub Actions.

- The repository must be public on GitHub's free plan, and anyone with the link can read the page.
- Nobody can change the page from the web. To change websites or topics, edit `defaults.json`.
- Publish and Hide only change the page in your own browser.
- Stories are kept for 30 days. Each run takes them from the page that is already online.

To write the page on your own computer, run `python3 publish.py --out site`.

## Put it online with a server


The app needs a service that is always on and has a small disk for its data. Online, it only starts with a password in `SANKALAN_PASSWORD` (12 characters or more). The whole team shares that password, and changing it signs everyone out. The app reads the websites every 15 minutes and starts again by itself after an error.

**Render:** put this folder in a GitHub repository, then in Render choose New, Blueprint, and pick the repository. `render.yaml` sets up everything. Render asks for the password.

**Any other service that runs a Dockerfile:** keep `/data` on a lasting disk, set `SANKALAN_PASSWORD`, and set `SANKALAN_HOSTS` to the address people will open, such as `news.example.com`.

**Your own network:**

    SANKALAN_PASSWORD="a long team password" python3 run.py --host 0.0.0.0 --allow-host 192.168.1.20

Always use HTTPS on the public internet. Render provides it.

## Files

- `run.py` starts the app, and `defaults.json` holds the starting websites and topics
- `sankalan/` has the code: `fetch.py`, `extract.py`, `judge.py`, `store.py`, `server.py`
- `web/` is the page and the sign-in
- `Dockerfile` and `render.yaml` are for hosting
- `sample/` has the made-up websites
- `data/` is created on first start and holds your news and settings. Stories are kept for 30 days.

Run the tests with `python3 -W ignore -m unittest`.
