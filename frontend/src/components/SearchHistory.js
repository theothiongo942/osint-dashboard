import React, { useEffect, useState } from 'react';
import { api } from '../utils/api';
import { timeAgo } from '../utils/helpers';

export default function SearchHistory({ onSearch }) {
  const [history, setHistory] = useState([]);

  useEffect(() => {
    api.history()
      .then(d => setHistory(d.history || []))
      .catch(() => {});
  }, []);

  if (!history.length) return null;

  return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 14 }}>
        <span style={{ fontSize: 18 }}>🕐</span>
        <span style={{ fontWeight: 700, fontSize: 15 }}>Recent Searches</span>
      </div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {history.slice(0, 8).map((r, i) => (
          <button
            key={i}
            onClick={() => onSearch(r.query)}
            style={{
              background: '#0f172a',
              border: '1px solid #334155',
              borderRadius: 20,
              color: '#94a3b8',
              padding: '6px 14px',
              fontSize: 13,
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              gap: 6,
            }}
            onMouseEnter={e => e.currentTarget.style.borderColor = '#6366f1'}
            onMouseLeave={e => e.currentTarget.style.borderColor = '#334155'}
          >
            🔍 {r.query}
            <span style={{ fontSize: 10, color: '#475569' }}>{timeAgo(r.searched_at)}</span>
          </button>
        ))}
      </div>
    </div>
  );
}