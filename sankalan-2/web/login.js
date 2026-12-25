'use strict';
document.getElementById('login').addEventListener('submit', async e => {
  e.preventDefault();
  const button = e.target.querySelector('button'), problem = document.getElementById('problem');
  button.disabled = true;
  problem.textContent = '';
  try {
    const reply = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: document.getElementById('password').value }) });
    if (reply.ok) return location.reload();
    problem.textContent = (await reply.json()).error;
  } catch { problem.textContent = 'The app is not answering. Try again in a minute.'; }
  button.disabled = false;
});
