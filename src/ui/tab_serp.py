"""Tab 3 — India SERP Visibility & Content Gap Opportunities."""

from __future__ import annotations

from typing import Any

import plotly.express as px
import streamlit as st

from src.ui.data_helpers import compute_serp_visibility


def render_tab_serp(bundle: dict[str, Any]) -> None:
    """Render Tab 3: India SERP Visibility."""
    competitors = bundle.get("competitors", [])
    serp_keywords = bundle.get("serp_keywords", [])
    serp_rankings = bundle.get("serp_rankings", [])

    serp_data = compute_serp_visibility(serp_rankings, serp_keywords, competitors)
    sov_df = serp_data["sov_df"]
    rankings_df = serp_data["rankings_df"]
    gaps_df = serp_data["gaps_df"]

    if sov_df.empty:
        st.info(
            "No India SERP rankings recorded yet. Run `python -m src.pipelines.track_serp --mode=baseline` "
            "(Serper.dev) or `--mode=monthly` (SerpApi) to populate Google India (`gl=in`) visibility."
        )
        if serp_keywords:
            st.subheader(f"Seeded India MHE Keywords ({len(serp_keywords)} across 12 buckets)")
            buckets = sorted({k["bucket"] for k in serp_keywords})
            chosen_bucket = st.selectbox("Preview Bucket", options=["All"] + buckets, key="serp_preview_bucket")
            preview = [
                k for k in serp_keywords if chosen_bucket == "All" or k["bucket"] == chosen_bucket
            ]
            st.dataframe(preview, width="stretch", hide_index=True)
        return

    # KPI Summary anchored on Godrej vs Leader
    godrej_row = sov_df[sov_df["Tier"] == "Godrej"]
    g_top3 = int(godrej_row["Top 3"].iloc[0]) if not godrej_row.empty else 0
    g_top10 = int(godrej_row["Top 10"].iloc[0]) if not godrej_row.empty else 0
    g_vis = float(godrej_row["Visibility Score"].iloc[0]) if not godrej_row.empty else 0.0

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Godrej Top 3 Keywords", g_top3)
    m2.metric("Godrej Top 10 Keywords", g_top10)
    m3.metric("Godrej Visibility Score", f"{g_vis}/100")
    m4.metric("Content Gap Opportunities", len(gaps_df))

    col_chart, col_table = st.columns([1.15, 1], gap="large")
    with col_chart:
        top_sov = sov_df.head(12).sort_values("Visibility Score", ascending=True)
        fig = px.bar(
            top_sov,
            x="Visibility Score",
            y="Competitor",
            color="Tier",
            orientation="h",
            hover_data=["Domain", "Top 3", "Top 10", "Avg Pos"],
            title="India Google SERP Share-of-Voice (Top 12 Domains)",
        )
        st.plotly_chart(fig, width="stretch")

    with col_table:
        st.subheader("Domain Share-of-Voice Leaderboard")
        st.dataframe(sov_df.head(20), width="stretch", hide_index=True)

    st.divider()
    st.subheader("Content-Gap Opportunities (Competitor Top 10, Godrej > 10 or Absent)")
    if gaps_df.empty:
        st.success("No content gaps detected across tracked Tier 1/2 competitors in the latest snapshot.")
    else:
        st.dataframe(
            gaps_df,
            width="stretch",
            hide_index=True,
            column_config={"Competitor URL": st.column_config.LinkColumn("Competitor URL")},
        )

    st.divider()
    st.subheader("Keyword Ranking Explorer")
    buckets = ["All"] + sorted(rankings_df["Bucket"].unique().tolist())
    chosen_bucket = st.selectbox("Filter by Buyer-Journey Bucket", options=buckets, key="serp_bucket_filter")
    filtered_ranks = (
        rankings_df if chosen_bucket == "All" else rankings_df[rankings_df["Bucket"] == chosen_bucket]
    )
    st.dataframe(
        filtered_ranks,
        width="stretch",
        hide_index=True,
        column_config={"URL": st.column_config.LinkColumn("URL")},
    )
