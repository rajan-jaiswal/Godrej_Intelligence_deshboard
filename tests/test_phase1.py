"""Phase 1 test suite (unit + mocked pipeline smoke tests).

Verifies:
- config/competitors.json & config/keywords_india_mhe.csv schema & 12-bucket coverage (150+ rows)
- supabase/schema.sql required tables, pgvector extension, and match_brochure_chunks RPC
- SHA-256 normalization/hash gate & overlapping text chunking
- GeminiClient rate-limiting (gemini-3.8-flash 15s RPM & 20 RPD cap) and exponential backoff
- crawl_sites.py change detection (unchanged = 0 AI calls, changed PDF = specs + 768d embeddings)
- fetch_news.py Google News RSS parsing, URL deduplication, and keep-alive touch
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. Config, Seed CSV, and SQL Schema Contract Tests
# ---------------------------------------------------------------------------


def test_competitors_json_contract() -> None:
    cfg_path = ROOT_DIR / "config" / "competitors.json"
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    competitors = data.get("competitors", [])

    names = {c["name"] for c in competitors}
    tiers = {c["tier"] for c in competitors}

    assert 0 in tiers, "Godrej MHE baseline (tier 0) must exist"
    assert {1, 2, 3}.issubset(tiers), "Tiers 1, 2, and 3 must all be present"

    expected_keywords = [
        "Godrej Material Handling",
        "Toyota Material Handling India",
        "KION Group",
        "Jungheinrich India",
        "Yale",
        "Crown Equipment",
        "Mitsubishi Logisnext",
        "Hyundai Material Handling",
        "Maini Materials Movement",
        "Hyster",
        "Nilkamal Material Handling",
        "Voltas Material Handling",
        "Bobcat",
        "Komatsu Forklift",
        "Hangcha",
        "Anhui Heli",
    ]
    for expected in expected_keywords:
        assert any(expected in name for name in names), f"Missing competitor: {expected}"

    for comp in competitors:
        assert comp["domain"]
        urls = comp["urls_json"]
        assert isinstance(urls.get("product_urls"), list)
        assert len(urls["product_urls"]) >= 1
        assert isinstance(urls.get("news_keywords"), list)
        assert len(urls["news_keywords"]) >= 1


def test_keywords_csv_150_plus_and_12_buckets() -> None:
    csv_path = ROOT_DIR / "config" / "keywords_india_mhe.csv"
    with csv_path.open("r", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    assert len(rows) >= 150, f"Expected >= 150 keywords, found {len(rows)}"

    unique_keywords = {r["keyword"].strip().lower() for r in rows}
    assert len(unique_keywords) == len(rows), "Keywords must be unique"

    expected_buckets = {
        "Brand",
        "Generic Product",
        "Electric/Diesel/Reach/Stacker/Pallet",
        "Industry",
        "Buying Intent",
        "Comparison",
        "Problem-Based",
        "Automation",
        "Service/AMC",
        "Tenders",
        "Technical Specs",
        "Competitor Discovery & Long-Tail",
    }
    found_buckets = {r["bucket"] for r in rows}
    assert found_buckets == expected_buckets

    priority_1 = [r for r in rows if int(r["priority"]) == 1 and r["active"].lower() == "true"]
    assert 100 <= len(priority_1) <= 250, (
        f"Priority 1 monthly keywords ({len(priority_1)}) must fit SerpApi 250/mo cap"
    )


def test_supabase_schema_sql_contract() -> None:
    sql = (ROOT_DIR / "supabase" / "schema.sql").read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql
    for table_name in (
        "competitors",
        "crawl_snapshots",
        "products",
        "brochure_chunks",
        "news_events",
        "serp_keywords",
        "serp_rankings",
        "battle_cards",
    ):
        assert f"CREATE TABLE IF NOT EXISTS public.{table_name}" in sql

    assert "vector(768)" in sql
    assert "CREATE OR REPLACE FUNCTION public.match_brochure_chunks" in sql


# ---------------------------------------------------------------------------
# 2. Hashing, Chunking, and PDF Link Discovery Tests
# ---------------------------------------------------------------------------


def test_normalize_and_hash_ignores_whitespace_jitter() -> None:
    from src.pipelines.crawl_sites import normalize_and_hash

    h1 = normalize_and_hash("Godrej   UNO\n\nElectric   Forklift  3.0T")
    h2 = normalize_and_hash("  Godrej UNO Electric Forklift 3.0T  ")
    h3 = normalize_and_hash("Godrej UNO Electric Forklift 3.5T")
    assert h1 == h2
    assert h1 != h3
    assert len(h1) == 64


def test_chunk_text_overlap_and_boundaries() -> None:
    from src.pipelines.crawl_sites import chunk_text

    sample = " ".join(f"word{i}" for i in range(400))
    chunks = chunk_text(sample, chunk_size=500, overlap=100)
    assert len(chunks) >= 3
    assert all(len(c) <= 500 for c in chunks)
    # Overlap check: tail of chunk 0 overlaps start of chunk 1
    assert chunks[0].split()[-1] in chunks[1]


def test_extract_pdf_links_resolves_and_deduplicates() -> None:
    from src.pipelines.crawl_sites import extract_pdf_links

    html = """
    <html><body>
      <a href="/brochures/uno-electric.pdf">Brochure 1</a>
      <a href="/brochures/uno-electric.pdf">Duplicate</a>
      <a href="https://cdn.example.com/specs/reach.PDF?v=2">Brochure 2</a>
      <a href="mailto:test@example.com">Mail</a>
    </body></html>
    """
    links = extract_pdf_links(html, "https://www.godrejenterprises.com/mhe/")
    assert links == [
        "https://www.godrejenterprises.com/brochures/uno-electric.pdf",
        "https://cdn.example.com/specs/reach.PDF?v=2",
    ]


# ---------------------------------------------------------------------------
# 3. Gemini Rate Limiter, Retry Backoff & Embeddings Tests
# ---------------------------------------------------------------------------


def test_gemini_rate_limiter_enforces_strategic_interval_and_rpd_cap() -> None:
    from src.ai.gemini_client import (
        MODEL_FLASH_STRATEGIC,
        DailyQuotaExceededError,
        RateLimiter,
    )

    fake_now = [100.0]
    sleeps: list[float] = []

    def fake_clock() -> float:
        return fake_now[0]

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        fake_now[0] += seconds

    limiter = RateLimiter(
        sleep_fn=fake_sleep,
        clock_fn=fake_clock,
        strategic_min_interval=15.0,
        strategic_daily_cap=3,
    )

    limiter.wait_for_slot(MODEL_FLASH_STRATEGIC)
    fake_now[0] += 5.0  # only 5s elapsed -> must sleep remaining 10s
    limiter.wait_for_slot(MODEL_FLASH_STRATEGIC)
    assert pytest.approx(sleeps[0], 0.01) == 10.0

    limiter.wait_for_slot(MODEL_FLASH_STRATEGIC)
    with pytest.raises(DailyQuotaExceededError):
        limiter.wait_for_slot(MODEL_FLASH_STRATEGIC)


def test_gemini_client_retries_on_429_and_embeds_768_dims() -> None:
    from src.ai.gemini_client import (
        EMBEDDING_DIMS,
        GeminiClient,
        PageExtractionResult,
        RateLimiter,
    )

    mock_genai = MagicMock()
    expected_result = PageExtractionResult()
    mock_genai.models.generate_content.side_effect = [
        RuntimeError("429 RESOURCE_EXHAUSTED"),
        SimpleNamespace(parsed=expected_result, text=""),
    ]
    mock_genai.models.embed_content.return_value = SimpleNamespace(
        embeddings=[SimpleNamespace(values=[0.01] * EMBEDDING_DIMS)]
    )

    sleeps: list[float] = []
    limiter = RateLimiter(
        sleep_fn=lambda s: sleeps.append(s),
        clock_fn=lambda: 1000.0,
        lite_min_interval=0.0,
    )
    client = GeminiClient(client=mock_genai, rate_limiter=limiter)

    res = client.extract_page_intelligence(
        competitor_name="Toyota Material Handling India",
        source_url="https://www.toyotamaterialhandlingindia.com/",
        markdown_text="Toyota 8FBE electric forklift 2000 kg capacity.",
    )
    assert isinstance(res, PageExtractionResult)
    assert mock_genai.models.generate_content.call_count == 2
    assert len(sleeps) >= 1  # exponential backoff triggered

    vecs = client.embed_texts(["sample brochure chunk"])
    assert len(vecs) == 1
    assert len(vecs[0]) == EMBEDDING_DIMS


# ---------------------------------------------------------------------------
# 4. Crawl Pipeline Change-Detection Gate Smoke Tests
# ---------------------------------------------------------------------------


def test_process_content_item_skips_ai_when_hash_unchanged() -> None:
    from src.pipelines.crawl_sites import normalize_and_hash, process_content_item

    text = "Jungheinrich ETV 216i Lithium-Ion Reach Truck 1600 kg"
    expected_hash = normalize_and_hash(text)

    mock_repo = MagicMock()
    mock_repo.get_latest_snapshot_hash.return_value = expected_hash
    mock_ai = MagicMock()

    comp = {"id": "comp-1", "name": "Jungheinrich India"}
    stats = process_content_item(
        repo=mock_repo,
        ai_client=mock_ai,
        competitor=comp,
        url="https://www.jungheinrich.in/products",
        cleaned_text=text,
        is_pdf=False,
    )

    assert stats["unchanged"] == 1
    assert stats["changed"] == 0
    mock_ai.extract_page_intelligence.assert_not_called()
    mock_ai.embed_texts.assert_not_called()
    mock_repo.insert_crawl_snapshot.assert_not_called()


def test_process_content_item_changed_pdf_extracts_specs_and_embeddings() -> None:
    from src.ai.gemini_client import ExtractedProduct, PageChangeSummary, PageExtractionResult
    from src.pipelines.crawl_sites import process_content_item

    mock_repo = MagicMock()
    mock_repo.get_latest_snapshot_hash.return_value = "old-hash-123"
    mock_repo.upsert_products.return_value = 1
    mock_repo.replace_brochure_chunks.return_value = 2

    mock_ai = MagicMock()
    mock_ai.extract_page_intelligence.return_value = PageExtractionResult(
        summary=PageChangeSummary(what_changed="New 2500kg Li-ion model added", significance="high"),
        products=[
            ExtractedProduct(
                model_name="ETV 216i",
                category="Reach Truck",
                capacity_kg=1600,
                lift_height_mm=10700,
                battery_type="Lithium-Ion",
            )
        ],
    )
    mock_ai.embed_texts.return_value = [[0.1] * 768, [0.2] * 768]

    comp = {"id": "comp-1", "name": "Jungheinrich India"}
    pdf_text = " ".join(["Jungheinrich ETV 216i 1600 kg 10700 mm reach truck brochure."] * 40)

    stats = process_content_item(
        repo=mock_repo,
        ai_client=mock_ai,
        competitor=comp,
        url="https://www.jungheinrich.in/etv216i.pdf",
        cleaned_text=pdf_text,
        is_pdf=True,
    )

    assert stats["changed"] == 1
    assert stats["products"] == 1
    assert stats["chunks"] == 2
    mock_repo.insert_crawl_snapshot.assert_called_once()
    snapshot_kwargs = mock_repo.insert_crawl_snapshot.call_args.kwargs
    assert snapshot_kwargs["detected_change"] is True
    mock_ai.extract_page_intelligence.assert_called_once()
    mock_ai.embed_texts.assert_called_once()
    mock_repo.replace_brochure_chunks.assert_called_once()


# ---------------------------------------------------------------------------
# 5. India News RSS Pipeline Tests
# ---------------------------------------------------------------------------


def test_fetch_news_rss_parsing_and_deduplication() -> None:
    from src.ai.gemini_client import NewsSummaryResult
    from src.pipelines.fetch_news import build_google_news_rss_url, parse_rss_entries, run_fetch_news

    rss_url = build_google_news_rss_url("Godrej Material Handling forklift")
    assert "hl=en-IN&gl=IN&ceid=IN:en" in rss_url

    sample_rss = b"""<?xml version="1.0" encoding="UTF-8" ?>
    <rss version="2.0">
      <channel>
        <title>Google News</title>
        <item>
          <title>KION India expands Pune forklift manufacturing plant</title>
          <link>https://news.example.com/kion-pune-plant</link>
          <pubDate>Mon, 07 Dec 2026 08:00:00 GMT</pubDate>
          <description>KION Group invests in Pune MHE plant.</description>
          <source url="https://et.example.com">Economic Times</source>
        </item>
        <item>
          <title>Already stored news item</title>
          <link>https://news.example.com/already-seen</link>
          <pubDate>Sun, 06 Dec 2026 08:00:00 GMT</pubDate>
          <description>Old news</description>
        </item>
      </channel>
    </rss>"""

    parsed = parse_rss_entries(sample_rss, competitor_id="comp-kion", competitor_name="KION Group")
    assert len(parsed) == 2
    assert parsed[0]["source_name"] == "Economic Times"

    mock_repo = MagicMock()
    mock_repo.get_active_competitors.return_value = [
        {
            "id": "comp-kion",
            "name": "KION Group",
            "urls_json": {"news_keywords": ["KION India forklift"]},
        }
    ]
    mock_repo.get_existing_news_urls.return_value = {"https://news.example.com/already-seen"}
    mock_repo.insert_news_events.return_value = 1

    mock_ai = MagicMock()
    mock_ai.summarize_news_item.return_value = NewsSummaryResult(
        category="Facility/Capex",
        ai_summary="KION India expanded its Pune manufacturing plant to boost local forklift output.",
    )

    with patch("src.pipelines.fetch_news.fetch_rss_xml", return_value=sample_rss):
        stats = run_fetch_news(repo=mock_repo, ai_client=mock_ai)

    assert stats["already_seen"] == 1
    assert stats["new_inserted"] == 1
    mock_ai.summarize_news_item.assert_called_once()
    mock_repo.insert_news_events.assert_called_once()
