import React from 'react';

const STEPS = [
  { key: 'search',   label: 'Classifying query',  icon: '🔍' },
  { key: 'news',     label: 'Collecting news',     icon: '📰' },
  { key: 'social',   label: 'Scanning social',     icon: '💬' },
  { key: 'maps',     label: 'Fetching map data',   icon: '🗺️' },
  { key: 'trends',   label: 'Checking trends',     icon: '📈' },
  { key: 'analysis', label: 'AI analysing',        icon: '🤖' },
];

export default function LoadingBar({ loading, data }) {
  const steps = STEPS.map(s => ({
    ...s,
    status: loading[s.key] ? 'loading'
          : data[s.key]    ? 'done'
          : 'pending',
  }));

  return (
    <div style={{
      background: '#1e293b',
      borderRadius: 16,
      padding: '14px 20px',
      marginBottom: 20,
    }}>
      <div style={{ fontSize: 12, color: '#64748b', marginBottom: 12, fontWeight: 600 }}>
        INTELLIGENCE GATHERING IN PROGRESS
      </div>
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        {steps.map((s, i) => (
          <div key={i} style={{
            display: 'flex',
            alignItems: 'center',
            gap: 6,
            background: s.status === 'done'    ? '#0f2' + 'a1a'
                      : s.status === 'loading' ? '#1e1b4b'
                      : '#0f172a',
            border: '1px solid',
            borderColor: s.status === 'done'    ? '#166534'
                       : s.status === 'loading' ? '#6366f1'
                       : '#334155',
            borderRadius: 20,
            padding: '5px 12px',
            fontSize: 12,
            color: s.status === 'done'    ? '#22c55e'
                 : s.status === 'loading' ? '#a5b4fc'
                 : '#475569',
          }}>
            {s.status === 'loading' ? (
              <span style={{ animation: 'spin 1s linear infinite', display: 'inline-block' }}>⟳</span>
            ) : s.status === 'done' ? '✓' : s.icon}
            {s.label}
          </div>
        ))}
      </div>
    </div>
  );
}