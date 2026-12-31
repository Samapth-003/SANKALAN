// Put this in <head> as a normal script, before your CSS, so that the page never flashes in the other colours: <script src="early.js"></script>
try { if (localStorage.getItem('mode') === 'dark') document.documentElement.dataset.mode = 'dark'; } catch {}
