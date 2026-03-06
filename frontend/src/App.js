import React, { useEffect } from 'react';
import { useOsint } from './hooks/useOsint';
import SearchBar from './components/SearchBar';
import AISummaryCard from './components/AISummaryCard';
import NewsFeed from './components/NewsFeed';
import SocialPanel from './components/SocialPanel';
import MapView from './components/MapView';
import TrendsChart from './components/TrendsChart';
import BusinessListings from './components/BusinessListings';
import SearchHistory from './components/SearchHistory';
import LoadingBar from './components/LoadingBar';

// Load Leaflet from CDN
function useLeaflet() {
  useEffect(() => {
    if (window.L) return;
    const script = document.createElement('script');
    script.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
    script.async = true;
    document.head.appendChild(script);
  }, []);
}

const styles = {
  app: {
    minHeight: '100vh',
    background: '#0f172a',
    color: '#e2e8f0',
    fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  },
  header: {
    background: '#1e293b',
    borderBottom: '1px solid #334155',
    padding: '14px 20px',
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    position: 'sticky',
    top: 0,
    zIndex: 50,
  },
  main: {
    maxWidth: 1200,
    margin: '0 auto',
    padding: '24px 16px',
  },
  grid2: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(340px, 1fr))',
    gap: 16,
    marginBottom: 16,
  },
  badge: (color) => ({
    background: color,
    borderRadius: 6,
    padding: '2px 8px',
    fontSize: 11,
    fontWeight: 700,
    color: '#fff',
  }),
};

export default function App() {
  useLeaflet();
  const { data, loading, errors, query, isLoading, runSearch } = useOsint();
  const hasResults = Object.values(data).some(Boolean);

  return (
    <div style={styles.app}>
      {/* Header */}
      <header style={styles.header}>
        <span style={{ fontSize: 22 }}>🕵️</span>
        <div>
          <div style={{ fontWeight: 800, fontSize: 16, letterSpacing: -0.5 }}>OSINT Dashboard</div>
          <div style={{ fontSize: 11, color: '#64748b' }}>Open Source Intelligence</div>
        </div>
        <div style={{ flex: 1 }} />
        <div style={{ display: 'flex', gap: 6 }}>
          {data.search?.query_type && (
            <span style={styles.badge('#6366f1')}>{data.search.query_type}</span>
          )}
          {data.analysis?.sentiment && (
            <span style={styles.badge(
              data.analysis.sentiment === 'positive' ? '#22c55e' :
              data.analysis.sentiment === 'negative' ? '#ef4444' : '#64748b'
            )}>{data.analysis.sentiment}</span>
          )}
        </div>
      </header>

      <main style={styles.main}>
        {/* Search bar */}
        <div style={{ marginBottom: 24 }}>
          <SearchBar onSearch={runSearch} isLoading={isLoading} />
        </div>

        {/* Search history — shown when no active search */}
        {!hasResults && !isLoading && (
          <>
            <div style={{ textAlign: 'center', padding: '40px 0 30px', color: '#475569' }}>
              <div style={{ fontSize: 48, marginBottom: 12 }}>🕵️</div>
              <div style={{ fontSize: 20, fontWeight: 700, marginBottom: 8, color: '#94a3b8' }}>
                OSINT Intelligence Dashboard
              </div>
              <div style={{ fontSize: 14, maxWidth: 400, margin: '0 auto', lineHeight: 1.6 }}>
                Search any location or topic to collect intelligence from
                news, social media, maps, and Google Trends — analysed by Claude AI.
              </div>
            </div>
            <SearchHistory onSearch={runSearch} />
          </>
        )}

        {/* Loading progress bar */}
        {isLoading && (
          <LoadingBar loading={loading} data={data} />
        )}

        {/* Results */}
        {hasResults && (
          <>
            {/* Query info bar */}
            {data.search && (
              <div style={{
                background: '#1e293b',
                borderRadius: 12,
                padding: '10px 16px',
                marginBottom: 16,
                display: 'flex',
                alignItems: 'center',
                gap: 10,
                flexWrap: 'wrap',
                fontSize: 13,
              }}>
                <span style={{ color: '#64748b' }}>Results for:</span>
                <span style={{ fontWeight: 700, color: '#e2e8f0' }}>"{query}"</span>
                {data.search.location && (
                  <>
                    <span style={{ color: '#334155' }}>•</span>
                    <span style={{ color: '#22c55e' }}>
                      📍 {data.search.location.display_name}
                    </span>
                  </>
                )}
                {data.search.keywords?.length > 0 && (
                  <>
                    <span style={{ color: '#334155' }}>•</span>
                    <span style={{ color: '#6366f1' }}>
                      🏷️ {data.search.keywords.slice(0, 4).join(', ')}
                    </span>
                  </>
                )}
              </div>
            )}

            {/* AI Summary — full width */}
            <div style={{ marginBottom: 16 }}>
              <AISummaryCard analysis={data.analysis} loading={loading.analysis} />
            </div>

            {/* Map — full width */}
            <div style={{ marginBottom: 16 }}>
              <MapView maps={data.maps} search={data.search} loading={loading.maps} />
            </div>

            {/* News + Social */}
            <div style={styles.grid2}>
              <NewsFeed news={data.news} loading={loading.news} />
              <SocialPanel social={data.social} loading={loading.social} />
            </div>

            {/* Trends + Business */}
            <div style={styles.grid2}>
              <TrendsChart trends={data.trends} loading={loading.trends} />
              <BusinessListings maps={data.maps} loading={loading.maps} />
            </div>

            {/* Search again history */}
            <div style={{ marginTop: 8 }}>
              <SearchHistory onSearch={runSearch} />
            </div>
          </>
        )}
      </main>

      <footer style={{
        textAlign: 'center',
        padding: '20px',
        color: '#334155',
        fontSize: 12,
        borderTop: '1px solid #1e293b',
      }}>
        OSINT Dashboard — Powered by Claude AI • OpenStreetMap • NewsAPI • Reddit
      </footer>
    </div>
  );
}