# The Telegram channel

After each update of the page, new stories that TARKA rates **Matters** go to a Telegram channel, about five a day. `channel.py` chooses and sends them, in the job `telegram` of `.github/workflows/publish-news.yml`. It is free.

## Switch it on

1. In Telegram, open **@BotFather** (blue tick), send `/newbot`, give a name, then a username that ends in `bot`. It answers with a token. The token is a password: do not send it to anyone or put it in a file here.
2. In Telegram, make a new channel, choose **Public**, and give it a link name.
3. In the channel, open its name, **Administrators**, **Add Admin**, and search for your bot's username. Leave "Post messages" and "Edit messages" on.
4. On GitHub, open **Settings, Secrets and variables, Actions**, press **New repository secret**, and save the token under the name `TELEGRAM_BOT_TOKEN`.
5. On the same page, open the tab **Variables**, press **New repository variable**, and save the channel's link name under the name `TELEGRAM_CHANNEL`. It must not be a secret: GitHub holds back text in which a secret appears, and the name can appear in a headline.

The next update sends a welcome message and pins it. Stories follow as they come: those already on the page are not sent.

To stop, delete the variable `TELEGRAM_CHANNEL`. If the token was ever seen by someone else, send `/revoke` to @BotFather and put the new token in the secret.

## What is sent

- Only stories that the page shows, that TARKA rates Matters, and that are less than 12 hours old. Left out: headlines that PRAMAAN finds contradicted, conflicting or outdated, or that another source may put differently, and questions and predictions.
- The headline with its link, the publisher, the time, whether another source reports it, and TARKA's reason. Not the publisher's text or picture, which belong to the publisher.
- Not the number of index points: TARKA's sizes for market-wide news are not proven, and the NSE has not yet allowed the use of its data. Never a direction.
- One event once: a second headline about the same event within 24 hours is not sent. `same_story` in `../sankalan-2.1/build/judge.py` compares the words, as for the page, so a very different headline can still come through.
- At most five messages in one update; the others follow in the next. From 10 pm to 7 am they arrive without a sound.

## If something fails

The page does not depend on this. The run is marked red, and the step "Send the new stories" says why. What Telegram refused is tried again in the next update.

| Message | Meaning |
|---|---|
| `401 Unauthorized` or `404 Not Found` | The token is wrong |
| `400 Bad Request: chat not found` | The channel's name is wrong, or the channel is private |
| `403 Forbidden` or `need administrator rights` | The bot is not an administrator of the channel |

The list of sent stories is in GitHub's cache (`telegram-sent-`). If it is lost, the stories on the page at that moment are taken as sent, so nobody gets them twice.

Tests: `python3 -m unittest` in this folder. They send nothing.
