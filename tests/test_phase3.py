"""Phase 3 test suite (Deployment split, SUPABASE_SECRET_KEY, UI helpers & AppTest).

Verifies:
- Slim requirements.txt vs pipeline requirements-pipeline.txt & GitHub Actions references
- SupabaseRepo accepts SUPABASE_SECRET_KEY alongside SUPABASE_SERVICE_KEY
- Product Spec Matrix filtering & Godrej MHE baseline anchoring
- India SERP Visibility Share-of-Voice & Content Gap calculations
- Brochure Q&A RAG pipeline (768d query embed -> match_brochure_chunks -> 3.8-flash)
- Streamlit AppTest rendering all 5 tabs cleanly without uncaught exceptions
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. Deployment Split & SUPABASE_SECRET_KEY Tests
# ---------------------------------------------------------------------------


def test_requirements_split_and_workflow_references() -> None:
    slim_reqs = (ROOT_DIR / "requirements.txt").read_text(encoding="utf-8").lower()
    pipe_reqs = (ROOT_DIR / "requirements-pipeline.txt").read_text(encoding="utf-8").lower()

    for pkg in ("streamlit", "plotly", "pandas", "supabase", "google-genai", "python-dotenv"):
        assert pkg in slim_reqs

    for heavy in ("playwright", "pymupdf", "trafilatura", "feedparser", "pytest"):
        assert heavy not in slim_reqs
        assert heavy in pipe_reqs

    weekly_yml = (ROOT_DIR / ".github" / "workflows" / "weekly_intel.yml").read_text(encoding="utf-8")
    monthly_yml = (ROOT_DIR / ".github" / "workflows" / "monthly_serp.yml").read_text(encoding="utf-8")
    assert "requirements-pipeline.txt" in weekly_yml
    assert "requirements-pipeline.txt" in monthly_yml
    assert "SUPABASE_SECRET_KEY" in weekly_yml
    assert "SUPABASE_SECRET_KEY" in monthly_yml


def test_supabase_repo_accepts_supabase_secret_key() -> None:
    from src.db.supabase_client import SupabaseRepo

    # 1. SUPABASE_SECRET_KEY wins over legacy & publishable keys
    with (
        patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://demo.supabase.co",
                "SUPABASE_SECRET_KEY": "sb_secret_test_key",
                "SUPABASE_SERVICE_KEY": "legacy_service",
                "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
                "SUPABASE_ANON_KEY": "legacy_anon",
            },
            clear=False,
        ),
        patch("src.db.supabase_client.create_client") as mock_create,
    ):
        SupabaseRepo()
        mock_create.assert_called_once_with("https://demo.supabase.co", "sb_secret_test_key")

    # 2. Falls back to SUPABASE_PUBLISHABLE_KEY when secret/service keys are empty
    with (
        patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "https://demo.supabase.co",
                "SUPABASE_SECRET_KEY": "",
                "SUPABASE_SERVICE_KEY": "",
                "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_test",
                "SUPABASE_ANON_KEY": "legacy_anon",
            },
            clear=False,
        ),
        patch("src.db.supabase_client.create_client") as mock_create,
    ):
        SupabaseRepo()
        mock_create.assert_called_once_with("https://demo.supabase.co", "sb_publishable_test")


def test_supabase_repo_falls_back_to_st_secrets() -> None:
    import streamlit as st
    from src.db.supabase_client import SupabaseRepo

    fake_secrets = {
        "SUPABASE_URL": "https://cloud.supabase.co",
        "SUPABASE_SECRET_KEY": "sb_secret_from_cloud",
    }
    with (
        patch.dict(
            "os.environ",
            {
                "SUPABASE_URL": "",
                "SUPABASE_SECRET_KEY": "",
                "SUPABASE_SERVICE_KEY": "",
                "SUPABASE_PUBLISHABLE_KEY": "",
                "SUPABASE_ANON_KEY": "",
            },
            clear=False,
        ),
        patch.object(st, "secrets", fake_secrets),
        patch("src.db.supabase_client.create_client") as mock_create,
    ):
        SupabaseRepo()
        mock_create.assert_called_once_with("https://cloud.supabase.co", "sb_secret_from_cloud")


def test_gitignore_protects_env_and_streamlit_secrets() -> None:
    gitignore = (ROOT_DIR / ".gitignore").read_text(encoding="utf-8").splitlines()
    entries = {line.strip() for line in gitignore if line.strip() and not line.strip().startswith("#")}
    assert ".env" in entries
    assert ".env.*" in entries
    assert "!.env.example" in entries
    assert ".streamlit/secrets.toml" in entries


def test_seed_db_idempotent_upsert_and_check_only() -> None:
    from src.db.seed_db import run_seed_db

    mock_repo = MagicMock()
    mock_repo.client.table.return_value.select.return_value.limit.return_value.execute.return_value.data = []
    mock_repo.sync_competitors.side_effect = lambda items: items
    mock_repo.sync_serp_keywords.side_effect = lambda items: items

    res_check = run_seed_db(repo=mock_repo, check_only=True)
    assert res_check["connected"] is True
    assert res_check["competitors_seeded"] == 0
    mock_repo.sync_competitors.assert_not_called()

    res_seed = run_seed_db(repo=mock_repo, check_only=False)
    assert res_seed["connected"] is True
    assert res_seed["competitors_seeded"] == 16
    assert res_seed["keywords_seeded"] == 158
    mock_repo.sync_competitors.assert_called_once()
    mock_repo.sync_serp_keywords.assert_called_once()


def test_send_digest_accepts_gmail_user_env_var() -> None:
    from datetime import datetime, timezone
    from src.pipelines.send_digest import run_send_digest

    mock_repo = MagicMock()
    mock_repo.get_active_competitors.return_value = []
    mock_repo.get_recent_snapshots.return_value = []
    mock_repo.get_products.return_value = []
    mock_repo.get_recent_news.return_value = []
    mock_repo.get_recent_serp_rankings.return_value = []
    mock_repo.get_battle_cards.return_value = []

    smtp_server = MagicMock()
    smtp_factory = MagicMock()
    smtp_factory.return_value.__enter__.return_value = smtp_server

    with patch.dict(
        "os.environ",
        {
            "GMAIL_SENDER": "",
            "GMAIL_USER": "user@gmail.com",
            "GMAIL_APP_PASSWORD": "app-pw-16chars",
            "DIGEST_RECIPIENTS": "exec@godrej.com",
        },
        clear=False,
    ):
        res = run_send_digest(repo=mock_repo, dry_run=False, smtp_factory=smtp_factory)

    assert res["sent"] is True
    smtp_server.login.assert_called_once_with("user@gmail.com", "app-pw-16chars")


# ---------------------------------------------------------------------------
# 2. UI Data Helpers (Spec Matrix, SERP Visibility, Brochure RAG)
# ---------------------------------------------------------------------------


def test_build_spec_matrix_anchors_godrej_and_filters() -> None:
    from src.ui.data_helpers import build_spec_matrix_df

    competitors = [
        {"id": "c0", "name": "Godrej Material Handling", "tier": 0, "domain": "godrejenterprises.com"},
        {"id": "c1", "name": "Jungheinrich India", "tier": 1, "domain": "jungheinrich.in"},
        {"id": "c2", "name": "Crown Equipment", "tier": 1, "domain": "crown.com"},
    ]
    products = [
        {
            "competitor_id": "c1",
            "model_name": "ETV 216i",
            "category": "Reach Truck",
            "capacity_kg": 1600,
            "lift_height_mm": 10700,
            "battery_type": "Lithium-Ion",
            "safety_features": ["Curve Control"],
            "automation_features": [],
            "source_url": "https://www.jungheinrich.in/etv",
        },
        {
            "competitor_id": "c0",
            "model_name": "Godrej G-Reach",
            "category": "Reach Truck",
            "capacity_kg": 1600,
            "lift_height_mm": 10500,
            "battery_type": "Lithium-Ion",
            "safety_features": ["Load Backrest"],
            "automation_features": [],
            "source_url": "https://www.godrejenterprises.com/reach",
        },
        {
            "competitor_id": "c2",
            "model_name": "Crown SC",
            "category": "Electric Forklift",
            "capacity_kg": 2000,
            "lift_height_mm": 5000,
            "battery_type": "Lead-Acid",
            "safety_features": [],
            "automation_features": [],
            "source_url": "https://www.crown.com/sc",
        },
    ]

    df = build_spec_matrix_df(
        products=products,
        competitors=competitors,
        selected_competitor_ids=["c1"],
        category_filter="Reach Truck",
        battery_filter="Lithium-Ion",
    )
    assert len(df) == 2
    assert df.iloc[0]["Competitor"] == "Godrej Material Handling"
    assert df.iloc[1]["Model"] == "ETV 216i"


def test_compute_serp_visibility_and_content_gaps() -> None:
    from src.ui.data_helpers import compute_serp_visibility

    competitors = [
        {"id": "c0", "name": "Godrej Material Handling", "tier": 0, "domain": "godrejenterprises.com"},
        {"id": "c1", "name": "Toyota Material Handling India", "tier": 1, "domain": "toyotamaterialhandlingindia.com"},
    ]
    keywords = [
        {"id": "k1", "keyword": "electric forklift india", "bucket": "Electric/Diesel/Reach/Stacker/Pallet", "priority": 1},
        {"id": "k2", "keyword": "cold storage reach truck", "bucket": "Industry", "priority": 1},
    ]
    rankings = [
        # k1: Godrej #2, Toyota #4
        {"keyword_id": "k1", "domain": "godrejenterprises.com", "position": 2, "url": "https://www.godrejenterprises.com/ef", "title": "Godrej Electric", "checked_at": "2026-12-01T02:00:00Z"},
        {"keyword_id": "k1", "domain": "toyotamaterialhandlingindia.com", "position": 4, "url": "https://www.toyotamaterialhandlingindia.com/ef", "title": "Toyota Electric", "checked_at": "2026-12-01T02:00:00Z"},
        # k2: Toyota #3, Godrej absent -> content gap!
        {"keyword_id": "k2", "domain": "toyotamaterialhandlingindia.com", "position": 3, "url": "https://www.toyotamaterialhandlingindia.com/cs", "title": "Toyota Cold Storage", "checked_at": "2026-12-01T02:00:00Z"},
    ]

    res = compute_serp_visibility(rankings, keywords, competitors)
    sov_df = res["sov_df"]
    gaps_df = res["gaps_df"]

    assert len(sov_df) == 2
    toyota_row = sov_df[sov_df["Domain"] == "toyotamaterialhandlingindia.com"].iloc[0]
    assert toyota_row["Top 3"] == 1
    assert toyota_row["Top 10"] == 2

    assert len(gaps_df) == 1
    assert gaps_df.iloc[0]["Keyword"] == "cold storage reach truck"
    assert gaps_df.iloc[0]["Godrej Pos"] == "Not in Top 20"


def test_answer_brochure_question_rag_flow() -> None:
    from src.ui.data_helpers import answer_brochure_question

    mock_repo = MagicMock()
    mock_repo.match_brochure_chunks.return_value = [
        {
            "competitor_name": "Jungheinrich India",
            "source_url": "https://www.jungheinrich.in/etv216i.pdf",
            "chunk_text": "ETV 216i supports lift heights up to 10,700 mm with integrated lithium-ion battery.",
            "similarity": 0.91,
        }
    ]
    mock_ai = MagicMock()
    mock_ai.embed_texts.return_value = [[0.05] * 768]
    mock_ai.generate_strategic_text.return_value = "The ETV 216i lifts up to 10,700 mm [1]."

    answer, chunks = answer_brochure_question(
        question="What is the max lift height of ETV 216i?",
        competitor_id=None,
        repo=mock_repo,
        ai_client=mock_ai,
    )
    assert "10,700 mm" in answer
    assert len(chunks) == 1
    mock_ai.embed_texts.assert_called_once()
    mock_repo.match_brochure_chunks.assert_called_once()
    mock_ai.generate_strategic_text.assert_called_once()


# ---------------------------------------------------------------------------
# 3. Streamlit AppTest Rendering All 15 Dynamic Views & Exporters
# ---------------------------------------------------------------------------


def test_streamlit_app_renders_all_15_views_cleanly() -> None:
    """Verify app.py navigation and all 16 design-board pages render cleanly."""
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    st.cache_data.clear()
    st.cache_resource.clear()

    sample_bundle = {
        "connected": True,
        "connection_error": None,
        "table_counts": {
            "competitors": 16,
            "crawl_snapshots": 4,
            "products": 2,
            "brochure_chunks": 8,
            "news_events": 4,
            "serp_keywords": 158,
            "serp_rankings": 12,
            "battle_cards": 1,
        },
        "competitors": [
            {"id": "c0", "name": "Godrej Material Handling", "tier": 0, "domain": "godrejenterprises.com", "urls_json": {}},
            {"id": "c1", "name": "Toyota Material Handling India", "tier": 1, "domain": "toyotamaterialhandlingindia.com", "urls_json": {}},
            {"id": "c2", "name": "Jungheinrich India", "tier": 1, "domain": "jungheinrich.in", "urls_json": {}},
        ],
        "snapshots": [
            {
                "competitor_id": "c1",
                "url": "https://www.toyotamaterialhandlingindia.com/brochure.pdf",
                "content_hash": "abc123def456",
                "raw_markdown": "Toyota 8FBE20 2000kg electric forklift.",
                "detected_change": True,
                "summary_json": {"what_changed": "Updated 8FBE brochure", "significance": "high", "is_product_launch": True},
                "crawled_at": "2026-12-07T08:00:00Z",
            }
        ],
        "products": [
            {
                "competitor_id": "c0",
                "model_name": "UNO 3.0",
                "category": "Electric Forklift",
                "capacity_kg": 3000,
                "lift_height_mm": 4500,
                "battery_type": "Lithium-Ion",
                "safety_features": ["OPS"],
                "telematics": {"gps": True},
                "automation_features": [],
                "source_url": "https://www.godrejenterprises.com/uno",
                "updated_at": "2026-12-07T08:00:00Z",
            },
            {
                "competitor_id": "c1",
                "model_name": "8FBE20",
                "category": "Electric Forklift",
                "capacity_kg": 2000,
                "lift_height_mm": 4700,
                "battery_type": "Lead-Acid",
                "safety_features": ["SAS"],
                "telematics": {},
                "automation_features": ["Fleet Sync"],
                "source_url": "https://www.toyotamaterialhandlingindia.com/8fbe",
                "updated_at": "2026-12-07T08:00:00Z",
            },
        ],
        "news": [
            {
                "competitor_id": "c1",
                "title": "Toyota expands Pune plant hiring and GeM tender network",
                "url": "https://news.example.com/toyota-india",
                "source_name": "ET Auto",
                "category": "Facility/Capex",
                "published_at": "2026-12-06T09:00:00Z",
                "created_at": "2026-12-06T09:00:00Z",
                "ai_summary": "Expanded service touchpoints and plant hiring in western India.",
            }
        ],
        "serp_keywords": [
            {"id": "k1", "keyword": "electric forklift india", "bucket": "Electric/Diesel/Reach/Stacker/Pallet", "priority": 1},
            {"id": "k2", "keyword": "forklift gem tender india", "bucket": "Tenders", "priority": 1},
            {"id": "k3", "keyword": "pharma cold storage forklift india", "bucket": "Industry", "priority": 1},
            {"id": "k4", "keyword": "agv warehouse automation india", "bucket": "Automation", "priority": 1},
        ],
        "serp_rankings": [
            {"keyword_id": "k1", "domain": "godrejenterprises.com", "position": 1, "url": "https://www.godrejenterprises.com/ef", "title": "Godrej Electric", "checked_at": "2026-12-01T02:00:00Z"},
            {"keyword_id": "k1", "domain": "toyotamaterialhandlingindia.com", "position": 3, "url": "https://www.toyotamaterialhandlingindia.com/ef", "title": "Toyota Electric", "checked_at": "2026-12-01T02:00:00Z"},
            {"keyword_id": "k2", "domain": "jungheinrich.in", "position": 2, "url": "https://www.jungheinrich.in/tender", "title": "Jungheinrich GeM", "checked_at": "2026-12-01T02:00:00Z"},
            {"keyword_id": "k1", "domain": "godrejenterprises.com", "position": 4, "url": "https://www.godrejenterprises.com/ef", "title": "Godrej Electric", "checked_at": "2026-11-01T02:00:00Z"},
        ],
        "battle_cards": [
            {
                "competitor_id": "c1",
                "swot_json": {
                    "strengths": ["SAS active stability"],
                    "weaknesses": ["Higher upfront cost"],
                    "opportunities": ["Godrej local manufacturing"],
                    "threats": ["OEM fleet deals"],
                },
                "strengths": "Strong brand recall.",
                "weaknesses": "Longer import lead times.",
                "objection_handling": "Emphasize local spares SLA.",
                "winning_strategy": "Target multi-site 3PL TCO.",
                "updated_at": "2026-12-07T07:00:00Z",
            }
        ],
    }

    with (
        patch("dotenv.load_dotenv"),
        patch.dict("os.environ", {"DASHBOARD_PASSWORD": ""}, clear=False),
        patch("src.db.supabase_client.SupabaseRepo", return_value=MagicMock()),
        patch("src.ai.gemini_client.GeminiClient", return_value=MagicMock()),
        patch("src.ui.data_helpers.load_dashboard_bundle", return_value=sample_bundle),
    ):
        at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=20)
        at.run()
        assert not at.exception, f"Entrypoint app.py raised exception: {at.exception}"
        assert len(at.metric) >= 8

    # Exercise all 16 page renderers inside Streamlit ScriptRunContext
    def _run_all_pages(data: dict) -> None:
        from unittest.mock import MagicMock
        from src.ui.views_admin_alerts import render_admin_data_sources, render_alerts_watchlists
        from src.ui.views_enablement import (
            render_ai_copilot,
            render_product_comparison,
            render_sales_battlecards,
        )
        from src.ui.views_market_intel import (
            render_hiring_intelligence,
            render_market_position,
            render_news_intelligence,
            render_opportunity_dashboard,
            render_tender_intelligence,
        )
        from src.ui.views_overview import (
            render_competitor_landscape,
            render_competitor_monitoring,
            render_executive_overview,
            render_reports_exports,
        )
        from src.ui.views_search_traffic import render_seo_intelligence, render_traffic_intelligence

        for fn in (
            render_executive_overview,
            render_competitor_landscape,
            render_competitor_monitoring,
            render_traffic_intelligence,
            render_seo_intelligence,
            render_news_intelligence,
            render_hiring_intelligence,
            render_product_comparison,
            render_market_position,
            render_sales_battlecards,
            render_opportunity_dashboard,
            render_tender_intelligence,
            lambda b: render_ai_copilot(b, repo=MagicMock(), ai_client=MagicMock()),
            render_alerts_watchlists,
            render_reports_exports,
            render_admin_data_sources,
        ):
            fn(data)

    at_pages = AppTest.from_function(_run_all_pages, args=(sample_bundle,), default_timeout=20)
    at_pages.run()
    assert not at_pages.exception, f"One of the 16 pages raised an exception: {at_pages.exception}"


def test_streamlit_app_renders_offline_seed_preview_cleanly() -> None:
    import streamlit as st
    from streamlit.testing.v1 import AppTest

    st.cache_data.clear()
    st.cache_resource.clear()

    with (
        patch("dotenv.load_dotenv"),
        patch.dict("os.environ", {"DASHBOARD_PASSWORD": ""}, clear=False),
        patch("src.db.supabase_client.SupabaseRepo", side_effect=ValueError("unconfigured")),
        patch("src.ai.gemini_client.GeminiClient", side_effect=ValueError("unconfigured")),
    ):
        at = AppTest.from_file(str(ROOT_DIR / "app.py"), default_timeout=15)
        at.run()

    assert not at.exception, f"Offline AppTest raised exception: {at.exception}"


def test_exporters_produce_valid_pdf_xlsx_and_pptx() -> None:
    import io
    import zipfile
    import pandas as pd
    from src.ui.exporters import export_pdf_bytes, export_pptx_bytes, export_xlsx_bytes

    pdf_data = export_pdf_bytes(
        title="Godrej MHE Executive Summary",
        subtitle="Weekly Report",
        sections=[("KPIs", ["Competitors: 15", "Visibility: 82/100"])],
    )
    assert pdf_data.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_data[-32:]

    xlsx_data = export_xlsx_bytes({"Rankings": pd.DataFrame([{"Competitor": "Godrej", "Score": 90}])})
    with zipfile.ZipFile(io.BytesIO(xlsx_data), "r") as zf:
        names = set(zf.namelist())
        assert "xl/workbook.xml" in names
        assert "xl/worksheets/sheet1.xml" in names

    pptx_data = export_pptx_bytes(
        title="Executive Brief",
        subtitle="Public Data",
        slides=[("Top Threats", ["Toyota SAS positioning"])],
    )
    with zipfile.ZipFile(io.BytesIO(pptx_data), "r") as zf:
        names = set(zf.namelist())
        assert "ppt/presentation.xml" in names
        assert "ppt/slides/slide1.xml" in names
        assert "ppt/slides/slide2.xml" in names


def test_dynamic_analytics_scoreboard_and_proxies() -> None:
    from src.ui.analytics import (
        compute_competitor_scoreboard,
        compute_dashboard_kpis,
        compute_feature_gaps,
        compute_traffic_proxy,
        extract_hiring_signals,
    )

    bundle = {
        "competitors": [
            {"id": "c0", "name": "Godrej Material Handling", "tier": 0, "domain": "godrejenterprises.com"},
            {"id": "c1", "name": "Toyota Material Handling India", "tier": 1, "domain": "toyotamaterialhandlingindia.com"},
        ],
        "snapshots": [],
        "products": [
            {"competitor_id": "c0", "model_name": "UNO", "category": "Electric Forklift", "capacity_kg": 3000, "lift_height_mm": 4500, "battery_type": "Lithium-Ion", "safety_features": ["OPS"], "telematics": {}, "automation_features": []},
        ],
        "news": [
            {"competitor_id": "c1", "title": "Toyota expands Pune plant hiring", "category": "Facility/Capex", "ai_summary": "Hiring 50 engineers", "url": "https://x.com/1", "published_at": "2026-12-07T00:00:00Z", "created_at": "2026-12-07T00:00:00Z"},
        ],
        "serp_keywords": [
            {"id": "k1", "keyword": "electric forklift india", "bucket": "Generic Product", "priority": 1},
        ],
        "serp_rankings": [
            {"keyword_id": "k1", "domain": "godrejenterprises.com", "position": 1, "url": "https://godrejenterprises.com", "title": "Godrej", "checked_at": "2026-12-01T00:00:00Z"},
            {"keyword_id": "k1", "domain": "toyotamaterialhandlingindia.com", "position": 3, "url": "https://toyotamaterialhandlingindia.com", "title": "Toyota", "checked_at": "2026-12-01T00:00:00Z"},
            {"keyword_id": "k1", "domain": "godrejenterprises.com", "position": 5, "url": "https://godrejenterprises.com", "title": "Godrej", "checked_at": "2026-11-01T00:00:00Z"},
        ],
    }

    sb = compute_competitor_scoreboard(bundle)
    assert len(sb) == 2
    assert set(sb["Overall Rank"]) == {1, 2}

    kpis = compute_dashboard_kpis(bundle, sb)
    assert kpis["total_competitors"] == 1
    assert "(SERP Proxy)" in kpis["traffic_growth_label"]

    traffic = compute_traffic_proxy(bundle, sb)
    assert not traffic["domain_df"].empty

    hiring = extract_hiring_signals(bundle)
    assert len(hiring) == 1

    gaps = compute_feature_gaps(bundle["products"], bundle["competitors"], "c1")
    assert not gaps.empty
