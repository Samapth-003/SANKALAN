'use strict';
// Light or dark page. This runs before the page is drawn, so that it never flashes in the other one. Light is the normal page.
try { if (localStorage.getItem('sankalan-mode') === 'dark') document.documentElement.dataset.mode = 'dark'; } catch {}
