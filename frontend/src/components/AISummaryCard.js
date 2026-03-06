import React from 'react';
import { sentimentColor, sentimentEmoji, severityColor, scoreToPercent, truncate } from '../utils/helpers';

function Card({ children, style }) {
  return (
    <div style={{
      background: '#1e293b',
      borderRadius: 16,
      padding: 20,
      marginBottom: 16,
      ...style,
    }}>
      {children}
    </div>
  );
}

export default function AISummaryCard({ analysis, loading }) {
  if (loading) return (
    <Card>
      <div style={{ textAlign: 'center', padding: 40, color: '#6366f1' }}>
        <div style={{ fontSize: 32, marginBottom: 8 }}>🤖</div>
        <div>Claude is analysing your search...</div>
      </div>
    </Card>
  );

  if (!analysis) return null;

  const scorePercent = scoreToPercent(analysis.sentiment_score || 0);
  const sColor = sentimentColor(analysis.sentiment);

  return (
    <div>
      {/* Summary */}
      <Card style={{ borderLeft: `4px solid ${sColor}` }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span style={{ fontSize: 20 }}>🤖</span>
            <span style={{ fontWeight: 700, fontSize: 16 }}>AI Intelligence Summary</span>
          </div>
          <span style={{ fontSize: 11, color: '#64748b', background: '#0f172a', padding: '4px 8px', borderRadius: 8 }}>
            {analysis.model_used || 'AI'}
          </span>
        </div>
        <p style={{ color: '#cbd5e1', lineHeight: 1.7, fontSize: 15 }}>
          {analysis.summary || 'No summary available.'}
        </p>

        {/* Sentiment bar */}
        <div style={{ marginTop: 16 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6, fontSize: 13, color: '#94a3b8' }}>
            <span>Sentiment {sentimentEmoji(analysis.sentiment)} {analysis.sentiment}</span>
            <span style={{ color: sColor, fontWeight: 700 }}>{scorePercent}%</span>
          </div>
          <div style={{ height: 6, background: '#334155', borderRadius: 3, overflow: 'hidden' }}>
            <div style={{
              height: '100%',
              width: `${scorePercent}%`,
              background: sColor,
              borderRadius: 3,
              transition: 'width 0.8s ease',
            }} />
          </div>
        </div>
      </Card>

      {/* Key themes */}
      {analysis.key_themes?.length > 0 && (
        <Card>
          <div style={{ fontWeight: 700, marginBottom: 12, fontSize: 14, color: '#94a3b8' }}>🏷️ KEY THEMES</div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {analysis.key_themes.map((t, i) => (
              <span key={i} style={{
                background: '#0f172a',
                border: '1px solid #334155',
                borderRadius: 20,
                padding: '4px 14px',
                fontSize: 13,
                color: '#a5b4fc',
              }}>{t}</span>
            ))}
          </div>
        </Card>
      )}

      {/* Entities */}
      {analysis.entities?.length > 0 && (
        <Card>
          <div style={{ fontWeight: 700, marginBottom: 12, fontSize: 14, color: '#94a3b8' }}>🧩 KEY ENTITIES</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {analysis.entities.slice(0, 6).map((e, i) => (
              <div key={i} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <div>
                  <span style={{ fontWeight: 600, fontSize: 14 }}>{e.name}</span>
                  <span style={{ marginLeft: 8, fontSize: 11, color: '#64748b', background: '#0f172a', padding: '2px 8px', borderRadius: 10 }}>
                    {e.entity_type}
                  </span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <div style={{ width: 60, height: 4, background: '#334155', borderRadius: 2, overflow: 'hidden' }}>
                    <div style={{ width: `${(e.relevance || 0) * 100}%`, height: '100%', background: '#6366f1' }} />
                  </div>
                  <span style={{ fontSize: 11, color: '#64748b' }}>{e.mentions}x</span>
                </div>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Flags */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        {analysis.risk_flags?.length > 0 && (
          <Card style={{ margin: 0 }}>
            <div style={{ fontWeight: 700, marginBottom: 12, fontSize: 14, color: '#ef4444' }}>⚠️ RISK FLAGS</div>
            {analysis.risk_flags.map((f, i) => (
              <div key={i} style={{ marginBottom: 10, paddingBottom: 10, borderBottom: i < analysis.risk_flags.length - 1 ? '1px solid #1e293b' : 'none' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <span style={{ fontWeight: 600, fontSize: 13 }}>{f.title}</span>
                  <span style={{ fontSize: 11, color: severityColor(f.severity), fontWeight: 700 }}>{f.severity}</span>
                </div>
                <p style={{ fontSize: 12, color: '#94a3b8', lineHeight: 1.5 }}>{truncate(f.description, 100)}</p>
              </div>
            ))}
          </Card>
        )}

        {analysis.opportunity_flags?.length > 0 && (
          <Card style={{ margin: 0 }}>
            <div style={{ fontWeight: 700, marginBottom: 12, fontSize: 14, color: '#22c55e' }}>✅ OPPORTUNITIES</div>
            {analysis.opportunity_flags.map((f, i) => (
              <div key={i} style={{ marginBottom: 10, paddingBottom: 10, borderBottom: i < analysis.opportunity_flags.length - 1 ? '1px solid #1e293b' : 'none' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 4 }}>
                  <span style={{ fontWeight: 600, fontSize: 13 }}>{f.title}</span>
                  <span style={{ fontSize: 11, color: severityColor(f.severity), fontWeight: 700 }}>{f.severity}</span>
                </div>
                <p style={{ fontSize: 12, color: '#94a3b8', lineHeight: 1.5 }}>{truncate(f.description, 100)}</p>
              </div>
            ))}
          </Card>
        )}
      </div>

      {/* Recommendations */}
      {analysis.recommendations?.length > 0 && (
        <Card>
          <div style={{ fontWeight: 700, marginBottom: 12, fontSize: 14, color: '#94a3b8' }}>💡 RECOMMENDATIONS</div>
          {analysis.recommendations.map((r, i) => (
            <div key={i} style={{ display: 'flex', gap: 10, marginBottom: 8, fontSize: 14, color: '#cbd5e1' }}>
              <span style={{ color: '#6366f1', fontWeight: 700 }}>{i + 1}.</span>
              <span>{r}</span>
            </div>
          ))}
        </Card>
      )}
    </div>
  );
}