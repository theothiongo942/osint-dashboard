import React from 'react';
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from 'recharts';
import { interestColor, directionArrow } from '../utils/helpers';

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 8, padding: '8px 12px', fontSize: 12 }}>
      <div style={{ color: '#94a3b8', marginBottom: 4 }}>{label}</div>
      <div style={{ color: '#6366f1', fontWeight: 700 }}>Interest: {payload[0].value}</div>
    </div>
  );
}

export default function TrendsChart({ trends, loading }) {
  if (loading) return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ color: '#6366f1', textAlign: 'center', padding: 30 }}>📈 Loading trends...</div>
    </div>
  );

  if (!trends?.timeline?.length) return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ color: '#64748b', textAlign: 'center', padding: 30 }}>📈 No trend data available</div>
    </div>
  );

  const iColor = interestColor(trends.interest_level);
  const arrow  = directionArrow(trends.trend_direction);

  const chartData = trends.timeline.map(p => ({
    date:  (p.date || '').slice(5),
    value: p.value,
  }));

  const avg = Math.round(trends.average_interest || 0);

  return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 18 }}>📈</span>
          <span style={{ fontWeight: 700, fontSize: 15 }}>Google Trends</span>
        </div>
        <div style={{ display: 'flex', gap: 12, fontSize: 12 }}>
          <span style={{ color: iColor, fontWeight: 700 }}>{trends.interest_level} interest</span>
          <span style={{ color: '#94a3b8' }}>{arrow} {trends.trend_direction}</span>
        </div>
      </div>

      {/* Stats row */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 10, marginBottom: 16 }}>
        {[
          { label: 'Peak', value: trends.peak_interest, color: '#6366f1' },
          { label: 'Average', value: avg, color: iColor },
          { label: 'Direction', value: `${arrow} ${trends.trend_direction}`, color: '#94a3b8' },
        ].map((s, i) => (
          <div key={i} style={{ background: '#0f172a', borderRadius: 10, padding: '10px 12px', textAlign: 'center' }}>
            <div style={{ fontSize: 18, fontWeight: 700, color: s.color }}>{s.value}</div>
            <div style={{ fontSize: 11, color: '#64748b', marginTop: 2 }}>{s.label}</div>
          </div>
        ))}
      </div>

      {/* Chart */}
      <ResponsiveContainer width="100%" height={160}>
        <LineChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
          <XAxis dataKey="date" tick={{ fill: '#64748b', fontSize: 10 }} tickLine={false} />
          <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 10 }} tickLine={false} />
          <Tooltip content={<CustomTooltip />} />
          <ReferenceLine y={avg} stroke="#334155" strokeDasharray="4 4" />
          <Line
            type="monotone"
            dataKey="value"
            stroke="#6366f1"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, fill: '#6366f1' }}
          />
        </LineChart>
      </ResponsiveContainer>

      {/* Related queries */}
      {trends.related_queries?.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <div style={{ fontSize: 12, color: '#64748b', marginBottom: 8 }}>Related Queries</div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            {trends.related_queries.slice(0, 5).map((q, i) => (
              <span key={i} style={{
                background: '#0f172a',
                border: '1px solid #334155',
                borderRadius: 20,
                padding: '3px 10px',
                fontSize: 12,
                color: '#a5b4fc',
              }}>
                {q.title}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}