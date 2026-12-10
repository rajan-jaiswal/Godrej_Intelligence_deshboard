"""Pages 14 & 16:
14. Alerts & Watchlists
16. Admin & Data Sources
"""

from __future__ import annotations

import os
from typing import Any

import pandas as pd
import streamlit as st

from src.ui.analytics import build_alerts_feed
from src.ui.styles import render_card_header, render_page_header


def render_alerts_watchlists(bundle: dict[str, Any]) -> None:
    """14. Alerts & Watchlists — Severity filter pills + live alert feed + digest settings."""
    render_page_header(
        "Alerts & Watchlists",
        "Real-time alerts from detected website/brochure changes, tenders, hiring, and India news.",
    )
    alerts_df = build_alerts_feed(bundle)

    sev_pill = st.pills(
        "Severity filter",
        ["All", "High", "Medium", "Low", "Watchlist Only"],
        default="All",
        key="alerts_sev_pill",
        label_visibility="collapsed",
    )

    col_feed, col_settings = st.columns([1.6, 1], gap="medium")
    with col_feed:
        if alerts_df.empty:
            st.info("No alerts generated yet. Run `crawl_sites` and `fetch_news` to trigger alerts.")
        else:
            df = alerts_df.copy()
            if sev_pill in ("High", "Medium", "Low"):
                df = df[df["Severity"] == sev_pill]
            elif sev_pill == "Watchlist Only":
                watch_ids = st.session_state.get("watchlist_ids", set())
                watch_names = {c["name"] for c in bundle.get("competitors", []) if c["id"] in watch_ids}
                df = df[df["Competitor"].isin(watch_names)]

            if df.empty:
                st.info(f"No alerts match `{sev_pill}`.")
            else:
                for _, row in df.head(20).iterrows():
                    color = "red" if row["Severity"] == "High" else ("orange" if row["Severity"] == "Medium" else "gray")
                    with st.container(border=True):
                        st.markdown(
                            f":{color}-badge[{row['Severity']}] :blue-badge[{row['Type']}] "
                            f"**{row['Competitor']}** · `{row['Date']}`"
                        )
                        if row["URL"]:
                            st.markdown(f"[{row['Alert']}]({row['URL']})")
                        else:
                            st.write(row["Alert"])

    with col_settings:
        with st.container(border=True):
            render_card_header("Alert Settings", "Email digest routing via Gmail SMTP")
            st.toggle("Website & Brochure Changes", value=True, key="al_t_web")
            st.toggle("News & Press Releases", value=True, key="al_t_news")
            st.toggle("Public Tender Signals", value=True, key="al_t_tend")
            st.toggle("Hiring & Plant Expansion", value=True, key="al_t_hire")
            st.selectbox(
                "Email Digest Cadence",
                ["Weekly Monday Morning (GitHub Actions)", "Mon & Thu Keep-Alive Crawl"],
                key="al_freq",
            )
            st.caption(f"Configured recipient(s): `{os.getenv('DIGEST_RECIPIENTS') or 'Not set in .env'}`")


def render_admin_data_sources(bundle: dict[str, Any]) -> None:
    """16. Admin & Data Sources — Live table row counts, connector health & CLI commands."""
    render_page_header(
        "Admin & Data Sources",
        "100% live Supabase database table counts, free-tier API status, and pipeline controls.",
    )

    sub = st.segmented_control(
        "Admin section",
        ["Data Sources", "Database Health", "Pipeline Commands"],
        default="Data Sources",
        required=True,
        key="admin_sub",
        label_visibility="collapsed",
    )

    if sub == "Data Sources":
        connectors = [
            ("Supabase PostgreSQL + pgvector", bool(bundle.get("connected")), "Primary storage & 768d vector store"),
            ("Google AI Studio (Gemini)", bool(os.getenv("GEMINI_API_KEY")), "3.5-flash-lite / 3.8-flash / embedding-2"),
            ("Serper.dev (Baseline SERP)", bool(os.getenv("SERPER_API_KEY")), "One-off India gl=in audit"),
            ("SerpApi (Monthly SERP)", bool(os.getenv("SERPAPI_KEY")), "250 searches/month priority=1 tracker"),
            ("Gmail SMTP Digest", bool(os.getenv("GMAIL_USER") and os.getenv("GMAIL_APP_PASSWORD")), "Monday morning HTML brief"),
            ("Playwright + Google News RSS", True, "Public web/PDF crawler & RSS (₹0)"),
        ]
        with st.grid(3, gap="medium"):
            for name, ok, desc in connectors:
                with st.container(border=True, height="stretch"):
                    badge = ":green-badge[Connected]" if ok else ":orange-badge[Missing Key]"
                    st.markdown(f"**{name}** {badge}")
                    st.caption(desc)

    elif sub == "Database Health":
        counts = bundle.get("table_counts") or {}
        if not counts:
            st.warning("Supabase not connected or table counts unavailable.")
        else:
            df = pd.DataFrame([{"Supabase Table": k, "Live Row Count": v} for k, v in counts.items()])
            st.dataframe(df, width="stretch", hide_index=True, alt="Exact live row counts across all 8 Supabase tables.")

    else:
        st.markdown("Run any ₹0 pipeline manually in your terminal:")
        st.code(
            "python -m src.db.seed_db\n"
            "python -m src.pipelines.track_serp --mode=baseline\n"
            "python -m src.pipelines.crawl_sites\n"
            "python -m src.pipelines.fetch_news\n"
            "python -m src.pipelines.generate_battlecards\n"
            "python -m src.pipelines.send_digest",
            language="bash",
        )
