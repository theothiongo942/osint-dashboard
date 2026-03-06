// helpers.js — Shared utility functions

export function sentimentColor(sentiment) {
  const map = {
    positive: '#22c55e',
    negative: '#ef4444',
    neutral:  '#94a3b8',
    mixed:    '#f59e0b',
  };
  return map[sentiment] || '#94a3b8';
}

export function sentimentEmoji(sentiment) {
  const map = {
    positive: '😊',
    negative: '😟',
    neutral:  '😐',
    mixed:    '😕',
  };
  return map[sentiment] || '😐';
}

export function severityColor(severity) {
  const map = {
    high:   '#ef4444',
    medium: '#f59e0b',
    low:    '#22c55e',
  };
  return map[severity] || '#94a3b8';
}

export function interestColor(level) {
  const map = {
    high:   '#22c55e',
    medium: '#f59e0b',
    low:    '#94a3b8',
  };
  return map[level] || '#94a3b8';
}

export function directionArrow(direction) {
  const map = {
    rising:  '↑',
    falling: '↓',
    stable:  '→',
  };
  return map[direction] || '→';
}

export function timeAgo(isoString) {
  if (!isoString) return '';
  const diff = Date.now() - new Date(isoString).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1)  return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24)  return `${hrs}h ago`;
  return `${Math.floor(hrs / 24)}d ago`;
}

export function truncate(str, n = 120) {
  if (!str) return '';
  return str.length > n ? str.slice(0, n) + '...' : str;
}

export function platformIcon(platform) {
  const map = {
    reddit:  '🤖',
    twitter: '🐦',
    x:       '🐦',
  };
  return map[platform?.toLowerCase()] || '💬';
}

export function scoreToPercent(score) {
  return Math.round(((score + 1) / 2) * 100);
}