# Implementation Plan: Godrej MHE Competitor Intelligence Platform (₹0 Stack)

> **Status:** Awaiting User Approval (Planning Phase Only — No Application Code Created Yet)

This implementation plan breaks the build into three sequential, phase-gated milestones that strictly adhere to `AGENTS.md` (₹0/month budget, public data only, SHA-256 change detection gate, `gemini-3.8-flash` 5 RPM / 20 RPD throttling, and Supabase keep-alive cadence).

---

## 1. Final Folder Tree

```text
Intillegence_deshboard/
├── AGENTS.md
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── app.py                                  # Streamlit multi-tab entrypoint & optional PIN gate
├── config/
│   ├── competitors.json                    # Godrej MHE baseline + Tier 1, 2, 3 competitors & URLs
│   └── keywords_india_mhe.csv              # Seed keywords across 12 India MHE buyer-journey buckets
├── docs/
│   ├── architecture.md                     # System architecture, DB schema, & quota guardrails
│   └── implementation_plan.md              # This phased build plan
├── supabase/
│   └── schema.sql                          # pgvector extension, 8 tables, indexes, match_brochure_chunks RPC
├── src/
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                       # Env/secrets loader, model constants, tier/bucket enums
│   │   ├── db.py                           # Supabase client wrapper, upsert helpers, keep-alive touch
│   │   ├── llm.py                          # google-genai wrapper, 3.8-flash 15s throttle + backoff, embeddings
│   │   └── hashing.py                      # Text normalization & SHA-256 hash helper
│   ├── pipelines/
│   │   ├── __init__.py
│   │   ├── crawl_sites.py                  # Playwright + trafilatura + PyMuPDF + diff gate + spec/chunk AI
│   │   ├── fetch_news.py                   # Google News RSS (India) + URL dedupe + flash-lite summary
│   │   ├── track_serp.py                   # Serper (--mode=baseline) & SerpApi (--mode=monthly, <=250/mo)
│   │   ├── generate_battlecards.py         # Tier 1 aggregator + gemini-3.8-flash SWOT/battle cards
│   │   └── send_digest.py                  # Monday morning HTML email builder & Gmail SMTP sender
│   └── ui/
│       ├── __init__.py
│       ├── styles.py                       # Executive CSS theme, status badges, KPI card helpers
│       ├── tab_radar.py                    # Tab 1: Competitor Radar (changes + India news)
│       ├── tab_specs.py                    # Tab 2: Product Spec Matrix (Godrej vs competitors)
│       ├── tab_serp.py                     # Tab 3: India SERP Visibility & Content Gaps
│       ├── tab_battlecards.py              # Tab 4: Battle Cards & SWOT (Public-Data Draft badge)
│       └── tab_brochure_qa.py              # Tab 5: Brochure Q&A (pgvector RAG + citations)
├── tests/
│   ├── __init__.py
│   ├── test_hashing_and_chunking.py        # Unit tests for SHA-256 change gate & PDF chunk overlap
│   ├── test_llm_rate_limiter.py            # Mocked tests for 3.8-flash throttling & retry/backoff
│   ├── test_serp_budget_guard.py           # Unit tests enforcing <=250 monthly SerpApi query cap
│   ├── test_pipelines_smoke.py             # Offline mocked smoke tests for crawl/news/battlecard/digest
│   └── test_db_schema_contract.py          # Validates schema.sql & seed JSON/CSV integrity
└── .github/
    └── workflows/
        ├── weekly_intel.yml                # Mon & Thu cron: crawl + news (+ Mon battlecards + email)
        └── monthly_serp.yml                # 1st of month cron: track_serp.py --mode=monthly
```

---

## 2. Exact 3-Phase Build Breakdown

### Phase 1: Repository Foundation, Database Schema, Crawler & News Pipelines
**Goal:** Establish project scaffolding, seed competitor targets, provision Supabase schema, and verify SHA-256 change-gated website/PDF crawling and India Google News ingestion.

1. **Repo & Config Foundation:**
   - Create `.gitignore`, `.env.example`, `requirements.txt`, and `src/core/` (`config.py`, `db.py`, `llm.py`, `hashing.py`).
   - Author `config/competitors.json` with **Godrej MHE** (tier `0` reference) plus all required competitors:
     - **Tier 1:** Toyota Material Handling India, KION Group (Linde Material Handling, Dematic, STILL, Baoli), Jungheinrich India, Yale, Crown Equipment
     - **Tier 2:** Mitsubishi Logisnext, Hyundai Material Handling, Maini Materials Movement, Hyster
     - **Tier 3:** Nilkamal Material Handling, Voltas Material Handling, Bobcat/Doosan Material Handling, Komatsu Forklift, Hangcha, Anhui Heli
2. **Database Schema (`supabase/schema.sql`):**
   - Enable `pgvector` extension.
   - Define all 8 tables (`competitors`, `crawl_snapshots`, `products`, `brochure_chunks`, `news_events`, `serp_keywords`, `serp_rankings`, `battle_cards`), constraints, HNSW vector index on `brochure_chunks.embedding vector(768)`, and `match_brochure_chunks` RPC function.
3. **Ingestion Pipelines:**
   - Implement `src/pipelines/crawl_sites.py`:
     - Sync `config/competitors.json` to `competitors`.
     - Crawl HTML product/news pages via Playwright + `trafilatura`; discover and download PDF brochures and extract text via `pymupdf` (`fitz`).
     - Compute SHA-256 hash against latest `crawl_snapshots`; skip AI calls when unchanged.
     - On change: call `gemini-3.5-flash-lite` for structured `summary_json` + product specs upsert into `products`, and chunk/embed PDF brochures via `gemini-embedding-2` (`output_dimensionality=768`) into `brochure_chunks`.
   - Implement `src/pipelines/fetch_news.py`:
     - Query Google News RSS (`hl=en-IN&gl=IN&ceid=IN:en`) via `feedparser`.
     - Deduplicate against `news_events.url`.
     - Classify & summarize new items via `gemini-3.5-flash-lite` and insert into `news_events`.
4. **Phase 1 Gate / Verification:**
   - Run unit tests for SHA-256 hashing, chunking, and `competitors.json` + `schema.sql` validation.
   - Execute dry-run/limited crawl (`--tier 1 --limit 2`) and `fetch_news.py` to verify Supabase writes and zero-AI-call behavior on second consecutive run (change-detection verification).

---

### Phase 2: India SERP Intelligence, Tier 1 Battle Cards & Monday Email Digest
**Goal:** Build the 12-bucket India SERP tracker, throttled `gemini-3.8-flash` battle card generator, and HTML executive email digest.

1. **Keyword Seed (`config/keywords_india_mhe.csv`):**
   - Author curated India MHE keywords tagged across all 12 buyer-journey buckets (`Brand`, `Generic Product`, `Electric/Diesel/Reach/Stacker/Pallet`, `Industry`, `Buying Intent`, `Comparison`, `Problem-Based`, `Automation`, `Service/AMC`, `Tenders`, `Technical Specs`, `Competitor Discovery & Long-Tail`) with `priority` (`1` for monthly <=200 budget, `2`/`3` for baseline-only).
2. **SERP Pipeline (`src/pipelines/track_serp.py`):**
   - Seed `serp_keywords` from CSV.
   - Implement `--mode=baseline` (Serper.dev `SERPER_API_KEY`, `gl=in`) across all active keywords.
   - Implement `--mode=monthly` (SerpApi `SERPAPI_KEY`, `gl=in`) strictly on `priority=1` keywords with a hard programmatic cap (`<= 250` queries/month).
   - Store competitor & Godrej ranking positions in `serp_rankings`.
3. **Battle Cards Pipeline (`src/pipelines/generate_battlecards.py`):**
   - Aggregate latest public `crawl_snapshots`, `products`, `news_events`, and `serp_rankings` per Tier 1 competitor.
   - Invoke `gemini-3.8-flash` through `src/core/llm.py` (`time.sleep(15)` between calls + exponential backoff, strictly public data prompts) to generate `swot_json`, `strengths`, `weaknesses`, `objection_handling`, `winning_strategy` and upsert into `battle_cards`.
   - Produce weekly executive summary payload.
4. **Email Digest Pipeline (`src/pipelines/send_digest.py`):**
   - Query last 7 days of changes, product updates, India news, SERP movers, and Tier 1 battle card highlights.
   - Render clean inline-CSS HTML email (including the public-data disclaimer) and deliver via `smtplib` + Gmail SMTP (`GMAIL_SENDER` + `GMAIL_APP_PASSWORD`).
5. **Phase 2 Gate / Verification:**
   - Run unit tests for SerpApi 250-query cap guard and `gemini-3.8-flash` rate limiter/backoff.
   - Verify `--dry-run` HTML output of `send_digest.py` and offline smoke test of `generate_battlecards.py`.

---

### Phase 3: Private Streamlit Dashboard, GitHub Actions & Full Verification
**Goal:** Deliver the 5-tab executive dashboard, configure automated Mon/Thu and monthly GitHub Actions schedules, complete setup documentation, and run full verification tests.

1. **Streamlit Dashboard (`app.py` + `src/ui/`):**
   - `app.py` + `src/ui/styles.py`: Clean executive styling, sidebar filters, optional `DASHBOARD_PASSWORD` gate, cached Supabase queries.
   - `src/ui/tab_radar.py`: **Tab 1 — Competitor Radar** (weekly site/brochure changes + India news feed filtered by tier/competitor).
   - `src/ui/tab_specs.py`: **Tab 2 — Product Spec Matrix** (Godrej MHE vs. selected competitors; filters for category, capacity kg, lift height mm, battery type; Plotly visual comparison + CSV export).
   - `src/ui/tab_serp.py`: **Tab 3 — India SERP Visibility** (Top 3, Top 10, Share-of-Voice visibility score by domain, keyword table, content-gap opportunities).
   - `src/ui/tab_battlecards.py`: **Tab 4 — Battle Cards & SWOT** (prominent `"Public-Data Draft — Add Internal Pricing Offline"` badge, SWOT grid, objection handling, winning strategy).
   - `src/ui/tab_brochure_qa.py`: **Tab 5 — Brochure Q&A** (`gemini-embedding-2` query vector → `match_brochure_chunks` RPC → `gemini-3.8-flash` answer with clickable source brochure citations).
2. **GitHub Actions Workflows:**
   - `.github/workflows/weekly_intel.yml`:
     - Cron on **Monday & Thursday** (e.g., `30 1 * * 1,4` UTC = 07:00 IST) + `workflow_dispatch`.
     - Caches Playwright Chromium binaries (`~/.cache/ms-playwright`).
     - Always runs `crawl_sites.py` and `fetch_news.py` (guarantees Supabase read/write every 3–4 days to avoid 7-day pause).
     - Conditionally runs `generate_battlecards.py` and `send_digest.py` on Mondays (or when manually toggled).
   - `.github/workflows/monthly_serp.yml`:
     - Cron on the **1st of every month** (`0 2 1 * *` UTC) + `workflow_dispatch`.
     - Runs `track_serp.py --mode=monthly`.
3. **Documentation & Verification (`README.md` + `tests/`):**
   - Write step-by-step `README.md` covering free account creation and secret setup (Supabase, Google AI Studio, Serper.dev, SerpApi, Gmail App Password, GitHub Secrets, Streamlit Community Cloud).
   - Execute full `pytest` suite and Streamlit headless import/render checks.

---

## 3. Dependency List (`requirements.txt`)

All dependencies strictly align with the allowed ₹0 stack in `AGENTS.md`:

| Package | Purpose |
| :--- | :--- |
| `playwright` | Headless Chromium rendering for JS-heavy MHE product pages & PDF link discovery |
| `trafilatura` | Clean main-content extraction from HTML pages before hashing & AI parsing |
| `pymupdf` (`fitz`) | Fast text extraction from downloaded competitor PDF brochures |
| `feedparser` | Google News RSS (`hl=en-IN&gl=IN&ceid=IN:en`) parsing |
| `supabase` | Official Python client for Supabase PostgreSQL & `pgvector` RPC calls |
| `google-genai` | Official Google GenAI SDK (`gemini-3.5-flash-lite`, `gemini-3.8-flash`, `gemini-embedding-2`) |
| `google-search-results` | Official Python client for SerpApi (`--mode=monthly` Google India SERP) |
| `requests` | HTTP calls for Serper.dev (`--mode=baseline`), PDF downloads, and RSS canonical URL checks |
| `streamlit` | Private multi-tab executive dashboard |
| `plotly` | Interactive SERP share-of-voice and spec comparison charts |
| `pandas` | Data manipulation for spec matrix, SERP tables, and CSV seeding/exports |
| `pydantic` | Typed structured output schemas for Gemini JSON extraction & config validation |
| `python-dotenv` | Local `.env` credential loading |
| `pytest` | Unit, contract, and mocked pipeline verification tests |

*(Standard library modules used: `hashlib`, `smtplib`, `email.mime`, `json`, `csv`, `time`, `logging`, `argparse`, `os`, `re`, `datetime`.)*

---

## 4. Environment Variables Checklist

All credentials are read from `.env` locally, GitHub Repository Secrets in Actions, and Streamlit Secrets in Cloud deployment—never hardcoded.

| Variable Name | Required By | Source / How to Obtain (₹0) |
| :--- | :--- | :--- |
| `SUPABASE_URL` | All pipelines, Dashboard | Supabase Project Settings → API → Project URL |
| `SUPABASE_SERVICE_KEY` | Pipelines (GitHub Actions / CLI) | Supabase Project Settings → API → `service_role` key (server-side only; never expose in browser) |
| `SUPABASE_ANON_KEY` | Dashboard (optional read-only) or fallback | Supabase Project Settings → API → `anon` public key (if RLS allows read, or use service key in server-side Streamlit Secrets) |
| `GEMINI_API_KEY` | `crawl_sites`, `fetch_news`, `generate_battlecards`, Brochure Q&A | Google AI Studio (`aistudio.google.com`) → Create API Key (Free Tier) |
| `SERPER_API_KEY` | `track_serp.py --mode=baseline` | `serper.dev` free signup (2,500 one-time free queries) |
| `SERPAPI_KEY` | `track_serp.py --mode=monthly` | `serpapi.com` free account (250 searches/month) |
| `GMAIL_SENDER` | `send_digest.py` | Gmail address used to send the Monday digest |
| `GMAIL_APP_PASSWORD` | `send_digest.py` | Google Account → Security → 2-Step Verification → App Passwords |
| `DIGEST_RECIPIENTS` | `send_digest.py` | Comma-separated recipient emails for Monday digest |
| `DASHBOARD_PASSWORD` | `app.py` (optional) | Optional app-level access PIN for Streamlit UI defense-in-depth |

---

## 5. Awaiting Approval

Please review `docs/architecture.md` and this `docs/implementation_plan.md`. Reply with approval (or any requested adjustments to competitors, schema, buckets, or schedule) to begin **Phase 1**.
