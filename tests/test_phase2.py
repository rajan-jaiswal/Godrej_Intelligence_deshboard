"""Phase 2 test suite (SERP tracker, Battle Cards, HTML Email Digest, GitHub Actions).

All network, SERP API, Gemini AI, Supabase, and SMTP calls are mocked.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. India SERP Tracking Tests (`track_serp.py`)
# ---------------------------------------------------------------------------


def test_serp_monthly_cap_guard_blocks_over_250() -> None:
    from src.pipelines.track_serp import (
        MONTHLY_SERPAPI_CAP,
        SerpBudgetExceededError,
        enforce_monthly_cap,
    )

    ok_batch = [{"keyword": f"kw {i}"} for i in range(MONTHLY_SERPAPI_CAP)]
    assert len(enforce_monthly_cap(ok_batch)) == MONTHLY_SERPAPI_CAP

    too_big = [{"keyword": f"kw {i}"} for i in range(MONTHLY_SERPAPI_CAP + 1)]
    with pytest.raises(SerpBudgetExceededError):
        enforce_monthly_cap(too_big)


def test_track_serp_baseline_and_monthly_modes() -> None:
    from src.pipelines.track_serp import extract_domain, run_track_serp

    assert extract_domain("https://www.GodrejEnterprises.com/mhe") == "godrejenterprises.com"

    mock_repo = MagicMock()
    mock_repo.get_serp_keywords.side_effect = [
        [
            {"id": "kw-1", "keyword": "godrej forklift", "priority": 1},
            {"id": "kw-2", "keyword": "rough terrain forklift india", "priority": 2},
        ],
        [
            {"id": "kw-1", "keyword": "godrej forklift", "priority": 1},
        ],
    ]
    mock_repo.insert_serp_rankings.return_value = 2

    serper_mock = MagicMock(
        return_value=[
            {
                "position": 1,
                "url": "https://www.godrejenterprises.com/material-handling",
                "domain": "godrejenterprises.com",
                "title": "Godrej Forklifts",
            }
        ]
    )
    serpapi_mock = MagicMock(
        return_value=[
            {
                "position": 2,
                "url": "https://www.toyotamaterialhandlingindia.com/",
                "domain": "toyotamaterialhandlingindia.com",
                "title": "Toyota Forklifts India",
            }
        ]
    )

    with patch.dict("os.environ", {"SERPER_API_KEY": "test-serper", "SERPAPI_KEY": "test-serpapi"}):
        res_base = run_track_serp(mode="baseline", repo=mock_repo, serper_fn=serper_mock)
        assert res_base["queries_executed"] == 2
        assert serper_mock.call_count == 2

        res_month = run_track_serp(mode="monthly", repo=mock_repo, serpapi_fn=serpapi_mock)
        assert res_month["queries_executed"] == 1
        assert serpapi_mock.call_count == 1
        # Verify monthly mode requested priority=1 keywords from SupabaseRepo
        assert mock_repo.get_serp_keywords.call_args_list[1].kwargs["priority"] == 1


def test_query_serper_india_parses_organic_results() -> None:
    from src.pipelines.track_serp import query_serper_india

    fake_resp = MagicMock()
    fake_resp.json.return_value = {
        "organic": [
            {
                "position": 1,
                "link": "https://www.jungheinrich.in/products",
                "title": "Jungheinrich Reach Trucks",
            },
            {"position": 2, "link": "https://www.crown.com/en-in/", "title": "Crown India"},
        ]
    }

    with patch("src.pipelines.track_serp.requests.post", return_value=fake_resp) as post_mock:
        hits = query_serper_india("reach truck india", api_key="dummy-key")

    assert len(hits) == 2
    assert hits[0]["domain"] == "jungheinrich.in"
    assert hits[1]["position"] == 2
    assert post_mock.call_args.kwargs["json"]["gl"] == "in"


# ---------------------------------------------------------------------------
# 2. Tier 1 Battle Cards Generation Tests (`generate_battlecards.py`)
# ---------------------------------------------------------------------------


def test_generate_battlecards_targets_tier1_only_and_handles_rpd_cap() -> None:
    from src.ai.gemini_client import DailyQuotaExceededError
    from src.pipelines.generate_battlecards import (
        BattleCardSchema,
        SwotGrid,
        run_generate_battlecards,
    )

    mock_repo = MagicMock()
    mock_repo.get_active_competitors.return_value = [
        {"id": "c0", "name": "Godrej Material Handling", "tier": 0, "domain": "godrejenterprises.com"},
        {"id": "c1", "name": "Toyota Material Handling India", "tier": 1, "domain": "toyotamaterialhandlingindia.com"},
        {"id": "c2", "name": "Jungheinrich India", "tier": 1, "domain": "jungheinrich.in"},
        {"id": "c3", "name": "Maini Materials Movement", "tier": 2, "domain": "mainimaterials.com"},
    ]
    mock_repo.get_recent_snapshots.return_value = [
        {
            "competitor_id": "c1",
            "url": "https://www.toyotamaterialhandlingindia.com/",
            "detected_change": True,
            "summary_json": {"what_changed": "Updated 8FBE brochure"},
            "crawled_at": "2026-12-06T10:00:00Z",
        }
    ]
    mock_repo.get_products.return_value = [
        {
            "competitor_id": "c1",
            "model_name": "8FBE20",
            "category": "Electric Forklift",
            "capacity_kg": 2000,
            "lift_height_mm": 4500,
            "battery_type": "Lead-Acid",
        }
    ]
    mock_repo.get_recent_news.return_value = []
    mock_repo.get_recent_serp_rankings.return_value = []

    sample_card = BattleCardSchema(
        swot_json=SwotGrid(strengths=["Strong SAS stability system"], weaknesses=["Higher imported lead times"]),
        strengths="Trusted global engineering.",
        weaknesses="Smaller tier-2 city service footprint vs Godrej.",
        objection_handling="Highlight Godrej nationwide parts SLA and local manufacturing.",
        winning_strategy="Lead with TCO and rapid spare-parts availability in India.",
    )

    mock_ai = MagicMock()
    mock_ai.generate_strategic_json.side_effect = [
        sample_card,
        DailyQuotaExceededError("20 RPD reached"),
    ]

    stats = run_generate_battlecards(repo=mock_repo, ai_client=mock_ai)
    assert stats["tier1_targeted"] == 2
    assert stats["updated"] == 1
    assert stats["errors"] == 1
    assert stats["updated_names"] == ["Toyota Material Handling India"]
    mock_repo.upsert_battle_card.assert_called_once()


# ---------------------------------------------------------------------------
# 3. Monday HTML Email Digest Tests (`send_digest.py`)
# ---------------------------------------------------------------------------


def test_compute_serp_highlights_and_render_html() -> None:
    from src.pipelines.send_digest import compute_serp_highlights, render_digest_html

    competitors = [
        {"id": "c0", "name": "Godrej Material Handling", "domain": "godrejenterprises.com"},
        {"id": "c1", "name": "Jungheinrich India", "domain": "jungheinrich.in"},
    ]
    rankings = [
        # Latest snapshot
        {
            "keyword_id": "k1",
            "domain": "godrejenterprises.com",
            "position": 2,
            "url": "https://www.godrejenterprises.com/mhe",
            "title": "Godrej Forklift",
            "checked_at": "2026-12-07T02:00:00Z",
        },
        # Previous snapshot
        {
            "keyword_id": "k1",
            "domain": "godrejenterprises.com",
            "position": 6,
            "url": "https://www.godrejenterprises.com/mhe",
            "title": "Godrej Forklift",
            "checked_at": "2026-11-01T02:00:00Z",
        },
    ]

    highlights = compute_serp_highlights(rankings, competitors)
    assert highlights["top10_by_domain"][0][1] == 1
    assert highlights["movers"][0]["delta"] == 4

    html_out = render_digest_html(
        competitors=competitors,
        changes=[
            {
                "competitor_id": "c1",
                "url": "https://www.jungheinrich.in/",
                "summary_json": {"what_changed": "Added Li-ion <script>alert(1)</script>"},
            }
        ],
        products=[],
        news=[],
        serp_highlights=highlights,
        battle_cards=[],
        report_date="07 Dec 2026",
    )
    assert "Public-Data Draft" in html_out
    assert "Add Internal Pricing Offline" in html_out
    assert "<script>alert(1)</script>" not in html_out
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_out


def test_run_send_digest_uses_gmail_smtp_and_supports_dry_run() -> None:
    from src.pipelines.send_digest import run_send_digest

    mock_repo = MagicMock()
    mock_repo.get_active_competitors.return_value = [
        {"id": "c0", "name": "Godrej Material Handling", "domain": "godrejenterprises.com"}
    ]
    mock_repo.get_recent_snapshots.return_value = []
    mock_repo.get_products.return_value = [
        {
            "competitor_id": "c0",
            "model_name": "UNO 3.0",
            "category": "Electric Forklift",
            "capacity_kg": 3000,
            "battery_type": "Lithium-Ion",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
    ]
    mock_repo.get_recent_news.return_value = []
    mock_repo.get_recent_serp_rankings.return_value = []
    mock_repo.get_battle_cards.return_value = []

    smtp_server = MagicMock()
    smtp_factory = MagicMock()
    smtp_factory.return_value.__enter__.return_value = smtp_server

    dry_res = run_send_digest(repo=mock_repo, dry_run=True, smtp_factory=smtp_factory)
    assert dry_res["sent"] is False
    smtp_factory.assert_not_called()

    env_vars = {
        "GMAIL_SENDER": "bot@gmail.com",
        "GMAIL_APP_PASSWORD": "abcd efgh ijkl mnop",
        "DIGEST_RECIPIENTS": "lead1@godrej.com, lead2@godrej.com",
    }
    with patch.dict("os.environ", env_vars):
        live_res = run_send_digest(repo=mock_repo, dry_run=False, smtp_factory=smtp_factory)

    assert live_res["sent"] is True
    assert live_res["recipient_count"] == 2
    smtp_server.login.assert_called_once_with("bot@gmail.com", "abcd efgh ijkl mnop")
    smtp_server.sendmail.assert_called_once()
    mock_repo.keep_alive_touch.assert_called_once()


# ---------------------------------------------------------------------------
# 4. GitHub Actions Workflow Contract Tests
# ---------------------------------------------------------------------------


def test_github_workflows_exist_and_follow_schedule_rules() -> None:
    weekly_yml = (ROOT_DIR / ".github" / "workflows" / "weekly_intel.yml").read_text(encoding="utf-8")
    monthly_yml = (ROOT_DIR / ".github" / "workflows" / "monthly_serp.yml").read_text(encoding="utf-8")

    # Mon & Thu cron + Playwright cache + Monday conditional battlecards/digest
    assert "30 1 * * 1,4" in weekly_yml
    assert "~/.cache/ms-playwright" in weekly_yml
    assert "src.pipelines.crawl_sites" in weekly_yml
    assert "src.pipelines.fetch_news" in weekly_yml
    assert "src.pipelines.generate_battlecards" in weekly_yml
    assert "src.pipelines.send_digest" in weekly_yml

    # 1st of month cron + monthly SERP mode
    assert "0 2 1 * *" in monthly_yml
    assert "src.pipelines.track_serp --mode=monthly" in monthly_yml
