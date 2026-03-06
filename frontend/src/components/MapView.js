import React, { useEffect, useRef } from 'react';

export default function MapView({ maps, search, loading }) {
  const mapRef    = useRef(null);
  const mapInst   = useRef(null);
  const markersRef = useRef([]);

  useEffect(() => {
    if (!mapRef.current) return;
    if (!window.L) return;

    const L = window.L;

    const center = (search && search.location)
      ? [search.location.lat, search.location.lon]
      : [-1.286389, 36.817223];

    const zoom = (search && search.location) ? 13 : 2;

    // Destroy old map before creating new one
    if (mapInst.current) {
      mapInst.current.remove();
      mapInst.current = null;
      markersRef.current = [];
    }

    // Small delay to ensure container is in DOM
    const timer = setTimeout(function() {
      if (!mapRef.current) return;

      try {
        mapInst.current = L.map(mapRef.current, {
          center: center,
          zoom: zoom,
          zoomControl: true,
        });

        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
          attribution: '© OpenStreetMap contributors',
        }).addTo(mapInst.current);

        // Search location marker
        if (search && search.location) {
          var searchMarker = L.circleMarker(center, {
            radius: 10,
            color: '#6366f1',
            fillColor: '#6366f1',
            fillOpacity: 0.8,
          })
            .addTo(mapInst.current)
            .bindPopup('<b>' + search.location.display_name + '</b>');
          markersRef.current.push(searchMarker);
        }

        // Place markers
        if (maps && maps.places) {
          maps.places.forEach(function(place) {
            if (!place.lat || !place.lon) return;
            var marker = L.circleMarker([place.lat, place.lon], {
              radius: 7,
              color: '#22c55e',
              fillColor: '#22c55e',
              fillOpacity: 0.7,
            })
              .addTo(mapInst.current)
              .bindPopup(
                '<b>' + place.name + '</b><br/>' +
                '<small>' + place.place_type + '</small><br/>' +
                '<small>' + (place.address || '') + '</small>'
              );
            markersRef.current.push(marker);
          });
        }
      } catch(e) {
        console.warn('Map init error:', e);
      }
    }, 200);

    return function() {
      clearTimeout(timer);
    };
  }, [maps, search]);

  // Cleanup on unmount
  useEffect(function() {
    return function() {
      if (mapInst.current) {
        mapInst.current.remove();
        mapInst.current = null;
      }
    };
  }, []);

  return (
    <div style={{ background: '#1e293b', borderRadius: 16, overflow: 'hidden' }}>
      <div style={{ padding: '14px 20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <span style={{ fontSize: 18 }}>Map Intelligence</span>
          {maps && maps.places && maps.places.length > 0 && (
            <span style={{ background: '#22c55e', color: '#fff', borderRadius: 10, padding: '2px 8px', fontSize: 11, fontWeight: 700 }}>
              {maps.places.length} places
            </span>
          )}
        </div>
        <span style={{ fontSize: 11, color: '#64748b' }}>{maps ? maps.source_used : 'OSM'}</span>
      </div>

      {loading ? (
        <div style={{ height: 320, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#6366f1' }}>
          Loading map data...
        </div>
      ) : (
        <div ref={mapRef} style={{ height: 320, width: '100%' }} />
      )}

      {maps && maps.places && maps.places.length > 0 && (
        <div style={{ padding: '12px 20px', borderTop: '1px solid #334155' }}>
          <div style={{ fontSize: 12, color: '#64748b', marginBottom: 8 }}>Nearby Places</div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {maps.places.slice(0, 6).map(function(p, i) {
              return (
                <span key={i} style={{
                  background: '#0f172a',
                  border: '1px solid #334155',
                  borderRadius: 8,
                  padding: '4px 10px',
                  fontSize: 12,
                  color: '#94a3b8',
                }}>
                  {p.name}
                </span>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}