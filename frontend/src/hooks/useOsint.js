// useOsint.js — Main data-fetching hook

import { useState, useCallback } from 'react';
import { api } from '../utils/api';

const INITIAL_STATE = {
  search:   null,
  news:     null,
  social:   null,
  maps:     null,
  trends:   null,
  analysis: null,
};

const INITIAL_LOADING = {
  search: false, news: false, social: false,
  maps: false, trends: false, analysis: false,
};

export function useOsint() {
  const [data, setData]       = useState(INITIAL_STATE);
  const [loading, setLoading] = useState(INITIAL_LOADING);
  const [errors, setErrors]   = useState({});
  const [query, setQuery]     = useState('');

  const setModule = (module, value) =>
    setData(prev => ({ ...prev, [module]: value }));

  const setLoad = (module, value) =>
    setLoading(prev => ({ ...prev, [module]: value }));

  const setError = (module, msg) =>
    setErrors(prev => ({ ...prev, [module]: msg }));

  const runSearch = useCallback(async (q) => {
    if (!q || q.trim().length < 2) return;
    const trimmed = q.trim();
    setQuery(trimmed);
    setData(INITIAL_STATE);
    setErrors({});

    // 1. Search engine
    setLoad('search', true);
    let searchResult = null;
    try {
      searchResult = await api.search(trimmed);
      setModule('search', searchResult);
    } catch (e) {
      setError('search', e.message);
    } finally {
      setLoad('search', false);
    }

    // 2-5. Collectors run in parallel
    const collectors = [
      { key: 'news',   fn: () => api.news(trimmed) },
      { key: 'social', fn: () => api.social(trimmed) },
      { key: 'maps',   fn: () => api.maps(trimmed) },
      { key: 'trends', fn: () => api.trends(trimmed) },
    ];

    collectors.forEach(({ key }) => setLoad(key, true));

    const results = await Promise.allSettled(
      collectors.map(({ fn }) => fn())
    );

    const collected = {};
    results.forEach((result, i) => {
      const key = collectors[i].key;
      setLoad(key, false);
      if (result.status === 'fulfilled') {
        setModule(key, result.value);
        collected[key] = result.value;
      } else {
        setError(key, result.reason?.message || 'Error');
      }
    });

    // 6. AI Analysis
    setLoad('analysis', true);
    try {
      const analysisBody = {
        query: trimmed,
        query_type:    searchResult?.query_type || 'topic',
        location_name: searchResult?.location?.display_name || '',
        news_articles: collected.news?.articles?.slice(0, 8)  || [],
        social_posts:  collected.social?.posts?.slice(0, 6)   || [],
        places:        collected.maps?.places?.slice(0, 5)    || [],
        trend_summary: {
          trend_direction: collected.trends?.trend_direction || '',
          interest_level:  collected.trends?.interest_level  || '',
          peak_interest:   collected.trends?.peak_interest   || 0,
        },
      };
      const analysis = await api.analyse(analysisBody);
      setModule('analysis', analysis);
    } catch (e) {
      setError('analysis', e.message);
    } finally {
      setLoad('analysis', false);
    }
  }, []);

  const isLoading = Object.values(loading).some(Boolean);

  return { data, loading, errors, query, isLoading, runSearch };
}