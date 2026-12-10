"""Tab 1 — Competitor Radar (Website/Brochure Changes + India News Feed)."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.ui.data_helpers import filter_radar_items


def render_tab_radar(bundle: dict[str, Any]) -> None:
    """Render Tab 1: Competitor Radar."""
    competitors = bundle.get("competitors", [])
    snapshots = bundle.get("snapshots", [])
    news = bundle.get("news", [])

    comp_by_id = {c["id"]: c for c in competitors}
    changes = [s for s in snapshots if s.get("detected_change")]

    # Filter bar
    col_f1, col_f2, col_f3 = st.columns([1.2, 2.2, 1.0])
    with col_f1:
        selected_tiers = st.multiselect(
            "Filter by Tier",
            options=[0, 1, 2, 3],
            default=[1, 2, 3],
            format_func=lambda t: "Godrej (Baseline)" if t == 0 else f"Tier {t}",
            key="radar_tiers",
        )
    with col_f2:
        tier_comps = [c for c in competitors if not selected_tiers or int(c.get("tier", 9)) in selected_tiers]
        comp_options = {c["id"]: c["name"] for c in tier_comps}
        selected_comp_ids = st.multiselect(
            "Filter by Competitor",
            options=list(comp_options.keys()),
            format_func=lambda cid: comp_options.get(cid, cid),
            key="radar_comps",
        )
    with col_f3:
        include_market = st.checkbox("Include India Market News", value=True, key="radar_market_news")

    filtered_changes = filter_radar_items(
        changes, competitors, selected_tiers, selected_comp_ids, include_market_news=False
    )
    filtered_news = filter_radar_items(
        news, competitors, selected_tiers, selected_comp_ids, include_market_news=include_market
    )

    # KPI Row
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Tracked Competitors", len(competitors))
    k2.metric("Detected Site/PDF Changes (30d)", len(filtered_changes))
    k3.metric("Total Crawled Snapshots (30d)", len(snapshots))
    k4.metric("India News Events (30d)", len(filtered_news))

    st.divider()
    left_col, right_col = st.columns([1, 1], gap="large")

    with left_col:
        st.subheader("Website & Brochure Change Log")
        if not filtered_changes:
            st.info(
                "No website or PDF brochure changes detected for the selected filters yet. "
                "Run `python -m src.pipelines.crawl_sites` to populate baseline and change snapshots."
            )
        else:
            for item in filtered_changes[:25]:
                comp_name = comp_by_id.get(item.get("competitor_id"), {}).get("name", "Competitor")
                summary = item.get("summary_json") or {}
                sig = str(summary.get("significance", "low")).upper()
                crawled_at = str(item.get("crawled_at", ""))[:10]
                with st.container(border=True):
                    st.markdown(f"**{comp_name}** · `{sig}` · {crawled_at}")
                    st.markdown(f"[{item.get('url')}]({item.get('url')})")
                    st.write(summary.get("what_changed", "Content update detected."))

    with right_col:
        st.subheader("India MHE News Feed")
        if not filtered_news:
            st.info(
                "No India news events matching the selected filters yet. "
                "Run `python -m src.pipelines.fetch_news` to ingest Google News India RSS."
            )
        else:
            for item in filtered_news[:25]:
                cid = item.get("competitor_id")
                comp_name = comp_by_id.get(cid, {}).get("name", "India MHE Market") if cid else "India MHE Market"
                pub_date = str(item.get("published_at") or item.get("created_at") or "")[:10]
                cat = item.get("category", "General")
                with st.container(border=True):
                    st.markdown(f"**{comp_name}** · `{cat}` · {pub_date}")
                    st.markdown(f"[{item.get('title')}]({item.get('url')})")
                    st.caption(f"Source: {item.get('source_name', 'Google News India')}")
                    if item.get("ai_summary"):
                        st.write(item["ai_summary"])
