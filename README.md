# 🕵️ OSINT Intelligence Dashboard

A full-stack Open Source Intelligence (OSINT) dashboard that automatically 
collects and analyses public data from news, social media, maps and Google 
Trends — powered by Claude AI.

Built as a portfolio project to demonstrate full-stack development, API 
integration, AI-powered analysis and professional software engineering practices.

---

## 🖥️ Live Demo

![OSINT Dashboard](https://img.shields.io/badge/Status-Live-brightgreen)
![Tests](https://img.shields.io/badge/Tests-500%2B%20Passing-blue)
![Python](https://img.shields.io/badge/Python-3.12-yellow)
![React](https://img.shields.io/badge/React-18-61dafb)

---

## ✨ Features

- 🔍 **Smart Search** — Classifies queries as location, topic or mixed and geocodes locations automatically
- 📰 **News Collection** — Real-time news via NewsAPI with BBC/Reuters RSS fallback
- 💬 **Social Monitoring** — Reddit posts with OAuth and public JSON fallback
- 🗺️ **Interactive Maps** — Google Places integration with OpenStreetMap fallback
- 📈 **Trend Analysis** — Google Trends data via pytrends with estimated fallback
- 🤖 **AI Analysis** — Claude-powered intelligence reports with sentiment, entities, risk flags and recommendations
- 🗄️ **Smart Caching** — SQLite database caches results and stores search history
- 📱 **Mobile Friendly** — Responsive React frontend works on all screen sizes
- ⚡ **Graceful Fallbacks** — Every module works without API keys using free alternatives

---

## 🏗️ Architecture
```
osint-dashboard/
├── backend/
│   ├── module1_search/       # Query classification & geocoding
│   ├── module2_news/         # NewsAPI + RSS fallback
│   ├── module3_social/       # Reddit OAuth + public fallback
│   ├── module4_maps/         # Google Places + OpenStreetMap
│   ├── module5_trends/       # Google Trends via pytrends
│   ├── module6_analyser/     # Claude AI intelligence reports
│   ├── module7_database/     # SQLite caching & search history
│   ├── app.py                # Flask API factory
│   ├── config.py             # Central configuration
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/       # React UI components
    │   ├── hooks/            # useOsint data fetching hook
    │   └── utils/            # API calls & helpers
    └── package.json
```

---

## 🛠️ Tech Stack

### Backend
| Tool | Purpose |
|------|---------|
| Python 3.12 | Core language |
| Flask | REST API framework |
| SQLite | Caching and search history |
| Requests | HTTP client for external APIs |
| BeautifulSoup4 | RSS feed parsing |

### Frontend
| Tool | Purpose |
|------|---------|
| React 18 | UI framework |
| Recharts | Trend line charts |
| Leaflet.js | Interactive maps |
| Axios | HTTP client |

### External APIs
| API | Purpose | Free Tier |
|-----|---------|-----------|
| Anthropic Claude | AI analysis | No |
| NewsAPI | News articles | Yes (100/day) |
| Reddit API | Social posts | Yes |
| OpenStreetMap | Maps & geocoding | Yes |
| Google Places | Places & businesses | $200 free credit |
| Google Trends | Trend data | Yes |

---

## 🚀 Getting Started

### Prerequisites
- Python 3.12+
- Node.js 18+
- Git

### Backend Setup
```bash
# Clone the repository
git clone https://github.com/theothiongo942/osint-dashboard.git
cd osint-dashboard/backend

# Install dependencies
pip install -r requirements.txt

# Set up environment variables
cp .env.example .env
# Edit .env and add your API keys

# Run the backend
python app.py
```

Backend runs at `http://localhost:5050`

### Frontend Setup
```bash
cd frontend

# Install dependencies
npm install

# Start the development server
npm start
```

Frontend runs at `http://localhost:3000`

---

## 🔑 API Keys

Copy `backend/.env.example` to `backend/.env` and fill in your keys:
```env
ANTHROPIC_API_KEY=        # Claude AI — anthropic.com
NEWS_API_KEY=             # News articles — newsapi.org (free tier available)
REDDIT_CLIENT_ID=         # Reddit — reddit.com/prefs/apps (free)
REDDIT_CLIENT_SECRET=     # Reddit secret
GOOGLE_MAPS_API_KEY=      # Google Places — console.cloud.google.com (optional)
```

> **Note:** The dashboard works without any API keys using free fallbacks.
> For the best experience add at minimum `NEWS_API_KEY` (free) and `ANTHROPIC_API_KEY`.

---

## 🧪 Running Tests

Each module has a full test suite. Run from the `backend` folder:
```bash
# Run all module tests
python -m unittest module1_search.tests.test_search_engine -v
python -m unittest module2_news.tests.test_news_collector -v
python -m unittest module3_social.tests.test_social_collector -v
python -m unittest module4_maps.tests.test_maps_collector -v
python -m unittest module5_trends.tests.test_trends_collector -v
python -m unittest module6_analyser.tests.test_analyser -v
python -m unittest module7_database.tests.test_database -v
```

| Module | Tests |
|--------|-------|
| Module 1 — Search Engine | 105 |
| Module 2 — News Collector | 70 |
| Module 3 — Social Collector | 85 |
| Module 4 — Maps Collector | 76 |
| Module 5 — Trends Collector | 85 |
| Module 6 — AI Analyser | 92 |
| Module 7 — Database | 92 |
| **Total** | **605** |

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/search` | Classify and geocode a query |
| POST | `/api/news` | Collect news articles |
| POST | `/api/social` | Collect social media posts |
| POST | `/api/maps` | Fetch nearby places |
| POST | `/api/trends` | Get Google Trends data |
| POST | `/api/analyse` | Run Claude AI analysis |
| GET | `/api/database/history` | Get search history |
| GET | `/api/health` | API health check |

---

## 🗺️ How It Works

1. User enters a search query e.g. `floods in Nairobi`
2. **Module 1** classifies it as `MIXED` and geocodes `Nairobi` to lat/lon
3. **Modules 2-5** run in parallel collecting news, social posts, map data and trends
4. **Module 6** bundles all collected data and sends it to Claude API
5. Claude returns a structured intelligence report with summary, sentiment, entities, risk flags and recommendations
6. **Module 7** caches the results in SQLite for faster repeat searches
7. The **React frontend** displays everything in a mobile-friendly dashboard

---

## 🤝 Contributing

Pull requests are welcome! For major changes please open an issue first.

1. Fork the repository
2. Create your feature branch `git checkout -b feature/amazing-feature`
3. Commit your changes `git commit -m "Add amazing feature"`
4. Push to the branch `git push origin feature/amazing-feature`
5. Open a Pull Request

---

## 📄 License

MIT License — feel free to use this project however you like.

---

## 👤 Author

**Theodore Thiong'o**
- GitHub: [@theothiongo942](https://github.com/theothiongo942)

---

## 🙏 Acknowledgements

- [Anthropic](https://anthropic.com) for the Claude API
- [NewsAPI](https://newsapi.org) for news data
- [OpenStreetMap](https://openstreetmap.org) for free maps
- [Reddit](https://reddit.com) for social data
