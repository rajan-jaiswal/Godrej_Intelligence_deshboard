# Phase 3 Walkthrough: Deployment Split, Private 5-Tab Dashboard & End-to-End Verification

## 1. Deployment Fixes Applied
- **Slim Streamlit Cloud Dependencies (`requirements.txt`)**: Kept strictly to `streamlit`, `plotly`, `pandas`, `supabase`, `google-genai`, and `python-dotenv` for fast, lightweight Streamlit Community Cloud deploys.
- **Pipeline Dependencies (`requirements-pipeline.txt`)**: Includes `-r requirements.txt` plus heavy pipeline tools (`playwright`, `trafilatura`, `pymupdf`, `feedparser`, `google-search-results`, `requests`, `pydantic`, `pytest`). Updated `.github/workflows/weekly_intel.yml` and `.github/workflows/monthly_serp.yml` to install `requirements-pipeline.txt` and cache Playwright against it.
- **`SUPABASE_SECRET_KEY` & `SUPABASE_PUBLISHABLE_KEY` Support**: Updated `src/db/supabase_client.py` (`SupabaseRepo`) to resolve keys in order: `SUPABASE_SECRET_KEY` → `SUPABASE_SERVICE_KEY` → `SUPABASE_PUBLISHABLE_KEY` → `SUPABASE_ANON_KEY`, with automatic fallback to `st.secrets`. Updated `.env.example`, `.gitignore` (protecting `.env`, `.env.*`, `!.env.example`, `.streamlit/secrets.toml`), local gitignored `.env`, `send_digest.py` (`GMAIL_USER` fallback), both GitHub Actions workflows, and `README.md`.
- **Database Seed & Connection Check (`src/db/seed_db.py`)**: Added `python -m src.db.seed_db` to verify Supabase connectivity and idempotently upsert `config/competitors.json` and `config/keywords_india_mhe.csv`.

---

## 2. Private Streamlit Dashboard (`app.py` + `src/ui/`)
- **`app.py` & `src/ui/styles.py`**: Executive layout, `st.secrets` → environment hydration, optional `DASHBOARD_PASSWORD` gate, cached Supabase & Gemini clients, and clean offline-seed fallback when `.env`/secrets are not yet configured.
- **`src/ui/data_helpers.py`**: Unit-tested pure helpers for radar filtering, Godrej-anchored spec matrix comparison, India SERP Share-of-Voice & Content Gap computation, and `pgvector` Brochure RAG.
- **5 Interactive Tabs**:
  1. `src/ui/tab_radar.py` — **Competitor Radar** (Tier/competitor filters, KPI row, site/PDF change log, India MHE news feed)
  2. `src/ui/tab_specs.py` — **Product Spec Matrix** (Godrej MHE vs. selected competitors, category/power/capacity/lift filters, Plotly scatter chart, CSV export)
  3. `src/ui/tab_serp.py` — **India SERP Visibility** (Godrej Top 3/Top 10/Visibility Score KPIs, Plotly horizontal Share-of-Voice chart, Content-Gap Opportunities table, 12-bucket keyword ranking explorer)
  4. `src/ui/tab_battlecards.py` — **Battle Cards & SWOT** (Prominent `"Public-Data Draft — Add Internal Pricing Offline"` badge, 2x2 SWOT grid, objection handling, winning strategy, and local browser-only offline notes Markdown export)
  5. `src/ui/tab_brochure_qa.py` — **Brochure Q&A** (`gemini-embedding-2` 768d query → `match_brochure_chunks` RPC → `gemini-3.8-flash` grounded answer with clickable source brochure citations)
- **`README.md`**: Complete ₹0/month free-account setup guide (Supabase, Google AI Studio, Serper.dev, SerpApi, Gmail App Password, GitHub Secrets, Streamlit Community Cloud).

---

## 3. Verification Results

1. **Full Automated Test Suite (`python -m pytest -v`)**:
   - **29 / 29 tests passed** in `6.75s` across `tests/test_phase1.py` (11), `tests/test_phase2.py` (7), and `tests/test_phase3.py` (11).
   - Verified `requirements.txt` vs `requirements-pipeline.txt` split, `SupabaseRepo` key priority + `st.secrets` fallback, `.gitignore` rules, `seed_db.py` idempotent seeding, `GMAIL_USER` support, spec matrix filtering, SERP Share-of-Voice & Content Gap logic, Brochure RAG flow, and Streamlit `AppTest` rendering all 5 tabs cleanly.
2. **Live Supabase Check (`python -m src.db.seed_db`)**:
   - Connected to `https://qoehasohttkmsyvzqtyk.supabase.co` with `SUPABASE_PUBLISHABLE_KEY` and confirmed the `competitors` table exists (`schema.sql` applied). Received expected `401 / 42501 permission denied` for `anon` role until `SUPABASE_SECRET_KEY` (`sb_secret_...`) is added to `.env`.
3. **Local Streamlit Server Probe (`streamlit run app.py --server.headless true --server.port 8501`)**:
   - Server started on port `8501`, `GET /_stcore/health` returned `200 ok`, and `GET /` returned `200` (`7863` bytes).
