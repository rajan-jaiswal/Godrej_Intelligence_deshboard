"""Pages 06, 07, 09, 11, 12:
06. News & Market Signals
07. Hiring Intelligence (Public Career & News Signals)
09. Market & SWOT Analysis
11. Opportunity Center
12. Tender Intelligence (Public GeM/PSU SERP & News Only)
"""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from src.ui.analytics import (
    compute_competitor_scoreboard,
    compute_hiring_heatmap,
    compute_opportunities_and_tenders,
    compute_opportunities_list,
    enrich_news_intelligence,
    extract_hiring_signals,
)
from src.ui.data_helpers import compute_serp_visibility
from src.ui.styles import render_card_header, render_page_header


def render_news_intelligence(bundle: dict[str, Any]) -> None:
    """06. News & Market Signals — Pills filter + master-detail AI summary panel."""
    render_page_header(
        "News & Market Signals",
        "India MHE press releases, launches, capex, and tenders summarized via gemini-3.5-flash-lite.",
        badge_text="Google News India",
    )
    news_df = enrich_news_intelligence(bundle.get("news", []), bundle.get("competitors", []))
    if news_df.empty:
        st.info("No news events ingested yet. Run `python -m src.pipelines.fetch_news` to populate.")
        return

    pill_choice = st.pills(
        "Signal filter",
        ["All", "Product", "Business", "Tender", "Hiring"],
        default="All",
        key="news_filter_pills",
        label_visibility="collapsed",
    )

    filtered = news_df.copy()
    if pill_choice == "Product":
        filtered = filtered[filtered["Category"].str.contains("Launch|Automation", case=False, na=False)]
    elif pill_choice == "Business":
        filtered = filtered[filtered["Category"].str.contains("Facility|Partnership|Leadership", case=False, na=False)]
    elif pill_choice == "Tender":
        filtered = filtered[filtered["Title"].str.contains("tender|gem|psu|order", case=False, na=False)]
    elif pill_choice == "Hiring":
        filtered = filtered[filtered["Title"].str.contains("hire|hiring|plant|appoint|expand", case=False, na=False)]

    if filtered.empty:
        st.info(f"No stories matched the `{pill_choice}` filter.")
        return

    col_list, col_detail = st.columns([1.3, 1], gap="medium")
    with col_list:
        titles = filtered["Title"].tolist()
        selected_title = st.radio(
            "Select a headline for AI summary",
            options=titles,
            format_func=lambda t: f"[{filtered[filtered['Title'] == t]['Category'].iloc[0]}] {t}",
            key="news_selected_headline",
        )
    with col_detail:
        row = filtered[filtered["Title"] == selected_title].iloc[0]
        with st.container(border=True):
            render_card_header("AI Summary", f"{row['Source']} · {row['Date']}", badge=row["Sentiment"])
            st.markdown(f"**{row['Competitor']}** · Impact `{row['Impact Score']}/10`")
            st.write(row["Summary"] or row["Title"])
            st.link_button(
                "Read full article",
                row["URL"],
                icon=":material/open_in_new:",
                width="stretch",
            )


def render_hiring_intelligence(bundle: dict[str, Any]) -> None:
    """07. Hiring Intelligence — Public career/news heatmap & expansion signals."""
    render_page_header(
        "Hiring Intelligence",
        "Public workforce expansion, leadership appointments, and service-center hiring signals.",
        badge_text="Public Signals Only",
    )
    st.info(
        "LinkedIn scraping and paid talent APIs are excluded under `AGENTS.md`. This view aggregates "
        "public career, facility, and leadership announcements from India news and competitor sites.",
        icon=":material/info:",
    )

    heatmap_df = compute_hiring_heatmap(bundle)
    hiring_df = extract_hiring_signals(bundle)

    c_heat, c_table = st.columns([1, 1.3], gap="medium")
    with c_heat:
        with st.container(border=True):
            render_card_header("Hiring & Expansion Activity Heatmap", "Competitor x Month public signals")
            if heatmap_df.empty:
                st.info("No monthly hiring/expansion signals recorded yet.")
            else:
                piv = heatmap_df.pivot(index="Competitor", columns="Month", values="Signals").fillna(0)
                fig = px.imshow(piv, text_auto=True, aspect="auto", color_continuous_scale="Blues")
                st.plotly_chart(fig, width="stretch", alt="Heatmap of public hiring and expansion announcements by competitor and month.")

    with c_table:
        with st.container(border=True):
            render_card_header("Detected Leadership, Plant & Hiring Signals", f"{len(hiring_df)} public items")
            if hiring_df.empty:
                st.info("No hiring or leadership headlines matched in current news yet.")
            else:
                st.dataframe(
                    hiring_df,
                    width="stretch",
                    hide_index=True,
                    column_config={"URL": st.column_config.LinkColumn("URL")},
                    alt="Public hiring, leadership, and facility expansion announcements.",
                )


def render_market_position(bundle: dict[str, Any]) -> None:
    """09. Market & SWOT Analysis — SWOT Matrix, Positioning Map, Segment View."""
    render_page_header(
        "Market & SWOT Analysis",
        "Color-coded SWOT cards, competitive positioning map, and India share-of-voice.",
    )
    scoreboard = compute_competitor_scoreboard(bundle)
    serp_data = compute_serp_visibility(
        bundle.get("serp_rankings", []),
        bundle.get("serp_keywords", []),
        bundle.get("competitors", []),
    )

    sub = st.segmented_control(
        "Analysis view",
        ["SWOT Analysis", "Market Positioning", "Segment View"],
        default="SWOT Analysis",
        required=True,
        key="mkt_sub",
        label_visibility="collapsed",
    )

    if sub == "SWOT Analysis":
        c_pos, c_swot = st.columns([1.1, 1.2], gap="medium")
        with c_swot:
            battle_cards = bundle.get("battle_cards", [])
            comp_map = {c["id"]: c["name"] for c in bundle.get("competitors", [])}
            if not battle_cards:
                st.info("Run `python -m src.pipelines.generate_battlecards` to populate Tier 1 SWOT cards.")
            else:
                chosen_bc = st.selectbox(
                    "Select Competitor SWOT",
                    options=[b["competitor_id"] for b in battle_cards],
                    format_func=lambda cid: comp_map.get(cid, cid),
                    key="swot_comp_pick",
                )
                bc = next(b for b in battle_cards if b["competitor_id"] == chosen_bc)
                swot = bc.get("swot_json") or {}
                g1, g2 = st.columns(2)
                with g1:
                    with st.container(border=True):
                        st.markdown(":green-badge[Strengths]")
                        st.markdown("\n".join(f"- {x}" for x in (swot.get("strengths") or ["-"])))
                    with st.container(border=True):
                        st.markdown(":blue-badge[Opportunities]")
                        st.markdown("\n".join(f"- {x}" for x in (swot.get("opportunities") or ["-"])))
                with g2:
                    with st.container(border=True):
                        st.markdown(":orange-badge[Weaknesses]")
                        st.markdown("\n".join(f"- {x}" for x in (swot.get("weaknesses") or ["-"])))
                    with st.container(border=True):
                        st.markdown(":red-badge[Threats]")
                        st.markdown("\n".join(f"- {x}" for x in (swot.get("threats") or ["-"])))

        with c_pos:
            with st.container(border=True):
                render_card_header("Competitive Positioning", "SEO Visibility vs. Market Influence")
                if not scoreboard.empty:
                    fig = px.scatter(
                        scoreboard,
                        x="Visibility Score",
                        y="Market Influence",
                        color="Tier",
                        text="Competitor",
                    )
                    fig.update_traces(textposition="top center")
                    st.plotly_chart(fig, width="stretch", alt="Scatter plot of competitor visibility versus market influence.")

    elif sub == "Market Positioning":
        if not serp_data["sov_df"].empty:
            fig_sov = px.pie(serp_data["sov_df"].head(8), values="Top 10", names="Competitor", hole=0.5)
            st.plotly_chart(fig_sov, width="stretch", alt="Share of voice across Top-10 India SERP rankings.")
        st.dataframe(
            scoreboard[["Competitor", "Tier", "Market Influence", "Visibility Score", "Growth Score", "Threat Score"]],
            width="stretch",
            hide_index=True,
            alt="Competitive advantage matrix across tracked MHE brands.",
        )

    else:
        kw_df = pd.DataFrame(bundle.get("serp_keywords", []))
        if not kw_df.empty:
            seg_counts = kw_df.groupby("bucket", as_index=False).size().rename(columns={"size": "Keywords"})
            fig_seg = px.bar(seg_counts.sort_values("Keywords"), x="Keywords", y="bucket", orientation="h")
            st.plotly_chart(fig_seg, width="stretch", alt="Keyword coverage across all 12 buyer-journey segments.")


def render_opportunity_dashboard(bundle: dict[str, Any]) -> None:
    """11. Opportunity Center — Scored opportunities table & white-space tabs."""
    render_page_header(
        "Opportunity Center",
        "Prioritized white-space opportunities derived from India SERP gaps, emerging tech, and industry demand.",
    )
    scoreboard = compute_competitor_scoreboard(bundle)
    opps_df = compute_opportunities_list(bundle, scoreboard)
    opp_extra = compute_opportunities_and_tenders(bundle, scoreboard)

    if not opps_df.empty:
        segs = ["All"] + sorted(opps_df["Segment"].unique().tolist())
        statuses = ["All"] + sorted(opps_df["Status"].unique().tolist())
        c1, c2 = st.columns(2)
        with c1:
            seg_sel = st.selectbox("Segment", options=segs, key="opp_seg_sel")
        with c2:
            stat_sel = st.selectbox("Status", options=statuses, key="opp_stat_sel")

        view_df = opps_df.copy()
        if seg_sel != "All":
            view_df = view_df[view_df["Segment"] == seg_sel]
        if stat_sel != "All":
            view_df = view_df[view_df["Status"] == stat_sel]

        st.dataframe(
            view_df,
            width="stretch",
            hide_index=True,
            column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%d")},
            alt="Scored market and SEO opportunities for Godrej MHE.",
        )

    t1, t2 = st.tabs(["Industry & Automation Keywords", "Emerging Tech Products"])
    with t1:
        c_ind, c_auto = st.columns(2)
        with c_ind:
            st.markdown("**Industry Keywords**")
            if opp_extra["industry_keywords_df"].empty:
                st.info("No Industry bucket keywords found.")
            else:
                st.dataframe(
                    opp_extra["industry_keywords_df"][["keyword", "priority"]],
                    width="stretch",
                    hide_index=True,
                    alt="India industry MHE keywords.",
                )
        with c_auto:
            st.markdown("**Automation (AGV/AMR/ASRS) Keywords**")
            if opp_extra["automation_keywords_df"].empty:
                st.info("No Automation bucket keywords found.")
            else:
                st.dataframe(
                    opp_extra["automation_keywords_df"][["keyword", "priority"]],
                    width="stretch",
                    hide_index=True,
                    alt="Warehouse automation MHE keywords.",
                )
    with t2:
        if opp_extra["emerging_products_df"].empty:
            st.info("No Lithium-Ion or Automated competitor models extracted yet.")
        else:
            st.dataframe(
                opp_extra["emerging_products_df"],
                width="stretch",
                hide_index=True,
                alt="Extracted competitor Lithium-Ion and automated MHE models.",
            )


def render_tender_intelligence(bundle: dict[str, Any]) -> None:
    """12. Tender Intelligence — Public GeM/PSU SERP visibility & tender schedule."""
    render_page_header(
        "Tender Intelligence",
        "Public GeM, PSU, and Railways procurement SERP visibility and public order announcements.",
        badge_text="Public Signals Only",
    )
    st.warning(
        "Public Data Only Guardrail: Never upload confidential Godrej tender bids, commercial quotes, or pricing.",
        icon=":material/shield:",
    )

    scoreboard = compute_competitor_scoreboard(bundle)
    opp_data = compute_opportunities_and_tenders(bundle, scoreboard)

    c_left, c_right = st.columns([1.4, 1], gap="medium")
    with c_left:
        with st.container(border=True):
            render_card_header("Public Tender SERP Rankings", "Top-10 domains on GeM & PSU queries")
            if opp_data["tender_serp_df"].empty:
                st.info("Run `track_serp` to populate Top-10 organic rankings on GeM/PSU tender keywords.")
            else:
                st.dataframe(
                    opp_data["tender_serp_df"],
                    width="stretch",
                    hide_index=True,
                    column_config={"URL": st.column_config.LinkColumn("URL")},
                    alt="Top-10 domains ranking for public Indian MHE tender keywords.",
                )

        with st.container(border=True):
            render_card_header("Public Tender & Order-Win News")
            if opp_data["tender_news_df"].empty:
                st.info("No public tender or order-win announcements matched in recent news yet.")
            else:
                st.dataframe(
                    opp_data["tender_news_df"],
                    width="stretch",
                    hide_index=True,
                    column_config={"URL": st.column_config.LinkColumn("URL")},
                    alt="Public tender and order-win news announcements.",
                )

    with c_right:
        with st.container(border=True):
            render_card_header("Monitored Tender Queries", f"{len(opp_data['tender_keywords_df'])} GeM/PSU keywords")
            if opp_data["tender_keywords_df"].empty:
                st.info("No Tenders bucket keywords found.")
            else:
                st.dataframe(
                    opp_data["tender_keywords_df"][["keyword", "priority"]],
                    width="stretch",
                    hide_index=True,
                    alt="Tracked GeM, PSU, and government procurement MHE keywords.",
                )
        with st.container(border=True):
            render_card_header("Public Bid Readiness Checklist")
            st.markdown(
                "- Lead with **Made-in-India manufacturing** & GeM eligibility\n"
                "- Emphasize **nationwide spares SLA** over imported brands\n"
                "- Export a **Battle Card PDF** and attach internal pricing offline"
            )
