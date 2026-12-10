# Project Rules: Godrej MHE Competitor Intelligence Platform (₹0 Stack)

## Hard Cost & Stack Constraints
- **Budget is strictly ₹0/month.** NEVER suggest, import, or configure paid APIs or infrastructure (no SimilarWeb, Semrush, Ahrefs, Firecrawl paid tiers, Redis, Elasticsearch, Qdrant, Docker Swarm, Kubernetes, or Azure).
- **Allowed Stack Only:**
  - Language: Python 3.11+
  - Scraping & PDFs: `playwright`, `trafilatura`, `pymupdf` (`fitz`), `feedparser`
  - Database & Vector Store: Supabase Free Tier (PostgreSQL + `pgvector`) via `supabase` Python client
  - AI & Embeddings: `google-genai` SDK using Google AI Studio Free Tier (`gemini-3.5-flash-lite` for bulk extraction, `gemini-3.8-flash` for SWOT/battle cards, `gemini-embedding-2` with `output_dimensionality=768` for brochure chunks)
  - SEO / SERP: `serper.dev` (baseline one-off audit) + `serpapi` (monthly 250-search quota)
  - Automation & Alerts: GitHub Actions (cron workflow) + Python `smtplib` (Gmail App Password)
  - Dashboard: React + Vite + Tailwind CSS + Express (Node.js) web app backed by Supabase Free Tier (with Python Streamlit fallback in `app.py`)
  - AI Copilot Interactive Chat: `gemini-3.5-flash-lite` for fast (<2s) brochure RAG & summary chat; `gemini-3.8-flash` reserved for weekly SWOT/battle cards

## Security & Free-Tier Guardrails
- **PUBLIC DATA ONLY:** Because Google AI Studio Free Tier permits training/human review on inputs, NEVER add fields, prompts, or ingestion pipelines for confidential Godrej pricing, tender bids, customer PII, or internal SFDC/ERP records.
- **Rate Limiting:** Wrap all `gemini-3.8-flash` calls with exponential backoff and `time.sleep()` throttling (respecting 5 RPM / 20 RPD free limits). Use `gemini-3.5-flash-lite` for high-volume page/news parsing.
- **Change Detection First:** Always SHA-256 hash cleaned page text before calling Gemini or writing embeddings so unchanged pages consume 0 AI quota.
- **Supabase Keep-Alive:** Every scheduled GitHub Actions workflow must read/write to Supabase so the free-tier database never hits the 7-day inactivity pause.
- Never hardcode secrets; read all credentials from `.env` locally and environment variables in GitHub Actions / Streamlit Secrets.