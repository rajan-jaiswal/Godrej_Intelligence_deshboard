"""Godrej Material Handling (MHE) Competitor Intelligence Platform.

High-fidelity 16-page dynamic Streamlit executive workspace matching the
Godrej MHE Product Design System on a strict ₹0/month public-data stack.
"""

from __future__ import annotations

import hmac
import os
from typing import Any

import streamlit as st
from dotenv import load_dotenv

from src.ai.gemini_client import GeminiClient
from src.db.supabase_client import SupabaseRepo
from src.ui.data_helpers import load_dashboard_bundle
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
from src.ui.views_search_traffic import (
    render_seo_intelligence,
    render_traffic_intelligence,
)

load_dotenv()

st.set_page_config(
    page_icon=":material/precision_manufacturing:",
    layout="wide",
    initial_sidebar_state="expanded",
)


def _sync_streamlit_secrets_to_env() -> None:
    """Populate environment variables from st.secrets when deployed on Streamlit Cloud."""
    try:
        secrets_obj = st.secrets
        for key in (
            "SUPABASE_URL",
            "SUPABASE_SECRET_KEY",
            "SUPABASE_SERVICE_KEY",
            "SUPABASE_PUBLISHABLE_KEY",
            "SUPABASE_ANON_KEY",
            "GEMINI_API_KEY",
            "DASHBOARD_PASSWORD",
        ):
            if not os.getenv(key) and key in secrets_obj:
                os.environ[key] = str(secrets_obj[key])
    except Exception:
        pass


def _check_optional_passcode() -> bool:
    """Enforce optional DASHBOARD_PASSWORD gate if configured."""
    expected = os.getenv("DASHBOARD_PASSWORD", "").strip()
    if not expected:
        return True

    if st.session_state.get("authenticated"):
        return True

    st.title("Godrej MHE — Competitor Intelligence")
    st.info("This private intelligence workspace requires an access passcode.", icon=":material/lock:")
    entered = st.text_input("Access Passcode", type="password", key="login_passcode")
    if st.button("Unlock Workspace", type="primary"):
        if hmac.compare_digest(entered, expected):
            st.session_state["authenticated"] = True
            st.rerun()
        else:
            st.error("Invalid passcode.")
    return False


@st.cache_resource
def _get_repo() -> SupabaseRepo | None:
    try:
        return SupabaseRepo()
    except Exception:
        return None


@st.cache_resource
def _get_ai_client() -> GeminiClient | None:
    try:
        return GeminiClient()
    except Exception:
        return None


@st.cache_data(ttl=600, show_spinner=False)
def _fetch_bundle(_repo_ready: bool) -> dict[str, Any]:
    repo = _get_repo() if _repo_ready else None
    return load_dashboard_bundle(repo)


def main() -> None:
    _sync_streamlit_secrets_to_env()

    if not _check_optional_passcode():
        return

    repo = _get_repo()
    ai_client = _get_ai_client()
    bundle = _fetch_bundle(repo is not None)

    pages_by_section = {
        "Command Center": [
            st.Page(lambda: render_executive_overview(bundle), title="01 Executive Overview", icon=":material/dashboard:", url_path="executive-overview", default=True),
            st.Page(lambda: render_competitor_landscape(bundle), title="02 Competitor Landscape", icon=":material/leaderboard:", url_path="competitor-landscape"),
            st.Page(lambda: render_competitor_monitoring(bundle), title="03 Competitor Monitoring", icon=":material/radar:", url_path="competitor-monitoring"),
        ],
        "Digital & Market Signals": [
            st.Page(lambda: render_traffic_intelligence(bundle), title="04 Traffic Intelligence", icon=":material/trending_up:", url_path="traffic-intelligence"),
            st.Page(lambda: render_seo_intelligence(bundle), title="05 SEO & Keywords", icon=":material/search:", url_path="seo-intelligence"),
            st.Page(lambda: render_news_intelligence(bundle), title="06 News & Signals", icon=":material/newspaper:", url_path="news-signals"),
            st.Page(lambda: render_hiring_intelligence(bundle), title="07 Hiring Intelligence", icon=":material/work:", url_path="hiring-intelligence"),
        ],
        "Strategy & Enablement": [
            st.Page(lambda: render_product_comparison(bundle), title="08 Product Comparison", icon=":material/compare_arrows:", url_path="product-comparison"),
            st.Page(lambda: render_market_position(bundle), title="09 Market & SWOT", icon=":material/analytics:", url_path="market-swot"),
            st.Page(lambda: render_sales_battlecards(bundle), title="10 Sales Battle Cards", icon=":material/style:", url_path="sales-battlecards"),
            st.Page(lambda: render_opportunity_dashboard(bundle), title="11 Opportunity Center", icon=":material/lightbulb:", url_path="opportunity-center"),
            st.Page(lambda: render_tender_intelligence(bundle), title="12 Tender Intelligence", icon=":material/gavel:", url_path="tender-intelligence"),
        ],
        "Copilot, Alerts & Admin": [
            st.Page(lambda: render_ai_copilot(bundle, repo=repo, ai_client=ai_client), title="13 AI Copilot", icon=":material/smart_toy:", url_path="ai-copilot"),
            st.Page(lambda: render_alerts_watchlists(bundle), title="14 Alerts & Watchlists", icon=":material/notifications:", url_path="alerts-watchlists"),
            st.Page(lambda: render_reports_exports(bundle), title="15 Reports & Exports", icon=":material/download:", url_path="reports-exports"),
            st.Page(lambda: render_admin_data_sources(bundle), title="16 Admin & Data Sources", icon=":material/admin_panel_settings:", url_path="admin-data-sources"),
        ],
    }

    with st.sidebar:
        st.markdown("### Godrej MHE")
        st.caption("Competitive Intelligence · ₹0 Stack")
        if bundle.get("connected"):
            st.badge("Supabase Live", icon=":material/check_circle:", color="green")
        elif bundle.get("connection_error"):
            st.badge("Seed Preview (RLS)", icon=":material/warning:", color="orange")
        else:
            st.badge("Offline Seed", icon=":material/cloud_off:", color="gray")

        if st.button("Refresh Live Data", icon=":material/refresh:", width="stretch"):
            st.cache_data.clear()
            st.rerun()

    nav = st.navigation(pages_by_section, position="sidebar")
    nav.run()


if __name__ == "__main__":
    main()
