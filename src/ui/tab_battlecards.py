"""Tab 4 — Battle Cards & SWOT (Strictly Public-Data Drafts)."""

from __future__ import annotations

import html
from typing import Any

import streamlit as st

from src.ui.styles import render_public_data_badge


def render_tab_battlecards(bundle: dict[str, Any]) -> None:
    """Render Tab 4: AI-Drafted SWOT & Battle Cards."""
    render_public_data_badge()

    competitors = bundle.get("competitors", [])
    battle_cards = bundle.get("battle_cards", [])

    comp_map = {c["id"]: c for c in competitors if int(c.get("tier", 9)) != 0}
    card_by_comp = {b["competitor_id"]: b for b in battle_cards}

    if not comp_map:
        st.info("No competitors configured.")
        return

    comp_ids = sorted(
        comp_map.keys(),
        key=lambda cid: (int(comp_map[cid].get("tier", 9)), comp_map[cid]["name"]),
    )
    selected_id = st.selectbox(
        "Select Competitor Battle Card",
        options=comp_ids,
        format_func=lambda cid: f"[Tier {comp_map[cid]['tier']}] {comp_map[cid]['name']}",
        key="battlecard_selector",
    )

    card = card_by_comp.get(selected_id)
    comp = comp_map[selected_id]

    if not card:
        st.info(
            f"No battle card generated yet for **{comp['name']}**. "
            "Tier 1 battle cards are generated automatically every Monday via "
            "`python -m src.pipelines.generate_battlecards`."
        )
        return

    st.caption(f"Last updated (UTC): {str(card.get('updated_at', ''))[:19]}")
    swot = card.get("swot_json") or {}

    # 2x2 SWOT Grid
    r1c1, r1c2 = st.columns(2)
    with r1c1:
        _render_swot_box("Strengths (Competitor)", swot.get("strengths") or [])
    with r1c2:
        _render_swot_box("Weaknesses (Competitor)", swot.get("weaknesses") or [])

    r2c1, r2c2 = st.columns(2)
    with r2c1:
        _render_swot_box("Opportunities for Godrej MHE", swot.get("opportunities") or [])
    with r2c2:
        _render_swot_box("Threats to Watch", swot.get("threats") or [])

    with st.expander("Executive Strengths & Weaknesses Summary", expanded=True):
        st.markdown("**Strengths**")
        st.write(card.get("strengths") or "-")
        st.markdown("**Weaknesses**")
        st.write(card.get("weaknesses") or "-")

    with st.expander("Sales Objection Handling Scripts", expanded=True):
        st.write(card.get("objection_handling") or "-")

    with st.expander("Godrej MHE Winning Strategy", expanded=True):
        st.write(card.get("winning_strategy") or "-")

    st.divider()
    st.subheader("Offline Pricing & Tender Notes (Session-Only — Never Saved to Cloud/AI)")
    offline_notes = st.text_area(
        "Add confidential pricing, dealer margin, or bid strategy notes locally for export:",
        placeholder="Example: Regional dealer quote comparison or AMC bundle notes (stays in browser memory only).",
        key=f"offline_notes_{selected_id}",
    )
    export_md = (
        f"# Battle Card: {comp['name']} (Tier {comp['tier']})\n"
        f"**Status:** Public-Data Draft + Local Offline Notes\n\n"
        f"## Strengths\n{card.get('strengths', '')}\n\n"
        f"## Weaknesses\n{card.get('weaknesses', '')}\n\n"
        f"## Objection Handling\n{card.get('objection_handling', '')}\n\n"
        f"## Winning Strategy\n{card.get('winning_strategy', '')}\n\n"
        f"## Offline Commercial Notes\n{offline_notes or '(None added)'}\n"
    )
    st.download_button(
        "Export Complete Battle Card (.md) Offline",
        data=export_md.encode("utf-8"),
        file_name=f"battlecard_{comp['domain']}.md",
        mime="text/markdown",
        key=f"bc_export_{selected_id}",
    )


def _render_swot_box(title: str, bullets: list[str]) -> None:
    items_html = (
        "".join(f"<li>{html.escape(str(b))}</li>" for b in bullets)
        if bullets
        else "<li>No items yet.</li>"
    )
    st.markdown(
        f'<div class="swot-card"><div class="swot-title">{html.escape(title)}</div>'
        f"<ul>{items_html}</ul></div>",
        unsafe_allow_html=True,
    )
