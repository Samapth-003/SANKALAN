// The only settings of the site. Everything here is public, so never put a key or a password in this file.
self.SANKALAN = {
  // Address of the Cloudflare helper (folder cloud/ of the SANKALAN-2.0 repository), such as https://sankalan.YOUR-NAME.workers.dev
  // Add that address to connect-src in index.html too, or the browser blocks it.
  // Without it, "Extract now" loads the newest extraction and says when the next is due, and the sentiment chat uses the simple reader in tone.js.
  helper: '',
  minutes: 30,   // between the automatic extractions. The news timer on GitHub measures this and fills it in
};
