import React, { useState } from 'react';
import { timeAgo, truncate, platformIcon } from '../utils/helpers';

export default function SocialPanel({ social, loading }) {
  const [filter, setFilter] = useState('all');

  if (loading) return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ color: '#6366f1', textAlign: 'center', padding: 30 }}>💬 Loading social posts...</div>
    </div>
  );

  if (!social?.posts?.length) return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ color: '#64748b', textAlign: 'center', padding: 30 }}>💬 No social posts found</div>
    </div>
  );

  const platforms = ['all', ...new Set(social.posts.map(p => p.platform))];
  const filtered = filter === 'all' ? social.posts : social.posts.filter(p => p.platform === filter);

  return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 18 }}>💬</span>
          <span style={{ fontWeight: 700, fontSize: 15 }}>Social Pulse</span>
          <span style={{ background: '#6366f1', color: '#fff', borderRadius: 10, padding: '2px 8px', fontSize: 11, fontWeight: 700 }}>
            {social.posts.length}
          </span>
        </div>
      </div>

      {/* Platform filter tabs */}
      <div style={{ display: 'flex', gap: 6, marginBottom: 14, flexWrap: 'wrap' }}>
        {platforms.map(p => (
          <button
            key={p}
            onClick={() => setFilter(p)}
            style={{
              background: filter === p ? '#6366f1' : '#0f172a',
              border: '1px solid',
              borderColor: filter === p ? '#6366f1' : '#334155',
              borderRadius: 20,
              color: filter === p ? '#fff' : '#94a3b8',
              padding: '4px 12px',
              fontSize: 12,
              cursor: 'pointer',
              fontWeight: filter === p ? 700 : 400,
            }}
          >
            {p === 'all' ? 'All' : `${platformIcon(p)} ${p}`}
          </button>
        ))}
      </div>

      {filtered.slice(0, 8).map((post, i) => (
        <div key={i} style={{
          padding: '12px 0',
          borderBottom: i < Math.min(filtered.length, 8) - 1 ? '1px solid #334155' : 'none',
        }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6, fontSize: 12, color: '#64748b' }}>
            <span>{platformIcon(post.platform)} <strong style={{ color: '#94a3b8' }}>@{post.author}</strong></span>
            <div style={{ display: 'flex', gap: 10 }}>
              {post.score > 0 && <span>⬆ {post.score}</span>}
              {post.comment_count > 0 && <span>💬 {post.comment_count}</span>}
            </div>
          </div>
          <p style={{ fontSize: 13, color: '#cbd5e1', lineHeight: 1.6, marginBottom: 4 }}>
            {truncate(post.content, 180)}
          </p>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: '#64748b' }}>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {post.hashtags?.slice(0, 3).map((tag, j) => (
                <span key={j} style={{ color: '#6366f1' }}>{tag}</span>
              ))}
            </div>
            <span>{timeAgo(post.created_at)}</span>
          </div>
          {post.subreddit && (
            <span style={{ fontSize: 11, color: '#f97316', marginTop: 2, display: 'block' }}>
              r/{post.subreddit}
            </span>
          )}
        </div>
      ))}
    </div>
  );
}