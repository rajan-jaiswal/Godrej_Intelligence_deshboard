# Architecture Blueprint: Godrej MHE Competitor Intelligence Platform (₹0 Stack)

## 1. Executive Summary & Constraints

This document defines the production architecture for the **Godrej Material Handling (MHE) Competitor Intelligence Platform**, engineered to run at **₹0/month** across all infrastructure, AI inference, search intelligence, database storage, and automation layers.

### Core Architectural Tenets
1. **Strict ₹0/Month Stack:** Built exclusively on Python 3.11+, Supabase Free Tier (`PostgreSQL` + `pgvector`), Google AI Studio Free Tier (`google-genai`), Serper.dev (baseline free credits), SerpApi Free Tier (250 searches/month), GitHub Actions Free Tier, Gmail SMTP (App Password), and Streamlit Community Cloud.
2. **Public Data Only (Zero Confidentiality Risk):** Because Google AI Studio Free Tier permits input review/training, no confidential Godrej pricing, tender bids, customer PII, or internal SFDC/ERP records ever enter prompts, scripts, or Supabase tables. Internal commercial overlays happen strictly offline or in-session without persistence to AI prompts.
3. **Change-Detection-First Quota Conservation:** Every crawled HTML page and downloaded PDF is normalized and SHA-256 hashed against the latest `crawl_snapshots` entry before invoking any LLM or embedding endpoint. Unchanged pages consume **0 AI tokens**.
4. **Tiered AI Model Routing:**
   - High-volume extraction & news summarization → `gemini-3.5-flash-lite`
   - Strategic synthesis (Tier 1 SWOT, battle cards, weekly executive summary, Brochure RAG answer generation) → `gemini-3.8-flash` (throttled to `<= 4 RPM` with `time.sleep(15)` + exponential backoff to respect `5 RPM / 20 RPD` free-tier ceilings)
   - Vector embeddings → `gemini-embedding-2` with `output_dimensionality=768`
5. **Supabase Keep-Alive Guarantee:** Free-tier Supabase projects pause after 7 days of inactivity. GitHub Actions runs on **Monday and Thursday** (3–4 day cadence), and every scheduled pipeline—including the monthly SERP job—reads and writes to Supabase.

---

## 2. System Architecture Diagram

```mermaid
flowchart TD
    subgraph Sources["Public Intelligence Sources (India & Global)"]
        WEB["Competitor Websites & PDF Brochures<br/>(Godrej Baseline + Tier 1–3)"]
        GNEWS["Google News RSS<br/>(hl=en-IN&gl=IN&ceid=IN:en)"]
        SERP["Google India SERP (gl=in)<br/>Serper.dev (Baseline) / SerpApi (Monthly)"]
    end

    subgraph Orchestration["GitHub Actions Automation (₹0)"]
        W_MON_THU["weekly_intel.yml<br/>(Mon & Thu Cron)"]
        W_MONTHLY["monthly_serp.yml<br/>(1st of Month Cron)"]
    end

    subgraph Pipelines["Python 3.11+ Pipelines (src/pipelines/)"]
        P_CRAWL["crawl_sites.py<br/>Playwright + trafilatura + PyMuPDF<br/>SHA-256 Diff Gate"]
        P_NEWS["fetch_news.py<br/>feedparser + URL Dedupe"]
        P_SERP["track_serp.py<br/>--mode=baseline | --mode=monthly"]
        P_BATTLE["generate_battlecards.py<br/>Tier 1 Aggregator (Mon only)"]
        P_DIGEST["send_digest.py<br/>HTML Report via Gmail SMTP (Mon only)"]
    end

    subgraph AI["Google AI Studio Free Tier (google-genai)"]
        M_LITE["gemini-3.5-flash-lite<br/>Page Diffs, Specs, News"]
        M_FLASH["gemini-3.8-flash (5 RPM / 20 RPD)<br/>SWOT, Battle Cards, RAG Q&A"]
        M_EMBED["gemini-embedding-2 (768d)<br/>Brochure Chunks & Queries"]
    end

    subgraph Storage["Supabase Free Tier (PostgreSQL + pgvector)"]
        DB_CORE[("competitors, crawl_snapshots,<br/>products, news_events")]
        DB_VEC[("brochure_chunks vector(768)<br/>match_brochure_chunks RPC")]
        DB_SEO[("serp_keywords, serp_rankings")]
        DB_STRAT[("battle_cards")]
    end

    subgraph Delivery["Private Delivery Channels"]
        EMAIL["Monday Morning Executive Email<br/>(Gmail SMTP + App Password)"]
        UI["Private Streamlit Dashboard<br/>(Streamlit Community Cloud)"]
    end

    W_MON_THU --> P_CRAWL
    W_MON_THU --> P_NEWS
    W_MON_THU -- "Monday Only" --> P_BATTLE
    W_MON_THU -- "Monday Only" --> P_DIGEST
    W_MONTHLY --> P_SERP

    WEB --> P_CRAWL
    GNEWS --> P_NEWS
    SERP --> P_SERP

    P_CRAWL -- "Changed text / new PDF" --> M_LITE
    P_CRAWL -- "New brochure chunks" --> M_EMBED
    P_NEWS --> M_LITE
    P_BATTLE -- "Throttled 4 RPM" --> M_FLASH

    P_CRAWL --> DB_CORE
    P_CRAWL --> DB_VEC
    P_NEWS --> DB_CORE
    P_SERP --> DB_SEO
    P_BATTLE --> DB_STRAT

    DB_CORE --> P_BATTLE
    DB_SEO --> P_BATTLE
    DB_CORE --> P_DIGEST
    DB_SEO --> P_DIGEST
    DB_STRAT --> P_DIGEST
    P_DIGEST --> EMAIL

    DB_CORE --> UI
    DB_VEC --> UI
    DB_SEO --> UI
    DB_STRAT --> UI
    UI -- "Query Embedding" --> M_EMBED
    UI -- "Grounded Answer" --> M_FLASH
```

---

## 3. Free-Tier Capacity & Quota Budget

| Component | Service / Tier | Hard Free-Tier Limit | Platform Usage & Guardrail |
| :--- | :--- | :--- | :--- |
| **Database & Vectors** | Supabase Free Tier | 500 MB DB, 2 GB egress/mo, pauses after 7d idle | Raw HTML discarded; only cleaned markdown, JSON specs, and 768-dim brochure chunks stored. Mon/Thu cron prevents idle pause. |
| **Bulk Extraction AI** | `gemini-3.5-flash-lite` | Free tier generous RPM/RPD | Used only on pages/PDFs with a changed SHA-256 hash and new deduplicated RSS items. |
| **Strategic Reasoning AI** | `gemini-3.8-flash` | **5 RPM / 20 RPD** | Monday `generate_battlecards.py` processes 5 Tier 1 competitor groups + 1 executive summary (6–9 RPD total), sleeping 15s between calls with exponential backoff. Remaining daily quota supports interactive Brochure Q&A in Streamlit. |
| **Embeddings** | `gemini-embedding-2` | `output_dimensionality=768` | Only newly discovered or modified PDF brochures are chunked (~1,000 chars, 150-char overlap) and embedded. |
| **Baseline SERP Audit** | Serper.dev | 2,500 one-time free queries | Runs once via `--mode=baseline` across all ~120–180 seeded keywords in `config/keywords_india_mhe.csv`. |
| **Monthly SERP Tracker** | SerpApi Free Tier | **250 searches / month** | Runs on the 1st of each month via `--mode=monthly` strictly filtered to `priority = 1 AND active = true` (capped at <= 200 keywords). |
| **Workflow Runner** | GitHub Actions | Unlimited on public repos / 2,000 min/mo on private | Playwright Chromium cached via `actions/cache`; typical Mon/Thu run takes 4–8 min (~60 min/mo total). |
| **Alert Delivery** | Gmail SMTP | 500 emails / day | 1 HTML digest email every Monday morning via `smtplib` + App Password. |
| **Dashboard Hosting** | Streamlit Community Cloud | 1 private app free | Hosts `app.py` connected to Supabase + Google AI Studio via Streamlit Secrets, plus optional PIN gate. |

---

## 4. Database Schema Design (`supabase/schema.sql`)

All tables live in PostgreSQL (`public` schema) with `pgvector` enabled (`CREATE EXTENSION IF NOT EXISTS vector;`).

### Entity-Relationship Overview

```mermaid
erDiagram
    competitors ||--o{ crawl_snapshots : "has"
    competitors ||--o{ products : "offers"
    competitors ||--o{ brochure_chunks : "publishes"
    competitors ||--o{ news_events : "mentioned_in"
    competitors ||--o{ battle_cards : "profiled_by"
    serp_keywords ||--o{ serp_rankings : "ranks_in"

    competitors {
        uuid id PK
        text name UK
        int tier
        text domain
        jsonb urls_json
        boolean active
    }
    crawl_snapshots {
        uuid id PK
        uuid competitor_id FK
        text url
        text content_hash
        text raw_markdown
        jsonb summary_json
        boolean detected_change
        timestamptz crawled_at
    }
    products {
        uuid id PK
        uuid competitor_id FK
        text model_name
        text category
        numeric capacity_kg
        numeric lift_height_mm
        text battery_type
        jsonb safety_features
        jsonb telematics
        jsonb automation_features
        jsonb specs_json
        text source_url
        timestamptz updated_at
    }
    brochure_chunks {
        uuid id PK
        uuid competitor_id FK
        text source_url
        text chunk_text
        vector_768 embedding
        timestamptz created_at
    }
    news_events {
        uuid id PK
        uuid competitor_id FK
        text title
        text url UK
        text source_name
        timestamptz published_at
        text category
        text ai_summary
        timestamptz created_at
    }
    serp_keywords {
        uuid id PK
        text keyword UK
        text bucket
        int priority
        boolean active
    }
    serp_rankings {
        uuid id PK
        uuid keyword_id FK
        text domain
        int position
        text url
        text title
        timestamptz checked_at
    }
    battle_cards {
        uuid id PK
        uuid competitor_id FK
        jsonb swot_json
        text strengths
        text weaknesses
        text objection_handling
        text winning_strategy
        timestamptz updated_at
    }
```

### Table & Index Specifications
1. **`competitors`**:
   - `id uuid PRIMARY KEY DEFAULT gen_random_uuid()`
   - `name text UNIQUE NOT NULL`
   - `tier int NOT NULL CHECK (tier IN (0, 1, 2, 3))` (`0` = Godrej MHE baseline reference; `1..3` = competitor tiers)
   - `domain text NOT NULL`
   - `urls_json jsonb NOT NULL DEFAULT '{}'::jsonb` (stores `product_urls`, `news_urls`, `brochure_seed_urls`, `news_keywords`)
   - `active boolean NOT NULL DEFAULT true`
2. **`crawl_snapshots`**:
   - Indexed on `(competitor_id, url, crawled_at DESC)` so the crawler fetches the latest `content_hash` per URL in one indexed query.
   - `detected_change boolean NOT NULL DEFAULT false` flags rows that changed relative to the previous snapshot (powers Tab 1 and Monday digest).
3. **`products`**:
   - Unique key on `(competitor_id, model_name)` for clean idempotent upserts when specs update.
   - Numeric columns (`capacity_kg`, `lift_height_mm`) enable range sliders and accurate sorting in Tab 2 Product Spec Matrix; `specs_json` preserves full unstructured specs (load center, turning radius, travel speed, mast stages).
4. **`brochure_chunks` & `match_brochure_chunks`**:
   - `embedding vector(768)` indexed with `ivfflat` or `hnsw` using `vector_cosine_ops` (HNSW works well even on small/empty tables without requiring pre-populated training centroids).
   - Unique/dedupe check on `(competitor_id, source_url)` before re-inserting chunks when a PDF's SHA-256 hash changes (prevents stale duplicate chunks).
   - RPC function:
     ```sql
     match_brochure_chunks(
       query_embedding vector(768),
       match_count int DEFAULT 6,
       filter_competitor_id uuid DEFAULT NULL
     )
     ```
     Returns `id, competitor_id, competitor_name, source_url, chunk_text, similarity` ordered by `1 - (embedding <=> query_embedding) DESC`.
5. **`news_events`**:
   - `url text UNIQUE NOT NULL` guarantees deduplication across overlapping RSS runs and multi-keyword queries.
6. **`serp_keywords` & `serp_rankings`**:
   - `serp_keywords.bucket` constrained or standardized to the 12 buyer-journey buckets; `priority` (`1` = monthly SerpApi tracked, `2`/`3` = baseline Serper-only or ad-hoc).
   - `serp_rankings` stores historical snapshots per `checked_at` timestamp so month-over-month position deltas can be computed for Monday digest and Tab 3.
7. **`battle_cards`**:
   - `competitor_id uuid UNIQUE REFERENCES competitors(id)` (one latest living battle card per competitor, updated every Monday for Tier 1).

---

## 5. Ingestion & AI Pipeline Architecture (`src/pipelines/`)

### 5.1 Shared Core Layer (`src/core/`)
To prevent duplicated logic and enforce `AGENTS.md` guardrails across all 5 pipelines and the UI:
- `config.py`: Loads `.env` / Streamlit secrets, validates required keys per module, exposes tier definitions and model constants (`gemini-3.5-flash-lite`, `gemini-3.8-flash`, `gemini-embedding-2`).
- `db.py`: Singleton Supabase client wrapper with typed helpers (`get_active_competitors`, `get_latest_snapshot_hash`, `upsert_products`, `replace_brochure_chunks`, `record_keepalive_touch`).
- `llm.py`: Google GenAI SDK (`google-genai`) wrapper enforcing:
  - Exponential backoff with jitter on `429` / `503` / transient errors.
  - Mandatory `time.sleep(15)` rate-limiter lock around `gemini-3.8-flash` calls (`<= 4 RPM`).
  - Structured JSON output schemas (via Pydantic / `response_mime_type="application/json"`) for product specs, page change summaries, news categorization, and SWOT/battle cards.
  - Public-data-only system prompt guardrail header.

### 5.2 Pipeline 1: `crawl_sites.py` (Website + PDF Brochure Crawler)
1. **Sync Seed:** Reads `config/competitors.json` and upserts into `competitors` table.
2. **Fetch Layer:**
   - Uses Playwright (`chromium`, headless, stealth user-agent, 30s timeout, networkidle/domcontentloaded fallback) to render JS-heavy MHE product pages and discover `.pdf` brochure links on product pages.
   - Extracts clean main-body markdown/text with `trafilatura`.
   - Downloads discovered or seeded `.pdf` files into memory/temp buffer (capped at e.g. 25 MB per PDF) and extracts text page-by-page using `pymupdf` (`fitz`).
3. **SHA-256 Change Gate:**
   - Normalizes whitespace and computes `hashlib.sha256(cleaned_text.encode("utf-8")).hexdigest()`.
   - Compares against latest `crawl_snapshots.content_hash` for `(competitor_id, url)`.
   - **If unchanged:** Logs skip; writes nothing or updates heartbeat only if needed; **0 Gemini calls**.
   - **If changed or new:**
     - Inserts new `crawl_snapshots` row (`detected_change = True` if a prior snapshot existed, `False` on initial baseline seed or configurable).
     - Calls `gemini-3.5-flash-lite` to extract: (a) concise change summary JSON (`what_changed`, `significance_score`, `launch_or_spec_update`) and (b) list of structured product specifications (`model_name`, `category`, `capacity_kg`, `lift_height_mm`, `battery_type`, `safety_features`, `telematics`, `automation_features`, `specs_json`) → upserted into `products`.
     - For PDFs: chunks text (~1,000 characters with 150-character overlap), embeds batches using `gemini-embedding-2` (`output_dimensionality=768`), deletes old chunks for that `(competitor_id, source_url)`, and inserts fresh rows into `brochure_chunks`.

### 5.3 Pipeline 2: `fetch_news.py` (India MHE News Monitor)
1. Queries Google News RSS (`https://news.google.com/rss/search?q=...&hl=en-IN&gl=IN&ceid=IN:en`) via `feedparser` for each active competitor's India search queries plus general Indian MHE industry queries (warehouse automation, intralogistics, lithium-ion forklifts).
2. Normalizes RSS redirect URLs / canonical links and checks existing `news_events.url` in Supabase.
3. Only unseen articles proceed to `gemini-3.5-flash-lite` to classify (`Product Launch`, `Facility/Capex`, `Partnership/Deal`, `Leadership/Financial`, `Automation/Tech`, `General`) and produce a 2-sentence competitive impact summary.
4. Inserts into `news_events` (idempotent on `url`).

### 5.4 Pipeline 3: `track_serp.py` (India SERP Intelligence)
1. **Keyword Seeding:** Loads `config/keywords_india_mhe.csv` covering all **12 buyer-journey buckets**:
   1. `Brand` (e.g., Godrej forklift, Toyota forklift India, Linde forklift)
   2. `Generic Product` (forklift price India, material handling equipment India)
   3. `Electric / Diesel / Reach / Stacker / Pallet` (electric forklift India, reach truck, electric pallet stacker)
   4. `Industry` (FMCG warehouse forklift, pharma cold storage reach truck, e-commerce intralogistics, auto manufacturing MHE)
   5. `Buying Intent` (buy 3 ton forklift India, forklift dealer near me, forklift rental vs buy)
   6. `Comparison` (Godrej vs Toyota forklift, lithium ion vs lead acid forklift)
   7. `Problem-Based` (narrow aisle warehouse racking solution, cold storage forklift battery problem)
   8. `Automation` (AGV AMR warehouse India, ASRS automated storage India)
   9. `Service / AMC` (forklift AMC service India, forklift spare parts supplier)
   10. `Tenders` (forklift GeM tender, PSU material handling tender)
   11. `Technical Specs` (3 ton diesel forklift turning radius, 10m reach truck load capacity)
   12. `Competitor Discovery & Long-Tail` (best electric stacker manufacturer India, heavy duty 10 ton forklift suppliers)
2. **Execution Modes:**
   - `--mode=baseline`: Queries Serper.dev (`POST https://google.serper.dev/search`, `gl="in"`, `hl="en"`, `num=20`) using `SERPER_API_KEY` across all active keywords.
   - `--mode=monthly`: Queries SerpApi (`google` engine, `gl="in"`, `hl="en"`, `num=20`) using `SERPAPI_KEY` strictly on `priority = 1` keywords, with a hard runtime guard aborting before exceeding `250` queries/month.
3. Matches returned domains against tracked competitor domains + Godrej MHE + top organic domains, and inserts timestamped ranking rows into `serp_rankings`.

### 5.5 Pipeline 4: `generate_battlecards.py` (Weekly Tier 1 Strategy Synthesis)
1. Runs on Mondays (or via manual CLI `--competitor` flag).
2. Queries Supabase for each Tier 1 competitor's last 30 days of `crawl_snapshots` (`detected_change = true`), top `products`, recent `news_events`, and latest `serp_rankings` vs Godrej MHE.
3. Sends strictly public aggregated data to `gemini-3.8-flash` (respecting `15s` inter-call throttle + exponential backoff) to produce structured JSON:
   - `swot_json` (`strengths`, `weaknesses`, `opportunities`, `threats`)
   - `strengths` / `weaknesses` summaries
   - `objection_handling` (sales talk tracks when a prospect brings up that competitor)
   - `winning_strategy` (how Godrej MHE wins on total cost of ownership, India service network, etc., without inventing internal pricing)
4. Upserts into `battle_cards` and stores/returns a concise Monday Executive Summary for `send_digest.py`.

### 5.6 Pipeline 5: `send_digest.py` (Monday Morning Executive Email)
1. Queries the past 7 days of:
   - Website/brochure changes (`crawl_snapshots` where `detected_change = true`)
   - Newly extracted or updated models (`products`)
   - Top India MHE `news_events`
   - Latest SERP Top-10 movers & share-of-voice snapshot (`serp_rankings`)
   - Updated Tier 1 `battle_cards` highlights
2. Renders a clean, responsive inline-CSS HTML email template (readable on desktop and mobile Outlook/Gmail) with a clear disclaimer banner: *"Generated strictly from public sources. Add internal Godrej pricing offline."*
3. Sends via Python `smtplib` (`smtp.gmail.com:465` SSL or `587` STARTTLS) using `GMAIL_SENDER` + `GMAIL_APP_PASSWORD` to comma-separated `DIGEST_RECIPIENTS`.

---

## 6. Private Streamlit Dashboard Architecture (`app.py` + `src/ui/`)

- **Access Control:** Hosted as a Private App on Streamlit Community Cloud (free tier), reinforced by an optional environment-configured passcode gate (`DASHBOARD_PASSWORD`) in `app.py` for local or shared demos.
- **Caching:** Uses `@st.cache_data(ttl=600)` for Supabase reads so navigation across tabs feels instantaneous and minimizes DB egress.
- **5-Tab Navigation:**
  1. **Competitor Radar (`tab_radar.py`):** Tier/competitor filters, KPI cards (changes this week, new brochures, India news alerts), chronological change feed (`crawl_snapshots`), and tagged India news feed (`news_events`).
  2. **Product Spec Matrix (`tab_specs.py`):** Multi-select competitor comparison anchored to **Godrej MHE**, filters for `category`, `capacity_kg` range, `lift_height_mm` range, `battery_type`, and interactive comparison dataframe + Plotly scatter/bar spec comparison charts + CSV export.
  3. **India SERP Visibility (`tab_serp.py`):** Domain Share-of-Voice KPIs (Top 3 count, Top 10 count, weighted Visibility Score), Plotly horizontal bar chart of Share-of-Voice by competitor domain, filterable keyword-by-bucket ranking matrix, and "Content Gap Opportunities" (keywords where Tier 1/2 competitors rank Top 10 while Godrej MHE is > 10 or absent).
  4. **Battle Cards & SWOT (`tab_battlecards.py`):** Competitor selector, prominent warning badge **`Public-Data Draft — Add Internal Pricing Offline`**, 2x2 SWOT grid, Objection-Handling accordion, Winning Strategy panel, and an ephemeral (non-persisted) local "Session Notes / Offline Pricing Scratchpad" download option if sales engineers want to export a local copy.
  5. **Brochure Q&A (`tab_brochure_qa.py`):** Natural-language question input + optional competitor filter → embeds query via `gemini-embedding-2` (768 dims) → calls `match_brochure_chunks` RPC → passes retrieved chunks to `gemini-3.8-flash` (with retry/backoff) → renders grounded answer with clickable source brochure URLs and similarity scores.

---

## 7. Security, Reliability & Operational Guardrails

1. **Secrets Management:** `.env` (gitignored) locally; GitHub Actions Secrets for workflows; Streamlit Secrets (`st.secrets`) in cloud deployment. Zero secrets in code or logs.
2. **Playwright Resilience:** Sites occasionally block headless browsers or time out. `crawl_sites.py` isolates failures per URL (try/except per target), logs HTTP status/errors, continues the batch, and never crashes the entire workflow because one Tier 3 domain timed out.
3. **Graceful Degradation on AI Quota:** If `gemini-3.8-flash` hits daily RPD limits during an interactive Streamlit Brochure Q&A burst, the UI displays a clear rate-limit cooldown message rather than a raw stack trace; Monday battle cards run sequentially with 15s pauses and partial-progress checkpointing (only regenerating cards older than 6 days if re-run).
4. **Data Hygiene:** Only public URLs, public PDFs, public Google News RSS snippets, and public Google SERP results are ingested. Prompt templates explicitly instruct Gemini to return `"Not specified in public source"` rather than hallucinating capacities, lift heights, or prices.
