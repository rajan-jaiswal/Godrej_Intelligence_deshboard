# Godrej MHE Competitor Intelligence Platform (₹0/Month Stack)

A production-ready, **₹0/month** Competitive Intelligence Platform comparing **Godrej Material Handling (MHE)** against 15 Indian and global MHE competitors (Tier 1–3) across websites, PDF brochures, Google News India, and Google India search rankings.

> **Public Data Only Guardrail:** Because Google AI Studio Free Tier permits training/human review on inputs, never add confidential Godrej pricing, tender bids, customer PII, or internal SFDC/ERP records to any pipeline, prompt, or Supabase table.

---

## Architecture & Stack Overview

- **Database (`supabase/schema.sql`)**: Supabase Free Tier PostgreSQL + `pgvector` (`768`-dim `brochure_chunks` + `match_brochure_chunks` RPC).
- **Seed & Connection Check (`src/db/seed_db.py`)**: Idempotently seeds `config/competitors.json` and `config/keywords_india_mhe.csv` into Supabase.
- **Pipelines (`src/pipelines/`, `requirements-pipeline.txt`)**:
  - `crawl_sites.py`: Playwright + `trafilatura` + `pymupdf` crawler with SHA-256 change detection before calling `gemini-3.5-flash-lite` or `gemini-embedding-2` (`768` dims).
  - `fetch_news.py`: Google News India RSS (`hl=en-IN&gl=IN&ceid=IN:en`) with URL deduplication + `gemini-3.5-flash-lite` summarization.
  - `track_serp.py`: 158 keywords across 12 India MHE buyer-journey buckets (`--mode=baseline` via Serper.dev, `--mode=monthly` via SerpApi capped at `<= 250` queries/month).
  - `generate_battlecards.py`: Weekly Tier 1 SWOT & battle cards via `gemini-3.8-flash` (throttled at 15s RPM / 20 RPD with exponential backoff).
  - `send_digest.py`: Monday morning HTML email report via Gmail SMTP SSL (`smtplib`).
- **Automation (`.github/workflows/`)**:
  - `weekly_intel.yml`: Runs Monday & Thursday (keeps Supabase Free Tier awake under the 7-day inactivity rule); runs battle cards & email digest on Mondays.
  - `monthly_serp.yml`: Runs on the 1st of every month for `track_serp --mode=monthly`.
- **Dashboard (`server/index.js` + `web/`)**: 16-page React + Vite + Tailwind + Express application backed directly by Supabase Free Tier PostgreSQL + `pgvector` (with Python Streamlit fallback in `app.py`).

---

## Quick Run Commands (React + Express + Supabase)

### Option A: Single-Command Production Server (`http://localhost:4000`)
```powershell
# From project root: build React frontend + start Express API/UI server
npm run build
npm start
```
Then open **`http://localhost:4000`** (if `DASHBOARD_PASSWORD` is set in `.env`, unlock with `Godrej@2233`).

### Option B: Two-Terminal Development Mode (Hot Reload)
- **Terminal 1 (Express API on port `4000`):**
  ```powershell
  npm run dev:server
  ```
- **Terminal 2 (Vite React dev UI on port `5173`, proxies `/api` to `4000`):**
  ```powershell
  npm run dev:web
  ```
Then open **`http://localhost:5173`**.

### Option C: Refresh Data Pipelines & Streamlit Fallback
```powershell
python -m src.pipelines.crawl_sites
python -m src.pipelines.enrich_product_images
python -m src.pipelines.fetch_news
python -m src.pipelines.generate_battlecards
streamlit run app.py
```

---

## Step-by-Step Setup (₹0/Month)

### 1. Supabase Free Tier Setup
1. Create a free project at [supabase.com](https://supabase.com).
2. Open **SQL Editor** → paste and execute `supabase/schema.sql`.
3. Open **Project Settings → API** and copy:
   - `SUPABASE_URL` (e.g. `https://<project-ref>.supabase.co`)
   - `SUPABASE_PUBLISHABLE_KEY` (`sb_publishable_...`) — or legacy `SUPABASE_ANON_KEY`
   - `SUPABASE_SECRET_KEY` (`sb_secret_...`) — or legacy `SUPABASE_SERVICE_KEY` (required by backend GitHub Actions pipelines to bypass RLS on writes)
   > `SupabaseRepo` checks keys in priority order: `SUPABASE_SECRET_KEY` → `SUPABASE_SERVICE_KEY` → `SUPABASE_PUBLISHABLE_KEY` → `SUPABASE_ANON_KEY`, with automatic fallback to `st.secrets`.

### 2. Free API Keys (Google AI Studio, Serper, SerpApi, Gmail)
1. **Google AI Studio (`GEMINI_API_KEY`)**: Visit [aistudio.google.com](https://aistudio.google.com) → **Get API key**.
2. **Serper.dev (`SERPER_API_KEY`)**: Free signup at [serper.dev](https://serper.dev) (2,500 one-time free queries for `--mode=baseline`).
3. **SerpApi (`SERPAPI_KEY`)**: Free account at [serpapi.com](https://serpapi.com) (250 searches/month for `--mode=monthly`).
4. **Gmail SMTP (`GMAIL_USER`, `GMAIL_APP_PASSWORD`, `DIGEST_RECIPIENTS`)**: Enable Google 2-Step Verification → **Security → App Passwords** → generate a 16-character App Password.

### 3. Local `.env` & Database Seeding
`.gitignore` automatically ignores `.env`, `.env.*` (except `.env.example`), and `.streamlit/secrets.toml`.

```bash
# Install full pipeline + dashboard + test dependencies locally:
pip install -r requirements-pipeline.txt
playwright install chromium

# Copy template and populate credentials in .env
cp .env.example .env

# Verify Supabase connection & seed competitors + 158 India MHE keywords
python -m src.db.seed_db

# Run all unit & UI smoke tests
python -m pytest -v

# Launch the 5-tab Streamlit dashboard locally
streamlit run app.py
```

### 4. GitHub Actions Secrets
In your GitHub repository → **Settings → Secrets and variables → Actions**, add:
- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY` (or `SUPABASE_SERVICE_KEY`)
- `GEMINI_API_KEY`
- `SERPAPI_KEY`
- `GMAIL_USER`
- `GMAIL_APP_PASSWORD`
- `DIGEST_RECIPIENTS`

Both `.github/workflows/weekly_intel.yml` and `.github/workflows/monthly_serp.yml` install `requirements-pipeline.txt` so heavy scraper packages never bloat Streamlit Cloud.

### 5. Streamlit Community Cloud Deployment (Private App)
1. Push this repository to GitHub (verify `.env` is NOT committed via `git status`).
2. Visit [share.streamlit.io](https://share.streamlit.io) → **Create app** → choose `app.py` (uses slim `requirements.txt`).
3. Set app visibility to **Private** (1 free private app included).
4. In **App Settings → Secrets**, paste:
   ```toml
   SUPABASE_URL = "https://qoehasohttkmsyvzqtyk.supabase.co"
   SUPABASE_SECRET_KEY = "sb_secret_..."
   SUPABASE_PUBLISHABLE_KEY = "sb_publishable_..."
   GEMINI_API_KEY = "your-google-ai-studio-key"
   DASHBOARD_PASSWORD = "optional-extra-passcode"
   ```
