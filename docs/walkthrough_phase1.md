# Phase 1 Walkthrough: Foundation, Schema, Crawler & India News Pipelines

## 1. What Was Built in Phase 1

### Configuration & Seed Data
- **`.gitignore` & `.env.example`**: Excludes `.env`, Streamlit secrets, and caches; documents required environment variables for Supabase, Google AI Studio, Serper.dev, SerpApi, Gmail SMTP, and optional `DASHBOARD_PASSWORD`.
- **`requirements.txt`**: Pins only allowed ₹0-stack packages (`playwright`, `trafilatura`, `pymupdf`, `feedparser`, `supabase`, `google-genai`, `google-search-results`, `requests`, `streamlit`, `plotly`, `pandas`, `pydantic`, `python-dotenv`, `pytest`).
- **`config/competitors.json`**: Seeded **16 entries** — Godrej Material Handling (`tier: 0` baseline) plus Tier 1 (Toyota Material Handling India, KION Group [Linde/Dematic/STILL/Baoli], Jungheinrich India, Yale Material Handling, Crown Equipment), Tier 2 (Mitsubishi Logisnext, Hyundai Material Handling, Maini Materials Movement, Hyster), and Tier 3 (Nilkamal Material Handling, Voltas Material Handling / OM, Bobcat / Doosan, Komatsu Forklift, Hangcha Forklift, Anhui Heli).
- **`config/keywords_india_mhe.csv`**: Seeded **158 unique India MHE keywords** across all **12 buyer-journey buckets**, including **124 `priority=1` keywords** (safely within the 250/month SerpApi free quota).

### Database Schema (`supabase/schema.sql`)
- Enabled `pgcrypto` and `vector` (`pgvector`) extensions.
- Created all 8 tables (`competitors`, `crawl_snapshots`, `products`, `brochure_chunks`, `news_events`, `serp_keywords`, `serp_rankings`, `battle_cards`), HNSW cosine index on `brochure_chunks.embedding vector(768)`, and the `match_brochure_chunks` RPC function.

### Core Clients & Phase 1 Pipelines
- **`src/db/supabase_client.py` (`SupabaseRepo`)**: Typed CRUD/upsert helpers for competitors, snapshot hashes, products, batched `brochure_chunks`, vector RPC search, URL-deduplicated `news_events`, and `keep_alive_touch()` to prevent Supabase Free Tier 7-day inactivity pauses.
- **`src/ai/gemini_client.py` (`GeminiClient`, `RateLimiter`)**:
  - `gemini-3.5-flash-lite` for bulk webpage/PDF spec extraction and India news classification/summarization.
  - `gemini-3.8-flash` wrapped with `15.0s` minimum inter-call pacing (`<= 4 RPM`), `20 RPD` safety cap (`DailyQuotaExceededError`), and exponential backoff on `429`/`503`/`RESOURCE_EXHAUSTED` errors.
  - `gemini-embedding-2` configured with `output_dimensionality=768`.
  - Public-data-only guardrail injected into all prompts.
- **`src/pipelines/crawl_sites.py`**:
  - Syncs `config/competitors.json` to Supabase, renders pages with Playwright Chromium, extracts clean markdown via `trafilatura`, discovers `.pdf` links, and parses PDF brochures via `pymupdf`.
  - Enforces SHA-256 hash comparison against `crawl_snapshots` **before** calling Gemini or generating embeddings (unchanged content consumes `0` AI quota).
- **`src/pipelines/fetch_news.py`**:
  - Queries Google News India RSS (`hl=en-IN&gl=IN&ceid=IN:en`) via `feedparser`, deduplicates candidate URLs against `news_events`, summarizes unseen articles via `gemini-3.5-flash-lite`, and triggers `keep_alive_touch()` when 0 new items are found.

---

## 2. Verification Results

Executed `python -m pytest -v tests/test_phase1.py` (with network/AI/DB calls mocked) after the final edit:
- **11 / 11 tests passed** (`0` warnings, `2.10s`), covering:
  - `competitors.json` tier/brand/URL contract
  - `keywords_india_mhe.csv` (`158` unique keywords, all 12 buckets, `124` `priority=1` keywords)
  - `supabase/schema.sql` (`vector` extension, all 8 tables, `vector(768)`, `match_brochure_chunks` RPC)
  - Whitespace-normalized SHA-256 hashing, overlapping text chunking, and PDF link resolution
  - `gemini-3.8-flash` 15s interval enforcement, 20 RPD cap, 429 retry backoff, and 768-dim embeddings
  - `crawl_sites.py` skipping AI/DB writes on unchanged hashes and extracting specs + 768-dim chunks on changed PDFs
  - `fetch_news.py` RSS parsing, URL deduplication, and `gemini-3.5-flash-lite` summarization

---

## 3. Ready for Phase 2
Phase 1 is verified and ready for Phase 2 (`src/pipelines/track_serp.py`, `src/pipelines/generate_battlecards.py`, `src/pipelines/send_digest.py`, and Phase 2 tests).
