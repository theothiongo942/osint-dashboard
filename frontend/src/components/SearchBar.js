import React, { useState } from 'react';

const SUGGESTIONS = [
  'floods in Nairobi',
  'tech startups in Silicon Valley',
  'crime in Lagos',
  'climate change Africa',
  'hospitals near Dubai',
  'protests in Paris',
];

export default function SearchBar({ onSearch, isLoading }) {
  const [value, setValue] = useState('');
  const [focused, setFocused] = useState(false);

  const submit = (q) => {
    const v = (q || value).trim();
    if (v.length >= 2) {
      setValue(v);
      onSearch(v);
      setFocused(false);
    }
  };

  const handleKey = (e) => {
    if (e.key === 'Enter') submit();
  };

  const filtered = focused && value.length > 0
    ? SUGGESTIONS.filter(s => s.toLowerCase().includes(value.toLowerCase()))
    : [];

  return (
    <div style={{ position: 'relative', width: '100%', maxWidth: 680, margin: '0 auto' }}>
      <div style={{
        display: 'flex',
        background: '#1e293b',
        border: '2px solid',
        borderColor: focused ? '#6366f1' : '#334155',
        borderRadius: 16,
        overflow: 'hidden',
        transition: 'border-color 0.2s',
      }}>
        <span style={{ padding: '0 14px', fontSize: 20, display: 'flex', alignItems: 'center' }}>🔍</span>
        <input
          value={value}
          onChange={e => setValue(e.target.value)}
          onKeyDown={handleKey}
          onFocus={() => setFocused(true)}
          onBlur={() => setTimeout(() => setFocused(false), 150)}
          placeholder="Search any location or topic... e.g. floods in Nairobi"
          disabled={isLoading}
          style={{
            flex: 1,
            background: 'transparent',
            border: 'none',
            outline: 'none',
            color: '#e2e8f0',
            fontSize: 16,
            padding: '14px 0',
          }}
        />
        <button
          onClick={() => submit()}
          disabled={isLoading || value.trim().length < 2}
          style={{
            background: isLoading ? '#374151' : '#6366f1',
            border: 'none',
            color: '#fff',
            padding: '0 24px',
            fontSize: 15,
            fontWeight: 700,
            cursor: isLoading ? 'not-allowed' : 'pointer',
            transition: 'background 0.2s',
          }}
        >
          {isLoading ? '...' : 'Search'}
        </button>
      </div>

      {filtered.length > 0 && (
        <div style={{
          position: 'absolute',
          top: '100%',
          left: 0, right: 0,
          background: '#1e293b',
          border: '1px solid #334155',
          borderRadius: 12,
          marginTop: 4,
          zIndex: 100,
          overflow: 'hidden',
        }}>
          {filtered.map((s, i) => (
            <div
              key={i}
              onMouseDown={() => submit(s)}
              style={{
                padding: '12px 16px',
                cursor: 'pointer',
                borderBottom: i < filtered.length - 1 ? '1px solid #334155' : 'none',
                color: '#94a3b8',
                fontSize: 14,
              }}
              onMouseEnter={e => e.target.style.background = '#334155'}
              onMouseLeave={e => e.target.style.background = 'transparent'}
            >
              🔍 {s}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}