'use strict';
// Used when the page is hosted as plain files. Choices stay in this browser.
{
  const KEY = 'sankalan-choices';
  let mine = {};
  try { mine = JSON.parse(localStorage.getItem(KEY)) || {}; } catch { /* private window */ }
  window.sankalanApi = {
    static: true,
    view: async () => {
      const reply = await fetch('view.json', { cache: 'no-cache' });
      if (!reply.ok) throw new Error('The news could not be loaded');
      const view = await reply.json();
      for (const i of view.items) {
        const choice = mine[i.url];
        if (choice) { i.choice = choice; i.status = choice === 'publish' ? 'published' : 'hidden'; }
      }
      return view;
    },
    choose: async (id, choice, url) => {
      if (choice) mine[url] = choice; else delete mine[url];
      try { localStorage.setItem(KEY, JSON.stringify(mine)); } catch { /* private window */ }
    },
  };
}
