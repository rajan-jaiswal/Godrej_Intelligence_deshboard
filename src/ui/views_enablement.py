"""Pages 08, 10 & 13:
08. Product Comparison (3-Column Side-by-Side + Feature Gaps + Spec Matrix)
10. Sales Battle Cards (Section Nav + PDF Download + Public-Data Draft Banner)
13. AI Copilot (Chat UI + Suggested Prompts + pgvector Brochure Citations)
"""

from __future__ import annotations

from typing import Any

import plotly.express as px
import streamlit as st

from src.ai.gemini_client import DailyQuotaExceededError, GeminiClient
from src.db.supabase_client import SupabaseRepo
from src.ui.analytics import (
    build_executive_summary_payload,
    compute_competitor_scoreboard,
    compute_dashboard_kpis,
    compute_feature_gaps,
)
from src.ui.data_helpers import answer_brochure_question, build_spec_matrix_df
from src.ui.exporters import export_pdf_bytes
from src.ui.styles import render_card_header, render_page_header, render_public_data_badge


def render_product_comparison(bundle: dict[str, Any]) -> None:
    """08. Product Comparison — 3-brand selector, spec matrix, gap table, scatter plot."""
    render_page_header(
        "Product Comparison",
        "Side-by-side MHE equipment comparison anchored on Godrej MHE vs. India & global competitors.",
    )
    competitors = bundle.get("competitors", [])
    products = bundle.get("products", [])
    non_godrej = [c for c in competitors if int(c.get("tier", 9)) != 0]
    comp_map = {c["id"]: c["name"] for c in non_godrej}

    if not non_godrej:
        st.info("No competitors seeded.")
        return

    ids = list(comp_map.keys())
    c1, c2, c3, c4 = st.columns([1.2, 1.2, 1, 1], vertical_alignment="bottom")
    with c1:
        comp_a = st.selectbox("Competitor A", options=ids, index=0, format_func=lambda k: comp_map[k], key="prod_comp_a")
    with c2:
        comp_b = st.selectbox(
            "Competitor B",
            options=ids,
            index=min(1, len(ids) - 1),
            format_func=lambda k: comp_map[k],
            key="prod_comp_b",
        )
    with c3:
        categories = ["All"] + sorted({p.get("category") or "General MHE" for p in products})
        cat_filter = st.selectbox("Category", options=categories, key="prod_cat")
    with c4:
        li_only = st.toggle("Lithium-Ion only", value=False, key="prod_li_only")

    selected_ids = list(dict.fromkeys([comp_a, comp_b]))

    # 3-Column Capability Cards matching Design Board 08
    godrej = next((c for c in competitors if int(c.get("tier", 9)) == 0), None)
    cards = [("Godrej MHE (Baseline)", godrej["id"] if godrej else None)] + [
        (comp_map[cid], cid) for cid in selected_ids
    ]
    cols = st.columns(len(cards), gap="medium")
    for col, (label, cid) in zip(cols, cards):
        sub = [p for p in products if p.get("competitor_id") == cid] if cid else []
        caps = [int(p["capacity_kg"]) for p in sub if p.get("capacity_kg") is not None]
        lifts = [int(p["lift_height_mm"]) for p in sub if p.get("lift_height_mm") is not None]
        li_cnt = sum(1 for p in sub if "lithium" in str(p.get("battery_type") or "").lower())
        with col:
            with st.container(border=True):
                st.markdown(f"**{label}**")
                st.metric("Models Extracted", len(sub))
                st.caption(
                    f"Max Capacity: **{max(caps) if caps else '-'} kg** · "
                    f"Max Lift: **{max(lifts) if lifts else '-'} mm** · "
                    f"Li-Ion Models: **{li_cnt}**"
                )

    df = build_spec_matrix_df(
        products=products,
        competitors=competitors,
        selected_competitor_ids=selected_ids,
        category_filter=cat_filter,
        battery_filter="All",
    )
    if li_only and not df.empty:
        df = df[df["Battery / Power"].str.contains("lithium", case=False, na=False)]

    if df.empty:
        st.info("No product specs extracted yet for this selection. Run `crawl_sites.py` to populate `products`.")
    else:
        st.dataframe(
            df,
            width="stretch",
            hide_index=True,
            column_config={"Source URL": st.column_config.LinkColumn("View Brochure / Source")},
            alt="Side-by-side product specification matrix comparing Godrej MHE and selected competitors.",
        )

    gap_df = compute_feature_gaps(products, competitors, comp_a)
    if not gap_df.empty:
        with st.container(border=True):
            render_card_header("Feature Gap Analysis", f"Godrej MHE vs {comp_map[comp_a]}")
            st.dataframe(gap_df, width="stretch", hide_index=True, alt="Capability feature gap scorecard.")


def render_sales_battlecards(bundle: dict[str, Any]) -> None:
    """10. Sales Battle Cards — Left section nav + PDF export + offline pricing notes."""
    render_page_header(
        "Sales Battle Cards",
        "AI-synthesized competitive playbooks and objection handling from public data.",
        badge_text="Public-Data Draft",
    )
    render_public_data_badge()

    competitors = bundle.get("competitors", [])
    battle_cards = bundle.get("battle_cards", [])
    comp_map = {c["id"]: c for c in competitors if int(c.get("tier", 9)) != 0}
    card_by_comp = {b["competitor_id"]: b for b in battle_cards}

    if not comp_map:
        st.info("No competitors seeded.")
        return

    comp_ids = sorted(comp_map.keys(), key=lambda cid: (int(comp_map[cid].get("tier", 9)), comp_map[cid]["name"]))
    c_sel, c_btn = st.columns([2.5, 1], vertical_alignment="bottom")
    with c_sel:
        selected_id = st.selectbox(
            "Select Competitor",
            options=comp_ids,
            format_func=lambda cid: f"[Tier {comp_map[cid]['tier']}] {comp_map[cid]['name']}",
            key="bc_select_comp",
        )
    comp = comp_map[selected_id]
    card = card_by_comp.get(selected_id)

    if not card:
        st.info(f"No battle card generated yet for **{comp['name']}**. Run `python -m src.pipelines.generate_battlecards`.")
        return

    swot = card.get("swot_json") or {}
    offline_notes = st.session_state.get(f"bc_notes_{selected_id}", "")
    pdf_bytes = export_pdf_bytes(
        title=f"Godrej MHE Battle Card: {comp['name']}",
        subtitle=f"Tier {comp['tier']} | Public-Data Draft (Add Internal Pricing Offline)",
        sections=[
            ("Key Strengths", swot.get("strengths") or [card.get("strengths", "-")]),
            ("Competitor Weaknesses", swot.get("weaknesses") or [card.get("weaknesses", "-")]),
            ("Common Objections", [card.get("objection_handling") or "-"]),
            ("Recommended Approach", [card.get("winning_strategy") or "-"]),
            ("Offline Commercial Notes", [offline_notes or "Add internal pricing offline before client bid."]),
        ],
    )
    with c_btn:
        st.download_button(
            "Export PDF",
            data=pdf_bytes,
            file_name=f"battlecard_{comp['domain']}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch",
        )

    col_nav, col_body = st.columns([1, 2.3], gap="medium")
    with col_nav:
        section = st.radio(
            "Battle card section",
            [
                "Key Strengths",
                "Weaknesses & Differentiators",
                "Common Objections",
                "Recommended Approach",
                "Tender-Specific Positioning",
                "Offline Commercial Notes",
            ],
            key="bc_section_nav",
        )
    with col_body:
        with st.container(border=True):
            st.subheader(f"{section} — {comp['name']}", anchor=False)
            if section == "Key Strengths":
                st.markdown("\n".join(f"- {x}" for x in (swot.get("strengths") or [card.get("strengths") or "-"])))
            elif section == "Weaknesses & Differentiators":
                st.markdown("\n".join(f"- {x}" for x in (swot.get("weaknesses") or [card.get("weaknesses") or "-"])))
            elif section == "Common Objections":
                st.write(card.get("objection_handling") or "-")
            elif section == "Recommended Approach":
                st.write(card.get("winning_strategy") or "-")
            elif section == "Tender-Specific Positioning":
                st.markdown(
                    "- Emphasize **Made-in-India manufacturing** and GeM readiness\n"
                    "- Contrast **local spares SLA** vs. imported parts wait times\n"
                    "- Highlight **Lithium-Ion TCO** and safety compliance"
                )
            else:
                st.text_area(
                    "Browser-only commercial notes (never sent to AI or Supabase)",
                    key=f"bc_notes_{selected_id}",
                    placeholder="Add regional dealer price benchmarks or AMC margin notes...",
                )


def render_ai_copilot(
    bundle: dict[str, Any],
    repo: SupabaseRepo | None,
    ai_client: GeminiClient | None,
) -> None:
    """13. AI Copilot — Suggested prompt chips + chat interface + Brochure RAG citations."""
    render_page_header(
        "AI Copilot",
        "Ask competitive intelligence questions grounded in Supabase data & indexed PDF brochures.",
        badge_text="Gemini 3.8 Flash + pgvector",
    )

    scoreboard = compute_competitor_scoreboard(bundle)
    kpis = compute_dashboard_kpis(bundle, scoreboard)
    exec_payload = build_executive_summary_payload(bundle, scoreboard, kpis)

    if "copilot_messages" not in st.session_state:
        st.session_state["copilot_messages"] = [
            {
                "role": "assistant",
                "content": (
                    "Hello! Ask me about competitor specifications from indexed PDF brochures, "
                    "India SERP gaps, or weekly market movements."
                ),
                "citations": [],
            }
        ]

    # Suggested prompt chips matching Design Board 13
    st.caption("Suggested queries:")
    prompts = [
        "Summarize recent competitor activity in India MHE",
        "What are key opportunities in India pharma or cold-chain?",
        "Compare Godrej vs Toyota forklifts from indexed brochures",
        "Draft public-data positioning for a GeM/PSU MHE tender",
    ]
    picked_chip = st.pills(
        "Suggested queries",
        prompts,
        key="copilot_chips",
        label_visibility="collapsed",
    )

    for msg in st.session_state["copilot_messages"]:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
            for idx, ch in enumerate(msg.get("citations") or [], start=1):
                st.caption(
                    f"[{idx}] {ch.get('competitor_name', 'Source')} — {ch.get('source_url', '')} "
                    f"(similarity {round(float(ch.get('similarity', 0)), 3)})"
                )

    user_q = st.chat_input("Ask anything about the India MHE market or competitor brochures...")
    active_prompt = user_q or picked_chip

    if not active_prompt:
        return

    st.session_state["copilot_messages"].append({"role": "user", "content": active_prompt, "citations": []})
    with st.chat_message("user"):
        st.write(active_prompt)

    with st.chat_message("assistant"):
        if repo is None or ai_client is None:
            reply = "Configure `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `GEMINI_API_KEY` to enable live AI Copilot."
            st.warning(reply)
            st.session_state["copilot_messages"].append({"role": "assistant", "content": reply, "citations": []})
            return

        with st.spinner("Searching pgvector brochures & synthesizing response..."):
            try:
                answer, chunks = answer_brochure_question(
                    question=active_prompt,
                    competitor_id=None,
                    repo=repo,
                    ai_client=ai_client,
                )
                # If no brochure PDFs are indexed yet, enrich cleanly from live Supabase summary
                if not chunks:
                    ctx = (
                        f"Live KPIs: {kpis}\n"
                        f"Top Threats: {exec_payload['top_threats']}\n"
                        f"Top Opportunities: {exec_payload['top_opportunities']}\n"
                        f"Recent News: {[n.get('Title') for n in exec_payload['recent_news']]}"
                    )
                    answer = ai_client.generate_strategic_text(
                        f"Answer based strictly on this live public MHE intelligence context:\n{ctx}\n\nQuestion: {active_prompt}"
                    )
                st.write(answer)
                for idx, ch in enumerate(chunks, start=1):
                    st.caption(f"[{idx}] {ch.get('competitor_name')} — {ch.get('source_url')}")
                st.session_state["copilot_messages"].append(
                    {"role": "assistant", "content": answer, "citations": chunks}
                )
            except DailyQuotaExceededError as exc:
                st.error(f"Free-tier RPD cap reached for gemini-3.8-flash: {exc}")
            except Exception as exc:
                st.error(f"AI Copilot error: {exc}")
