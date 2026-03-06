// api.js — All backend API calls

const BASE = '';

async function post(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function get(path) {
  const res = await fetch(`${BASE}${path}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

export const api = {
  search:   (query) => post('/api/search',   { query }),
  news:     (query) => post('/api/news',     { query }),
  social:   (query) => post('/api/social',   { query }),
  maps:     (query) => post('/api/maps',     { query }),
  trends:   (query) => post('/api/trends',   { query }),
  analyse:  (body)  => post('/api/analyse',  body),
  history:  ()      => get('/api/database/history?limit=20'),
  health:   ()      => get('/api/health'),
};