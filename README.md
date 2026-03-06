# OSINT Intelligence Dashboard

A full-stack open source intelligence dashboard that collects and analyses 
public data from news, social media, maps and Google Trends — powered by Claude AI.

## Features
- Real-time news collection via NewsAPI with RSS fallback
- Social media monitoring via Reddit
- Interactive maps via OpenStreetMap and Google Places
- Google Trends analysis
- AI-powered intelligence reports via Claude API
- SQLite caching and search history
- Mobile-friendly React frontend

## Tech Stack
- **Backend:** Python, Flask, SQLite
- **Frontend:** React, Recharts, Leaflet.js
- **AI:** Anthropic Claude API
- **Data:** NewsAPI, Reddit API, OpenStreetMap, Google Trends

## Setup

### Backend
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
# Add your API keys to .env
python app.py
```

### Frontend
```bash
cd frontend
npm install
npm start
```

## API Keys Required
- `ANTHROPIC_API_KEY` — Claude AI analysis
- `NEWS_API_KEY` — NewsAPI news collection
- `REDDIT_CLIENT_ID` and `REDDIT_CLIENT_SECRET` — Reddit social posts
- `GOOGLE_MAPS_API_KEY` — Google Places (optional, OSM works without it)

## Modules
1. Search Engine — Query classification and geocoding
2. News Collector — NewsAPI with RSS fallback
3. Social Collector — Reddit with public JSON fallback
4. Maps Collector — Google Places with OpenStreetMap fallback
5. Trends Collector — Google Trends via pytrends
6. AI Analyser — Claude-powered intelligence reports
7. Database — SQLite caching and search history
8. React Dashboard — Mobile-friendly frontend