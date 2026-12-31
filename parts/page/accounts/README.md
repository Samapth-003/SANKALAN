# Accounts

**Main role:** lets people register with a confirmed email and gives each one a private list.

- Register, sign in, confirm the email, forgot password, user name, delete the account.
- A list for each person, the same on all their devices. SANKALAN uses it as a watchlist.
- A list of registered people that only you, the owner, can read.
- A visitor count per day, as numbers without anything about a person.

## Get it

    npm install https://github.com/Samapth-003/SANKALAN/releases/download/parts/accounts.tgz

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/accounts.zip), or copy `accounts.js` into your website. It needs no other library and no build step.

## Use it

```js
import {accounts, countVisits} from './accounts.js';
const service = accounts({project: 'YOUR-PROJECT', key: 'YOUR-WEB-KEY'});
await service.register('name@example.com', 'a password', 'User name');   // sends the email with the link
await service.check();                       // true once the link was pressed
await service.record();                      // notes the time of confirmation
await service.change(['Infosys'], true);     // add; false takes out
await service.list();                        // newest first
countVisits(service, {host: 'your-website.example'});
```

With npm, write `from 'sankalan-accounts'` in place of the file name.

## Set up Firebase first (free, no card)

Use a new project of your own, never SANKALAN's.

1. At https://console.firebase.google.com create a project.
2. Authentication: switch on Email/Password.
3. Firestore Database: create a database in production mode. Under Rules, paste [firestore.rules](firestore.rules) with your own email in place of `OWNER_EMAIL`, and publish. **Without these rules the data is not protected.** Never commit your email.
4. Project settings, General: add a web app, and copy `projectId` and `apiKey`. This key only names the project and may be public.

`example.html` is a small complete page: put your project and key in it. `service.people()` and `service.visits()` answer only the owner. A list holds up to 200 entries (`firestore.rules`). The day of the visitor count is the Indian day; for another time zone change 330 in the rules and the option `minutes`.

Tell people what you store about them, and that you can see their email. `node --test` uses a stand-in for Firebase, not the real one.

Try it: run `python -m http.server 8000` in this folder and open http://localhost:8000/example.html. Test: `node --test`.
