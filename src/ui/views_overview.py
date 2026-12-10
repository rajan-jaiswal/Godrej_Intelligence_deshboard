"""Pages 01–03 & 15:
01. Executive Overview
02. Competitor Landscape
03. Competitor Profile & Monitoring
15. Reports & Exports
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from src.ui.analytics import (
    build_executive_summary_payload,
    categorize_monitoring_events,
    compute_competitor_scoreboard,
    compute_dashboard_kpis,
    compute_market_activity_series,
    enrich_news_intelligence,
    extract_hiring_signals,
)
from src.ui.data_helpers import compute_serp_visibility, filter_radar_items
from src.ui.exporters import export_pdf_bytes, export_pptx_bytes, export_xlsx_bytes
from src.ui.styles import render_card_header, render_page_header


def render_executive_overview(bundle: dict[str, Any]) -> None:
    """01. Executive Overview — KPIs, Market Activity trend, and AI Executive Brief."""
    scoreboard = compute_competitor_scoreboard(bundle)
    kpis = compute_dashboard_kpis(bundle, scoreboard)
    activity_df = compute_market_activity_series(bundle)
    payload = build_executive_summary_payload(bundle, scoreboard, kpis)

    render_page_header(
        "Good morning — Godrej MHE Intelligence",
        f"Live competitive radar across India & global MHE | Last refreshed {datetime.now(timezone.utc).strftime('%d %b %Y %H:%M')} UTC",
        badge_text="Live Supabase" if bundle.get("connected") else "Offline Seed",
    )

    with st.container(horizontal=True, vertical_alignment="center"):
        region = st.segmented_control(
            "Market scope",
            ["India (gl=in)", "All Tracked Sources"],
            default="India (gl=in)",
            required=True,
            key="overview_region",
            label_visibility="collapsed",
        )
        horizon = st.segmented_control(
            "Timeframe",
            ["Last 7 days", "Last 30 days"],
            default="Last 30 days",
            required=True,
            key="overview_horizon",
            label_visibility="collapsed",
        )
        st.caption(f"Scope: **{region}** · Window: **{horizon}**")

    # 4 Primary KPI Cards matching Design Board 01
    tender_count = sum(
        1 for n in bundle.get("news", [])
        if any(t in f"{n.get('title', '')} {n.get('ai_summary', '')}".lower() for t in ("tender", "gem", "psu"))
    )
    serp_data = compute_serp_visibility(
        bundle.get("serp_rankings", []),
        bundle.get("serp_keywords", []),
        bundle.get("competitors", []),
    )
    opp_count = len(serp_data["gaps_df"]) if not serp_data["gaps_df"].empty else 0

    with st.grid(4, gap="medium"):
        st.metric(
            "Market Signals",
            len(bundle.get("news", [])) + sum(1 for s in bundle.get("snapshots", []) if s.get("detected_change")),
            delta=f"{kpis['weekly_activities']} this week",
            icon=":material/radar:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Competitors Tracked",
            kpis["total_competitors"],
            delta="Tiers 1–3 + Godrej",
            icon=":material/groups:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Keyword Opportunities",
            opp_count,
            delta=f"Score {kpis['opportunity_score']}/100",
            icon=":material/lightbulb:",
            border=True,
            height="stretch",
        )
        st.metric(
            "Tender Signals (30d)",
            tender_count,
            delta=f"Threat {kpis['threat_score']}/100",
            icon=":material/gavel:",
            border=True,
            height="stretch",
        )

    with st.grid(4, gap="medium"):
        st.metric("Godrej SEO Visibility", f"{kpis['seo_visibility_score']}/100", border=True, height="stretch")
        st.metric("Traffic Proxy Trend", kpis["traffic_growth_label"], border=True, height="stretch")
        st.metric("Market Sentiment", kpis["market_sentiment"], border=True, height="stretch")
        st.metric("Godrej Competitive Score", f"{kpis['godrej_competitive_score']}/100", border=True, height="stretch")

    col_chart, col_brief = st.columns([1.35, 1], gap="medium")
    with col_chart:
        with st.container(border=True):
            render_card_header("Market Activity", "Daily signals by intelligence channel", badge="Live")
            if activity_df.empty:
                st.info("No activity points logged yet. Run `crawl_sites` and `fetch_news` to populate.")
            else:
                fig = px.line(
                    activity_df,
                    x="Date",
                    y="Count",
                    color="Channel",
                    markers=True,
                )
                st.plotly_chart(
                    fig,
                    width="stretch",
                    alt="Daily market activity counts across News, Tenders, Hiring, and Website Changes.",
                )

    with col_brief:
        with st.container(border=True):
            render_card_header("AI Executive Brief", "Synthesized from live public signals", badge="Public Data")
            st.markdown(
                f"- **Competitors monitored:** {kpis['total_competitors']} brands across Tiers 1–3\n"
                f"- **Product models / launches:** {kpis['new_product_launches']}\n"
                f"- **Top recommendation:** {payload['actions'][0]}"
            )
            if payload["recent_news"]:
                st.caption("Latest headline:")
                top_n = payload["recent_news"][0]
                st.markdown(f"**{top_n['Competitor']}** — [{top_n['Title']}]({top_n['URL']})")


def render_competitor_landscape(bundle: dict[str, Any]) -> None:
    """02. Competitor Landscape — Ranked leaderboard with watchlist & visibility progress."""
    render_page_header(
        "Competitor Landscape",
        "Composite ranking across India SERP visibility, product innovation, and public market signals.",
    )
    scoreboard = compute_competitor_scoreboard(bundle)
    if scoreboard.empty:
        st.info("No competitors seeded in database.")
        return

    if "watchlist_ids" not in st.session_state:
        st.session_state["watchlist_ids"] = {
            c["id"] for c in bundle.get("competitors", []) if int(c.get("tier", 9)) == 1
        }

    c1, c2, c3 = st.columns([1.4, 1.5, 1], vertical_alignment="bottom")
    with c1:
        tier_sel = st.multiselect(
            "Filter by Tier",
            options=["Godrej (Baseline)", "Tier 1", "Tier 2", "Tier 3"],
            default=["Godrej (Baseline)", "Tier 1", "Tier 2", "Tier 3"],
            key="land_tiers",
        )
    with c2:
        search_q = st.text_input(
            "Search companies",
            placeholder="Filter by brand or domain...",
            key="land_search",
        )
    with c3:
        watch_only = st.toggle("Watchlist only", value=False, key="land_watch_only")

    df = scoreboard.copy()
    df["Watchlist"] = df["competitor_id"].apply(lambda cid: cid in st.session_state["watchlist_ids"])
    if tier_sel:
        df = df[df["Tier"].isin(tier_sel)]
    if search_q.strip():
        q = search_q.strip().lower()
        df = df[df["Competitor"].str.lower().str.contains(q) | df["Domain"].str.lower().str.contains(q)]
    if watch_only:
        df = df[df["Watchlist"]]

    display_cols = [
        "Overall Rank",
        "Rank Movement",
        "Competitor",
        "Tier",
        "Visibility Score",
        "Market Influence",
        "Growth Score",
        "Threat Score",
        "SERP Top 10",
        "Products Tracked",
        "News (30d)",
        "Watchlist",
    ]
    edited = st.data_editor(
        df[display_cols],
        width="stretch",
        hide_index=True,
        disabled=[c for c in display_cols if c != "Watchlist"],
        column_config={
            "Visibility Score": st.column_config.ProgressColumn("Visibility Score", min_value=0, max_value=100, format="%.1f"),
            "Threat Score": st.column_config.ProgressColumn("Threat Score", min_value=0, max_value=100, format="%.1f"),
            "Watchlist": st.column_config.CheckboxColumn("Watchlist"),
        },
        key="landscape_editor",
        alt="Ranked competitor landscape table with visibility, growth, threat scores, and watchlist toggles.",
    )
    # Persist watchlist toggles cleanly
    for idx, row in edited.iterrows():
        cid = df.iloc[idx]["competitor_id"] if idx < len(df) else None
        if cid:
            if row["Watchlist"]:
                st.session_state["watchlist_ids"].add(cid)
            else:
                st.session_state["watchlist_ids"].discard(cid)


def render_competitor_monitoring(bundle: dict[str, Any]) -> None:
    """03. Competitor Profile & Monitoring — 6 sub-tabs per selected company."""
    render_page_header(
        "Competitor Profile & Monitoring",
        "Deep-dive profile, website SHA-256 change log, extracted products, news, and hiring signals.",
    )
    competitors = bundle.get("competitors", [])
    if not competitors:
        st.info("No competitors seeded.")
        return

    comp_map = {c["id"]: c for c in competitors}
    selected_id = st.selectbox(
        "Select Company",
        options=list(comp_map.keys()),
        format_func=lambda cid: f"[{'Godrej' if comp_map[cid]['tier'] == 0 else 'Tier ' + str(comp_map[cid]['tier'])}] {comp_map[cid]['name']}",
        key="prof_comp_select",
    )
    comp = comp_map[selected_id]

    with st.container(border=True):
        c_left, c_right = st.columns([2.5, 1], vertical_alignment="center")
        with c_left:
            st.subheader(comp["name"], anchor=False)
            st.caption(
                f"Domain: `{comp['domain']}` · Tier: `{'Baseline' if comp['tier'] == 0 else comp['tier']}`"
            )
        with c_right:
            st.link_button(
                "Visit Official Site",
                f"https://{comp['domain']}",
                icon=":material/open_in_new:",
                width="stretch",
            )

    sub_tab = st.segmented_control(
        "Profile section",
        ["Overview", "Website Changes", "Products", "News", "Hiring", "Public URLs"],
        default="Website Changes",
        required=True,
        key="prof_subtab",
        label_visibility="collapsed",
    )

    comp_snaps = [s for s in bundle.get("snapshots", []) if s.get("competitor_id") == selected_id]
    comp_prods = [p for p in bundle.get("products", []) if p.get("competitor_id") == selected_id]
    comp_news = enrich_news_intelligence(
        [n for n in bundle.get("news", []) if n.get("competitor_id") == selected_id],
        competitors,
    )
    comp_hiring = extract_hiring_signals(
        {**bundle, "news": [n for n in bundle.get("news", []) if n.get("competitor_id") == selected_id]}
    )

    if sub_tab == "Overview":
        with st.grid(4, gap="medium"):
            st.metric("Crawled Snapshots", len(comp_snaps), border=True, height="stretch")
            st.metric("Detected Changes", sum(1 for s in comp_snaps if s.get("detected_change")), border=True, height="stretch")
            st.metric("Extracted Products", len(comp_prods), border=True, height="stretch")
            st.metric("India News (30d)", len(comp_news), border=True, height="stretch")

    elif sub_tab == "Website Changes":
        if not comp_snaps:
            st.info(f"No crawled snapshots recorded yet for {comp['name']}. Run `crawl_sites.py` to populate.")
        else:
            for snap in comp_snaps[:10]:
                summary = snap.get("summary_json") or {}
                changed_badge = ":orange-badge[Changed]" if snap.get("detected_change") else ":green-badge[Baseline]"
                with st.container(border=True):
                    st.markdown(f"{changed_badge} **{snap.get('url')}** · `{str(snap.get('crawled_at', ''))[:10]}`")
                    col_a, col_b = st.columns([1.4, 1])
                    with col_a:
                        st.caption(f"SHA-256: `{str(snap.get('content_hash', ''))[:16]}...`")
                        st.text((snap.get("raw_markdown") or "")[:450])
                    with col_b:
                        st.markdown("**AI Change Summary**")
                        st.write(summary.get("what_changed") or "Initial baseline snapshot captured.")

    elif sub_tab == "Products":
        if not comp_prods:
            st.info(f"No product specifications extracted yet for {comp['name']}.")
        else:
            st.dataframe(
                pd.DataFrame(comp_prods)[["model_name", "category", "capacity_kg", "lift_height_mm", "battery_type", "source_url"]],
                width="stretch",
                hide_index=True,
                column_config={"source_url": st.column_config.LinkColumn("Source URL")},
                alt=f"Extracted public product specifications for {comp['name']}.",
            )

    elif sub_tab == "News":
        if comp_news.empty:
            st.info(f"No India news events recorded for {comp['name']}.")
        else:
            st.dataframe(
                comp_news[["Date", "Category", "Sentiment", "Impact Score", "Title", "URL"]],
                width="stretch",
                hide_index=True,
                column_config={"URL": st.column_config.LinkColumn("URL")},
                alt=f"India news events for {comp['name']}.",
            )

    elif sub_tab == "Hiring":
        if comp_hiring.empty:
            st.info(f"No public hiring or facility expansion news detected for {comp['name']}.")
        else:
            st.dataframe(
                comp_hiring,
                width="stretch",
                hide_index=True,
                column_config={"URL": st.column_config.LinkColumn("URL")},
                alt=f"Public hiring and expansion signals for {comp['name']}.",
            )

    else:
        urls_json = comp.get("urls_json") or {}
        st.json(urls_json)


def render_reports_exports(bundle: dict[str, Any]) -> None:
    """15. Reports & Exports — Standard PDF/PPTX/XLSX downloads + Custom Export."""
    render_page_header(
        "Reports & Exports",
        "Download management-ready PDF, PowerPoint (.pptx), and Excel (.xlsx) reports built from live Supabase data.",
    )
    scoreboard = compute_competitor_scoreboard(bundle)
    kpis = compute_dashboard_kpis(bundle, scoreboard)
    payload = build_executive_summary_payload(bundle, scoreboard, kpis)
    serp_data = compute_serp_visibility(
        bundle.get("serp_rankings", []),
        bundle.get("serp_keywords", []),
        bundle.get("competitors", []),
    )
    hiring_df = extract_hiring_signals(bundle)
    date_tag = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    subtitle = f"Generated {date_tag} UTC | Public-Data Intelligence (Zero Paid APIs)"

    mode = st.segmented_control(
        "Report category",
        ["Standard Reports", "Custom Export", "Scheduled Digest"],
        default="Standard Reports",
        required=True,
        key="rep_mode",
        label_visibility="collapsed",
    )

    if mode == "Standard Reports":
        pdf_exec = export_pdf_bytes(
            "Godrej MHE — Executive Competitor Brief",
            subtitle,
            payload["sections"],
        )
        pptx_trends = export_pptx_bytes(
            "Godrej MHE — Market Trends & SERP Deck",
            subtitle,
            payload["sections"],
        )
        xlsx_full = export_xlsx_bytes(
            {
                "Competitor_Ranking": scoreboard.drop(columns=["competitor_id", "_tier_num"], errors="ignore"),
                "SERP_Share_of_Voice": serp_data["sov_df"],
                "Keyword_Gaps": serp_data["gaps_df"],
                "Recent_News": pd.DataFrame(payload["recent_news"]),
                "Hiring_Signals": hiring_df,
            }
        )
        pdf_hiring = export_pdf_bytes(
            "Godrej MHE — Public Hiring & Expansion Report",
            subtitle,
            [
                (
                    "Public Career & Facility Expansion Signals",
                    [f"{r['Competitor']} ({r['Signal Type']}): {r['Headline']}" for _, r in hiring_df.head(15).iterrows()]
                    or ["No hiring/expansion signals captured yet."],
                )
            ],
        )

        with st.grid(4, gap="medium"):
            with st.container(border=True, height="stretch"):
                st.markdown("**Competitive Landscape**")
                st.caption("Composite ranking, threat & visibility scores")
                st.badge("PDF", color="red")
                st.download_button("Download PDF", data=pdf_exec, file_name=f"competitive_landscape_{date_tag}.pdf", mime="application/pdf", width="stretch")

            with st.container(border=True, height="stretch"):
                st.markdown("**Market Trends Deck**")
                st.caption("Board-ready slide deck from live KPIs")
                st.badge("PPTX", color="orange")
                st.download_button("Download PPTX", data=pptx_trends, file_name=f"market_trends_{date_tag}.pptx", mime="application/vnd.openxmlformats-officedocument.presentationml.presentation", width="stretch")

            with st.container(border=True, height="stretch"):
                st.markdown("**Full Data Workbook**")
                st.caption("Multi-sheet rankings, SERP & gaps")
                st.badge("XLSX", color="green")
                st.download_button("Download XLSX", data=xlsx_full, file_name=f"godrej_mhe_workbook_{date_tag}.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")

            with st.container(border=True, height="stretch"):
                st.markdown("**Hiring & Expansion**")
                st.caption("Public news & leadership signals")
                st.badge("PDF", color="violet")
                st.download_button("Download PDF", data=pdf_hiring, file_name=f"hiring_signals_{date_tag}.pdf", mime="application/pdf", width="stretch")

    elif mode == "Custom Export":
        chosen_sheets = st.pills(
            "Select datasets to include in Excel export",
            ["Competitor Ranking", "SERP Share of Voice", "Keyword Gaps", "News Intelligence", "Products"],
            selection_mode="multi",
            default=["Competitor Ranking", "SERP Share of Voice"],
            key="custom_export_sheets",
        )
        sheet_map: dict[str, pd.DataFrame] = {}
        if "Competitor Ranking" in chosen_sheets:
            sheet_map["Competitor_Ranking"] = scoreboard.drop(columns=["competitor_id", "_tier_num"], errors="ignore")
        if "SERP Share of Voice" in chosen_sheets:
            sheet_map["SERP_SOV"] = serp_data["sov_df"]
        if "Keyword Gaps" in chosen_sheets:
            sheet_map["Keyword_Gaps"] = serp_data["gaps_df"]
        if "News Intelligence" in chosen_sheets:
            sheet_map["News"] = enrich_news_intelligence(bundle.get("news", []), bundle.get("competitors", []))
        if "Products" in chosen_sheets:
            sheet_map["Products"] = pd.DataFrame(bundle.get("products", []))

        custom_xlsx = export_xlsx_bytes(sheet_map)
        st.download_button(
            "Generate & Download Custom Excel (.xlsx)",
            data=custom_xlsx,
            file_name=f"godrej_custom_export_{date_tag}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary",
        )
    else:
        st.info("Automated Monday morning HTML email digest runs via `.github/workflows/weekly_intel.yml` (`send_digest.py`).")
        st.code("python -m src.pipelines.send_digest --dry-run", language="bash")
