"""Reusable native Streamlit card headers, badges, and section helpers."""

from __future__ import annotations

import streamlit as st


def inject_executive_css() -> None:
    """No-op kept for backwards compatibility; styling lives in .streamlit/config.toml."""
    return None


def render_page_header(title: str, subtitle: str, badge_text: str | None = None) -> None:
    """Render a clean executive page header with optional semantic badge."""
    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(gap=None):
            st.title(title, anchor=False)
            st.caption(subtitle)
        if badge_text:
            st.badge(badge_text, icon=":material/verified:", color="blue")


def render_public_data_badge() -> None:
    """Display mandatory public-data-only guardrail alert."""
    st.warning(
        "Compiled strictly from public competitor websites, PDF brochures, Google News India, "
        "and public SERPs. Add confidential Godrej pricing or tender terms offline only.",
        icon=":material/shield:",
    )
    st.caption("**Public-Data Draft — Add Internal Pricing Offline**")


def render_card_header(title: str, caption: str | None = None, badge: str | None = None) -> None:
    """Render consistent BI card header with optional caption and badge."""
    with st.container(horizontal=True, vertical_alignment="center"):
        with st.container(gap=None):
            if badge:
                st.markdown(f"**{title}** :blue-badge[{badge}]")
            else:
                st.markdown(f"**{title}**")
            if caption:
                st.caption(caption)
