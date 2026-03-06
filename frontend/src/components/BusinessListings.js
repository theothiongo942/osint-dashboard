import React from 'react';

const TYPE_ICONS = {
  hospital: '🏥', restaurant: '🍽️', school: '🏫', hotel: '🏨',
  bank: '🏦', pharmacy: '💊', supermarket: '🛒', cafe: '☕',
  police: '🚔', fire_station: '🚒', default: '📍',
};

function typeIcon(type) {
  const t = (type || '').toLowerCase();
  for (const [key, icon] of Object.entries(TYPE_ICONS)) {
    if (t.includes(key)) return icon;
  }
  return TYPE_ICONS.default;
}

export default function BusinessListings({ maps, loading }) {
  if (loading) return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ color: '#6366f1', textAlign: 'center', padding: 30 }}>🏢 Loading places...</div>
    </div>
  );

  if (!maps?.places?.length) return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ color: '#64748b', textAlign: 'center', padding: 30 }}>🏢 No places found</div>
    </div>
  );

  return (
    <div style={{ background: '#1e293b', borderRadius: 16, padding: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 18 }}>🏢</span>
          <span style={{ fontWeight: 700, fontSize: 15 }}>Business & Places</span>
          <span style={{ background: '#6366f1', color: '#fff', borderRadius: 10, padding: '2px 8px', fontSize: 11, fontWeight: 700 }}>
            {maps.places.length}
          </span>
        </div>
        <span style={{ fontSize: 11, color: '#64748b' }}>{maps.source_used}</span>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {maps.places.slice(0, 8).map((place, i) => (
          <div key={i} style={{
            background: '#0f172a',
            borderRadius: 12,
            padding: 12,
            display: 'flex',
            gap: 12,
            alignItems: 'flex-start',
          }}>
            <div style={{ fontSize: 24, flexShrink: 0 }}>{typeIcon(place.place_type)}</div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 2, color: '#e2e8f0' }}>
                {place.name}
              </div>
              <div style={{ fontSize: 12, color: '#64748b', marginBottom: 4, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                📍 {place.address || 'No address available'}
              </div>
              <div style={{ display: 'flex', gap: 10, fontSize: 11, flexWrap: 'wrap' }}>
                <span style={{ color: '#6366f1', background: '#1e293b', padding: '2px 8px', borderRadius: 8 }}>
                  {place.place_type}
                </span>
                {place.rating > 0 && (
                  <span style={{ color: '#f59e0b' }}>⭐ {place.rating}</span>
                )}
                {place.distance_km > 0 && (
                  <span style={{ color: '#64748b' }}>{place.distance_km} km</span>
                )}
                {place.opening_hours && (
                  <span style={{ color: '#22c55e' }}>{place.opening_hours}</span>
                )}
              </div>
              {(place.phone || place.website) && (
                <div style={{ display: 'flex', gap: 12, marginTop: 4, fontSize: 11, color: '#64748b' }}>
                  {place.phone && <span>📞 {place.phone}</span>}
                  {place.website && (
                    <a href={place.website} target="_blank" rel="noopener noreferrer"
                      style={{ color: '#6366f1', textDecoration: 'none' }}>
                      🌐 Website
                    </a>
                  )}
                </div>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}