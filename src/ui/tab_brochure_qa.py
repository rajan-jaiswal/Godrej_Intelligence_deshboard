"""Tab 5 — Brochure Q&A (pgvector RAG over competitor PDF brochures)."""

from __future__ import annotations

from typing import Any

import streamlit as st

from src.ai.gemini_client import DailyQuotaExceededError, GeminiClient
from src.db.supabase_client import SupabaseRepo
from src.ui.data_helpers import answer_brochure_question


def render_tab_brochure_qa(
    bundle: dict[str, Any],
    repo: SupabaseRepo | None,
    ai_client: GeminiClient | None,
) -> None:
    """Render Tab 5: Natural-language RAG over indexed brochure chunks."""
    st.caption(
        "Searches `brochure_chunks` (`gemini-embedding-2`, 768 dims) via `match_brochure_chunks` "
        "and synthesizes grounded answers with `gemini-3.8-flash` (respecting 5 RPM / 20 RPD free limits)."
    )

    competitors = bundle.get("competitors", [])
    comp_options = {"ALL": "All Indexed Competitors"}
    for comp in competitors:
        comp_options[comp["id"]] = f"{comp['name']} (Tier {comp['tier']})"

    c1, c2 = st.columns([3, 1.3])
    with c1:
        question = st.text_input(
            "Ask a technical or product specification question across MHE brochures",
            placeholder="e.g., Which reach trucks offer 12m+ lift height with lithium-ion batteries and cold storage protection?",
            key="brochure_qa_question",
        )
    with c2:
        selected_comp = st.selectbox(
            "Filter Competitor",
            options=list(comp_options.keys()),
            format_func=lambda k: comp_options[k],
            key="brochure_qa_comp",
        )

    ask_clicked = st.button("Search Brochures", type="primary", key="brochure_qa_btn")
    if not ask_clicked:
        return

    if repo is None or ai_client is None:
        st.warning(
            "Configure `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`/`SUPABASE_SECRET_KEY`, and "
            "`GEMINI_API_KEY` in `.env` or Streamlit Secrets to run live Brochure Q&A."
        )
        return

    filter_id = None if selected_comp == "ALL" else selected_comp
    with st.spinner("Embedding query & retrieving matching brochure excerpts..."):
        try:
            answer, chunks = answer_brochure_question(
                question=question,
                competitor_id=filter_id,
                repo=repo,
                ai_client=ai_client,
                match_count=6,
            )
        except DailyQuotaExceededError as exc:
            st.error(f"Free-tier daily quota safety cap reached for `gemini-3.8-flash`: {exc}")
            return
        except Exception as exc:
            st.error(f"Brochure Q&A error: {exc}")
            return

    st.subheader("Grounded Answer")
    st.write(answer)

    if chunks:
        st.subheader("Retrieved Brochure Citations")
        for idx, chunk in enumerate(chunks, start=1):
            sim = round(float(chunk.get("similarity", 0)), 3)
            comp_name = chunk.get("competitor_name", "Competitor")
            src = chunk.get("source_url", "")
            with st.expander(f"[{idx}] {comp_name} — Similarity: {sim}"):
                if src:
                    st.markdown(f"Source Brochure: [{src}]({src})")
                st.write(chunk.get("chunk_text", ""))
