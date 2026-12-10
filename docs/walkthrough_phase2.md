# Phase 2 Walkthrough: India SERP, Tier 1 Battle Cards, Email Digest & Automation

## 1. What Was Built in Phase 2

### Database Repository Extensions (`src/db/supabase_client.py`)
Added Phase 2 query and persistence methods to `SupabaseRepo`:
- `sync_serp_keywords` & `get_serp_keywords` (priority/active filtering)
- `insert_serp_rankings` (batched writes to `serp_rankings`)
- `get_recent_snapshots`, `get_recent_news`, `get_products`, `get_recent_serp_rankings`
- `upsert_battle_card` & `get_battle_cards`

### Phase 2 Pipelines (`src/pipelines/`)
- **`src/pipelines/track_serp.py`**:
  - Seeds `config/keywords_india_mhe.csv` into `serp_keywords`.
  - `--mode=baseline`: Queries Serper.dev (`SERPER_API_KEY`, Google India `gl=in`) across all active keywords.
  - `--mode=monthly`: Queries SerpApi (`SERPAPI_KEY`, `gl=in`, `google_domain=google.co.in`) strictly on `priority=1` active keywords (`124` keywords seeded), protected by a hard `MONTHLY_SERPAPI_CAP = 250` (`SerpBudgetExceededError` if exceeded).
  - Extracts normalized root domains and stores top organic positions in `serp_rankings`.
- **`src/pipelines/generate_battlecards.py`**:
  - Aggregates strictly public intelligence (`crawl_snapshots`, `products`, `news_events`, `serp_rankings`) for each active **Tier 1** competitor alongside Godrej MHE's public baseline.
  - Uses `gemini-3.8-flash` via `GeminiClient.generate_strategic_json` (enforcing `15s` RPM pacing, `20 RPD` cap, and exponential backoff) to generate structured `BattleCardSchema` (`swot_json`, `strengths`, `weaknesses`, `objection_handling`, `winning_strategy`) and upserts into `battle_cards`.
- **`src/pipelines/send_digest.py`**:
  - Summarizes the past 7 days of website/brochure changes, extracted product specs, India MHE news, India SERP Top-10 share & movers, and Tier 1 battle cards.
  - Renders a clean, HTML-escaped inline-CSS email featuring the `"Public-Data Draft — Add Internal Pricing Offline"` disclaimer banner.
  - Delivers via Python `smtplib.SMTP_SSL("smtp.gmail.com", 465)` using `GMAIL_SENDER`, `GMAIL_APP_PASSWORD`, and `DIGEST_RECIPIENTS` (with `--dry-run` support).

### GitHub Actions Workflows (`.github/workflows/`)
- **`weekly_intel.yml`**:
  - Runs Mondays & Thursdays (`30 1 * * 1,4` UTC = 07:00 IST) + `workflow_dispatch`, preventing Supabase Free Tier 7-day inactivity pauses.
  - Caches Playwright Chromium binaries (`~/.cache/ms-playwright`).
  - Always runs `crawl_sites` and `fetch_news`; conditionally runs `generate_battlecards` and `send_digest` on Mondays (or when `run_monday_reports=true`).
- **`monthly_serp.yml`**:
  - Runs on the 1st of every month (`0 2 1 * *` UTC) + `workflow_dispatch` to execute `track_serp --mode=monthly`.

---

## 2. Verification Results

Executed `python -m pytest -v` across both Phase 1 and Phase 2 suites:
- **18 / 18 tests passed** (`2.67s`, `0` warnings), including **7 new Phase 2 tests** in `tests/test_phase2.py`:
  - `enforce_monthly_cap` rejecting batches > 250 queries
  - `run_track_serp` routing `--mode=baseline` (Serper) vs `--mode=monthly` (`priority=1`, SerpApi)
  - `query_serper_india` organic parsing with `gl="in"`
  - `run_generate_battlecards` targeting Tier 1 only and halting cleanly on `DailyQuotaExceededError`
  - `compute_serp_highlights` Top-10 share + mover calculation and HTML escaping in `render_digest_html`
  - `run_send_digest` Gmail SMTP SSL delivery, `--dry-run` behavior, and Supabase `keep_alive_touch`
  - `.github/workflows/weekly_intel.yml` and `monthly_serp.yml` schedule and command contracts

---

## 3. Ready for Phase 3
Phase 2 is complete and verified. Ready for **Phase 3** (Private 5-tab Streamlit Dashboard `app.py` + `src/ui/`, `README.md` free-account setup guide, and end-to-end verification tests).
