import React, { useState } from 'react';
import { timeAgo, truncate } from '../utils/helpers';

export default function NewsFeed({ news, loading }) {
  const [expanded, setExpanded] = useState(false);

  if (loading) {
    return (
      <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
        <div style={{ color: '#6366f1', textAlign: 'center', padding: 30 }}>
          Loading news...
        </div>
      </div>
    );
  }

  if (!news || !news.articles || news.articles.length === 0) {
    return (
      <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
        <div style={{ color: '#64748b', textAlign: 'center', padding: 30 }}>
          No news articles found
        </div>
      </div>
    );
  }

  const articles = expanded ? news.articles : news.articles.slice(0, 5);

  return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 18 }}>News Feed</span>
          <span style={{ background: '#6366f1', color: '#fff', borderRadius: 10, padding: '2px 8px', fontSize: 11, fontWeight: 700 }}>
            {news.articles.length}
          </span>
        </div>
        <span style={{ fontSize: 11, color: '#64748b' }}>{news.source_used}</span>
      </div>

      {articles.map(function(a, i) {
        var isLast = i === articles.length - 1;
        return (
          <div
            key={i}
            style={{
              padding: '12px 0',
              borderBottom: isLast ? 'none' : '1px solid #334155',
            }}
          >
            <p style={{ fontWeight: 600, fontSize: 14, marginBottom: 4, color: '#e2e8f0' }}>
              {a.title}
            </p>
            <p style={{ fontSize: 12, color: '#94a3b8', marginBottom: 6, lineHeight: 1.5 }}>
              {truncate(a.description, 130)}
            </p>
            <div style={{ display: 'flex', gap: 12, fontSize: 11, color: '#64748b' }}>
              <span>{a.source}</span>
              <span>{timeAgo(a.published_at)}</span>
            </div>
          </div>
        );
      })}

      {news.articles.length > 5 && (
        <button
          onClick={function() { setExpanded(!expanded); }}
          style={{
            width: '100%',
            marginTop: 12,
            background: 'transparent',
            border: '1px solid #334155',
            borderRadius: 10,
            color: '#6366f1',
            padding: '8px 0',
            cursor: 'pointer',
            fontSize: 13,
            fontWeight: 600,
          }}
        >
          {expanded ? 'Show less' : 'Show more'}
        </button>
      )}
    </div>
  );
}