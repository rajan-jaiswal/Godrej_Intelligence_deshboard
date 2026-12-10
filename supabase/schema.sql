-- ============================================================================
-- Godrej MHE Competitor Intelligence Platform (₹0 Stack)
-- Supabase Free Tier Schema (PostgreSQL + pgvector)
-- PUBLIC DATA ONLY: Never store confidential Godrej pricing, bids, or PII.
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS vector;

-- 1. Competitors (tier 0 = Godrej MHE baseline, tier 1..3 = competitors)
CREATE TABLE IF NOT EXISTS public.competitors (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text NOT NULL UNIQUE,
    tier integer NOT NULL CHECK (tier IN (0, 1, 2, 3)),
    domain text NOT NULL,
    urls_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_competitors_tier_active
    ON public.competitors (tier, active);

-- 2. Crawl Snapshots (SHA-256 change-detection ledger)
CREATE TABLE IF NOT EXISTS public.crawl_snapshots (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    competitor_id uuid NOT NULL REFERENCES public.competitors(id) ON DELETE CASCADE,
    url text NOT NULL,
    content_hash text NOT NULL,
    raw_markdown text NOT NULL,
    summary_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    detected_change boolean NOT NULL DEFAULT false,
    crawled_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_crawl_snapshots_lookup
    ON public.crawl_snapshots (competitor_id, url, crawled_at DESC);

CREATE INDEX IF NOT EXISTS idx_crawl_snapshots_changes
    ON public.crawl_snapshots (detected_change, crawled_at DESC);

-- 3. Extracted Public Product Specifications
CREATE TABLE IF NOT EXISTS public.products (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    competitor_id uuid NOT NULL REFERENCES public.competitors(id) ON DELETE CASCADE,
    model_name text NOT NULL,
    category text NOT NULL DEFAULT 'General MHE',
    capacity_kg numeric,
    lift_height_mm numeric,
    battery_type text,
    safety_features jsonb NOT NULL DEFAULT '[]'::jsonb,
    telematics jsonb NOT NULL DEFAULT '{}'::jsonb,
    automation_features jsonb NOT NULL DEFAULT '[]'::jsonb,
    specs_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    source_url text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_products_competitor_model UNIQUE (competitor_id, model_name)
);

CREATE INDEX IF NOT EXISTS idx_products_competitor_category
    ON public.products (competitor_id, category);

-- 4. Brochure Chunks & 768-dim Embeddings (gemini-embedding-2)
CREATE TABLE IF NOT EXISTS public.brochure_chunks (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    competitor_id uuid NOT NULL REFERENCES public.competitors(id) ON DELETE CASCADE,
    source_url text NOT NULL,
    chunk_text text NOT NULL,
    embedding vector(768) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_brochure_chunks_competitor_url
    ON public.brochure_chunks (competitor_id, source_url);

CREATE INDEX IF NOT EXISTS idx_brochure_chunks_embedding_hnsw
    ON public.brochure_chunks USING hnsw (embedding vector_cosine_ops);

-- Cosine similarity RPC for Brochure Q&A RAG
CREATE OR REPLACE FUNCTION public.match_brochure_chunks(
    query_embedding vector(768),
    match_count integer DEFAULT 6,
    filter_competitor_id uuid DEFAULT NULL
)
RETURNS TABLE (
    id uuid,
    competitor_id uuid,
    competitor_name text,
    source_url text,
    chunk_text text,
    similarity double precision
)
LANGUAGE sql
STABLE
AS $$
    SELECT
        bc.id,
        bc.competitor_id,
        c.name AS competitor_name,
        bc.source_url,
        bc.chunk_text,
        1 - (bc.embedding <=> query_embedding) AS similarity
    FROM public.brochure_chunks bc
    INNER JOIN public.competitors c ON c.id = bc.competitor_id
    WHERE (filter_competitor_id IS NULL OR bc.competitor_id = filter_competitor_id)
    ORDER BY bc.embedding <=> query_embedding
    LIMIT match_count;
$$;

-- 5. India News Events (deduplicated by URL)
CREATE TABLE IF NOT EXISTS public.news_events (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    competitor_id uuid REFERENCES public.competitors(id) ON DELETE SET NULL,
    title text NOT NULL,
    url text NOT NULL UNIQUE,
    source_name text NOT NULL DEFAULT 'Google News India',
    published_at timestamptz,
    category text NOT NULL DEFAULT 'General',
    ai_summary text NOT NULL DEFAULT '',
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_news_events_published
    ON public.news_events (published_at DESC NULLS LAST, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_news_events_competitor
    ON public.news_events (competitor_id, created_at DESC);

-- 6. India SERP Keywords (12 buyer-journey buckets)
CREATE TABLE IF NOT EXISTS public.serp_keywords (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword text NOT NULL UNIQUE,
    bucket text NOT NULL,
    priority integer NOT NULL DEFAULT 1 CHECK (priority IN (1, 2, 3)),
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_serp_keywords_priority_active
    ON public.serp_keywords (priority, active);

-- 7. Historical India SERP Rankings
CREATE TABLE IF NOT EXISTS public.serp_rankings (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    keyword_id uuid NOT NULL REFERENCES public.serp_keywords(id) ON DELETE CASCADE,
    domain text NOT NULL,
    position integer NOT NULL CHECK (position > 0),
    url text NOT NULL,
    title text NOT NULL DEFAULT '',
    checked_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_serp_rankings_keyword_checked
    ON public.serp_rankings (keyword_id, checked_at DESC);

CREATE INDEX IF NOT EXISTS idx_serp_rankings_domain_pos
    ON public.serp_rankings (domain, position);

-- 8. AI-Drafted Public-Data Battle Cards (Tier 1 Weekly)
CREATE TABLE IF NOT EXISTS public.battle_cards (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    competitor_id uuid NOT NULL UNIQUE REFERENCES public.competitors(id) ON DELETE CASCADE,
    swot_json jsonb NOT NULL DEFAULT '{}'::jsonb,
    strengths text NOT NULL DEFAULT '',
    weaknesses text NOT NULL DEFAULT '',
    objection_handling text NOT NULL DEFAULT '',
    winning_strategy text NOT NULL DEFAULT '',
    updated_at timestamptz NOT NULL DEFAULT now()
);

-- 9. Role Grants (Required for Supabase sb_secret / service_role & publishable / anon keys)
GRANT USAGE ON SCHEMA public TO anon, authenticated, service_role;
GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO service_role;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.match_brochure_chunks(vector(768), integer, uuid) TO anon, authenticated, service_role;
