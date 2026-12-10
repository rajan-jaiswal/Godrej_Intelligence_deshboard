"""Tab 2 — Product Spec Matrix (Godrej MHE vs. Competitors)."""

from __future__ import annotations

from typing import Any

import plotly.express as px
import streamlit as st

from src.ui.data_helpers import build_spec_matrix_df


def render_tab_specs(bundle: dict[str, Any]) -> None:
    """Render Tab 2: Side-by-side Product Spec Matrix."""
    competitors = bundle.get("competitors", [])
    products = bundle.get("products", [])

    st.caption(
        "Godrej MHE (Tier 0 Baseline) is automatically anchored alongside your selected competitors."
    )

    non_godrej = [c for c in competitors if int(c.get("tier", 9)) != 0]
    comp_map = {c["id"]: c["name"] for c in non_godrej}

    categories = ["All"] + sorted({p.get("category") or "General MHE" for p in products})
    batteries = ["All"] + sorted({p.get("battery_type") or "Not Specified" for p in products})

    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        selected_comp_ids = st.multiselect(
            "Compare Godrej MHE Against",
            options=list(comp_map.keys()),
            default=list(comp_map.keys())[:5],
            format_func=lambda cid: comp_map.get(cid, cid),
            key="spec_comp_ids",
        )
    with c2:
        cat_filter = st.selectbox("Equipment Category", options=categories, key="spec_cat")
    with c3:
        batt_filter = st.selectbox("Power / Battery Type", options=batteries, key="spec_batt")

    caps = [float(p["capacity_kg"]) for p in products if p.get("capacity_kg") is not None]
    lifts = [float(p["lift_height_mm"]) for p in products if p.get("lift_height_mm") is not None]

    r1, r2 = st.columns(2)
    cap_range = None
    lift_range = None
    with r1:
        if caps and min(caps) < max(caps):
            cap_range = st.slider(
                "Rated Capacity (kg)",
                min_value=float(min(caps)),
                max_value=float(max(caps)),
                value=(float(min(caps)), float(max(caps))),
                key="spec_cap_slider",
            )
    with r2:
        if lifts and min(lifts) < max(lifts):
            lift_range = st.slider(
                "Max Lift Height (mm)",
                min_value=float(min(lifts)),
                max_value=float(max(lifts)),
                value=(float(min(lifts)), float(max(lifts))),
                key="spec_lift_slider",
            )

    df = build_spec_matrix_df(
        products=products,
        competitors=competitors,
        selected_competitor_ids=selected_comp_ids,
        category_filter=cat_filter,
        battery_filter=batt_filter,
        capacity_range=cap_range,
        lift_range=lift_range,
    )

    if df.empty:
        st.info(
            "No extracted public product specifications match the current filters yet. "
            "Run `python -m src.pipelines.crawl_sites` to extract product models from competitor pages and brochures."
        )
        return

    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        column_config={"Source URL": st.column_config.LinkColumn("Source URL")},
    )

    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download Spec Matrix CSV",
        data=csv_bytes,
        file_name="godrej_mhe_spec_matrix.csv",
        mime="text/csv",
        key="spec_csv_dl",
    )

    chart_df = df.dropna(subset=["Capacity (kg)", "Lift Height (mm)"])
    if not chart_df.empty:
        fig = px.scatter(
            chart_df,
            x="Capacity (kg)",
            y="Lift Height (mm)",
            color="Competitor",
            symbol="Battery / Power",
            hover_data=["Model", "Category"],
            title="Public Capacity vs. Lift Height Positioning",
        )
        st.plotly_chart(fig, width="stretch")
