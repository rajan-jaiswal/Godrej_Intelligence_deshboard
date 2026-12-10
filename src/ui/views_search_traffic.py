"""Pages 04 & 05:
04. Traffic Intelligence (SERP-Derived Organic Proxy)
05. SEO & Keyword Intelligence (Ranking Distribution Donut, Keyword Gaps, Matchups, 12 Buckets)
"""

from __future__ import annotations

from typing import Any

import plotly.express as px
import streamlit as st

from src.ui.analytics import (
    compute_competitor_scoreboard,
    compute_ranking_distribution,
    compute_seo_intelligence,
    compute_traffic_proxy,
)
from src.ui.data_helpers import compute_serp_visibility
from src.ui.styles import render_card_header, render_page_header


def render_traffic_intelligence(bundle: dict[str, Any]) -> None:
    """04. Traffic Intelligence — Transparent SERP-derived organic proxy."""
    render_page_header(
        "Traffic Intelligence",
        "India organic traffic proxy derived strictly from Google India SERP positions (₹0 stack).",
        badge_text="SERP Proxy",
    )
    st.info(
        "Paid traffic intelligence tools (SimilarWeb, Semrush, Ahrefs) are excluded under the ₹0/month budget. "
        "Metrics below reflect organic click potential derived from live `serp_rankings` (`google.co.in`).",
        icon=":material/info:",
    )

    scoreboard = compute_competitor_scoreboard(bundle)
    traffic = compute_traffic_proxy(bundle, scoreboard)
    domain_df = traffic["domain_df"]
    trend_df = traffic["trend_df"]
    bucket_mix_df = traffic["bucket_mix_df"]

    if domain_df.empty:
        st.warning("No SERP rankings logged yet. Run `python -m src.pipelines.track_serp --mode=baseline` to populate.")
        return

    godrej_row = domain_df[domain_df["Tier"] == "Godrej (Baseline)"]
    g_visits = int(godrej_row["Traffic Proxy"].iloc[0]) if not godrej_row.empty else 0
    total_visits = max(1, int(domain_df["Traffic Proxy"].sum()))

    with st.grid(4, gap="medium"):
        st.metric("Godrej Est. Click Proxy", f"{g_visits:,}", border=True, height="stretch")
        st.metric("Share of Tracked Proxy", f"{round((g_visits / total_visits) * 100, 1)}%", border=True, height="stretch")
        st.metric("Ranking Domains", len(domain_df), border=True, height="stretch")
        st.metric("Primary Geography", "India (gl=in)", border=True, height="stretch")

    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1:
        with st.container(border=True):
            render_card_header("Competitor Traffic Proxy Comparison", "Based on Top-20 India SERP rankings")
            if not trend_df.empty and trend_df["Date"].nunique() >= 2:
                fig = px.line(trend_df, x="Date", y="Est Visits Proxy", color="Competitor", markers=True)
            else:
                fig = px.bar(
                    domain_df.head(10).sort_values("Traffic Proxy", ascending=True),
                    x="Traffic Proxy",
                    y="Competitor",
                    color="Tier",
                    orientation="h",
                )
            st.plotly_chart(fig, width="stretch", alt="Estimated organic traffic proxy comparison across competitors.")

    with c2:
        with st.container(border=True):
            render_card_header("Organic Intent Channels", "Share by keyword bucket")
            fig_pie = px.pie(bucket_mix_df, values="Est Visits Proxy", names="Bucket", hole=0.52)
            st.plotly_chart(fig_pie, width="stretch", alt="Organic traffic proxy split by buyer-journey keyword bucket.")

    with st.container(border=True):
        render_card_header("Domain Traffic Proxy Leaderboard")
        st.dataframe(
            domain_df,
            width="stretch",
            hide_index=True,
            alt="Domain organic traffic proxy leaderboard.",
        )


def render_seo_intelligence(bundle: dict[str, Any]) -> None:
    """05. SEO & Keyword Intelligence — Ranking Donut, Gaps, Head-to-Head Matchups, 12 Buckets."""
    render_page_header(
        "SEO & Keyword Intelligence",
        "Google India (`gl=in`) ranking distribution, keyword gaps, head-to-head matchups, and 12-bucket tracker.",
    )
    serp_keywords = bundle.get("serp_keywords", [])
    serp_rankings = bundle.get("serp_rankings", [])
    competitors = bundle.get("competitors", [])

    serp_data = compute_serp_visibility(serp_rankings, serp_keywords, competitors)
    dist_df = compute_ranking_distribution(bundle)
    seo_intel = compute_seo_intelligence(bundle)

    if serp_data["sov_df"].empty:
        st.info("Showing seeded keyword inventory (158 across 12 buckets). Run `track_serp --mode=baseline` for live positions.")
        st.dataframe(
            serp_keywords,
            width="stretch",
            hide_index=True,
            alt="Seeded India MHE SEO keywords across 12 buyer-journey buckets.",
        )
        return

    c_donut, c_gaps = st.columns([1, 1.4], gap="medium")
    with c_donut:
        with st.container(border=True):
            render_card_header("Godrej Ranking Distribution", f"{len(serp_keywords)} seeded keywords")
            if not dist_df.empty:
                fig_d = px.pie(dist_df, values="Keywords", names="Band", hole=0.58)
                st.plotly_chart(fig_d, width="stretch", alt="Distribution of Godrej MHE rankings across Top 3, 4-10, 11-20, and unranked.")

    with c_gaps:
        with st.container(border=True):
            render_card_header("Keyword Gap Analysis", "Competitor Top 10 vs Godrej position")
            if serp_data["gaps_df"].empty:
                st.success("No competitor Top-10 gaps in the current SERP snapshot.")
            else:
                st.dataframe(
                    serp_data["gaps_df"],
                    width="stretch",
                    hide_index=True,
                    column_config={"Competitor URL": st.column_config.LinkColumn("URL")},
                    alt="Keyword gap opportunities where Tier 1/2 competitors rank Top 10 ahead of Godrej.",
                )

    st.divider()
    view_mode = st.segmented_control(
        "SEO deep-dive view",
        ["Head-to-Head Matchups", "12-Bucket SERP Tracker", "Domain Share-of-Voice"],
        default="Head-to-Head Matchups",
        required=True,
        key="seo_subview",
        label_visibility="collapsed",
    )

    if view_mode == "Head-to-Head Matchups":
        matchup = st.segmented_control(
            "Matchup",
            list(seo_intel["matchups"].keys()),
            default=list(seo_intel["matchups"].keys())[0],
            required=True,
            key="seo_matchup",
            label_visibility="collapsed",
        )
        m_df = seo_intel["matchups"].get(matchup)
        if m_df is not None and not m_df.empty:
            st.dataframe(m_df, width="stretch", hide_index=True, alt=f"Head-to-head keyword rankings for {matchup}.")
        else:
            st.info(f"No overlapping keyword rankings recorded yet for {matchup}.")

    elif view_mode == "12-Bucket SERP Tracker":
        buckets = sorted(serp_data["rankings_df"]["Bucket"].unique().tolist())
        chosen = st.pills("Buckets", buckets, selection_mode="multi", default=buckets, key="seo_bucket_pills")
        filtered = serp_data["rankings_df"][serp_data["rankings_df"]["Bucket"].isin(chosen)] if chosen else serp_data["rankings_df"]
        st.dataframe(
            filtered,
            width="stretch",
            hide_index=True,
            column_config={"URL": st.column_config.LinkColumn("URL")},
            alt="Full India SERP keyword ranking tracker filtered by buyer-journey bucket.",
        )

    else:
        st.dataframe(
            serp_data["sov_df"],
            width="stretch",
            hide_index=True,
            alt="Domain Share-of-Voice leaderboard across India MHE SERPs.",
        )
