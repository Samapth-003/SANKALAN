// The only settings of the site. Everything here is public, so never put a key or a password in this file.
self.SANKALAN = {
  // Address of the Cloudflare helper (folder cloud/ of the SANKALAN-2.0 repository), such as https://sankalan.YOUR-NAME.workers.dev
  // Add that address to connect-src in index.html too, or the browser blocks it.
  // Without it, "Extract now" loads the newest extraction and says when the next is due.
  helper: '',
  // Registration and watchlists (account-service.js): the project's name and web key from the Firebase console. Firebase means both to be public.
  // While they are empty, there is no registration and the watchlist stays in the browser. The rules that protect people's emails are in firestore.rules.
  account: {project: 'sankalan-2', key: 'AIzaSyBmUkwGSfxeuEXkXZvs4yL_Vx6o7ZoYl7Q'},
  site: 'samapth-003.github.io',   // visits.js counts visitors only here, not on copies and tests
  minutes: 30,   // between the automatic extractions. The news timer on GitHub measures this and fills it in
};
