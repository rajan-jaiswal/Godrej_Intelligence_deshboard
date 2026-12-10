"""Pure data loading and transformation helpers for the Streamlit dashboard.

Kept free of Streamlit widget calls where possible so business logic can be
unit-tested directly with pytest.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pandas as pd

from src.ai.gemini_client import GeminiClient
from src.db.supabase_client import SupabaseRepo

CONFIG_COMPETITORS_PATH = Path("config/competitors.json")
CONFIG_KEYWORDS_PATH = Path("config/keywords_india_mhe.csv")


def _load_local_seed_competitors() -> list[dict[str, Any]]:
    if not CONFIG_COMPETITORS_PATH.exists():
        return []
    data = json.loads(CONFIG_COMPETITORS_PATH.read_text(encoding="utf-8"))
    rows: list[dict[str, Any]] = []
    for idx, comp in enumerate(data.get("competitors", [])):
        rows.append(
            {
                "id": f"seed-{idx}",
                "name": comp["name"],
                "tier": comp["tier"],
                "domain": comp["domain"],
                "urls_json": comp.get("urls_json", {}),
                "active": comp.get("active", True),
            }
        )
    return rows


def _load_local_seed_keywords() -> list[dict[str, Any]]:
    if not CONFIG_KEYWORDS_PATH.exists():
        return []
    with CONFIG_KEYWORDS_PATH.open("r", encoding="utf-8") as fh:
        return [
            {
                "id": f"kw-{idx}",
                "keyword": r["keyword"],
                "bucket": r["bucket"],
                "priority": int(r["priority"]),
                "active": r.get("active", "true").lower() == "true",
            }
            for idx, r in enumerate(csv.DictReader(fh))
        ]


def load_dashboard_bundle(repo: SupabaseRepo | None) -> dict[str, Any]:
    """Load all tables needed across the 5 tabs, falling back cleanly if unconfigured."""
    seed_fallback = {
        "connected": False,
        "connection_error": None,
        "competitors": _load_local_seed_competitors(),
        "snapshots": [],
        "products": [],
        "news": [],
        "serp_keywords": _load_local_seed_keywords(),
        "serp_rankings": [],
        "battle_cards": [],
    }
    if repo is None:
        return seed_fallback

    try:
        return {
            "connected": True,
            "connection_error": None,
            "competitors": repo.get_active_competitors(),
            "snapshots": repo.get_recent_snapshots(days=30, changed_only=False),
            "products": repo.get_products(),
            "news": repo.get_recent_news(days=30),
            "serp_keywords": repo.get_serp_keywords(active_only=True),
            "serp_rankings": repo.get_recent_serp_rankings(days=90),
            "battle_cards": repo.get_battle_cards(),
            "table_counts": get_live_table_counts(repo),
        }
    except Exception as exc:
        seed_fallback["connection_error"] = str(exc)
        seed_fallback["table_counts"] = {}
        return seed_fallback


def get_live_table_counts(repo: SupabaseRepo | None) -> dict[str, int]:
    """Fetch exact live row counts across all 8 Supabase tables."""
    tables = (
        "competitors",
        "crawl_snapshots",
        "products",
        "brochure_chunks",
        "news_events",
        "serp_keywords",
        "serp_rankings",
        "battle_cards",
    )
    if repo is None:
        return {t: 0 for t in tables}

    counts: dict[str, int] = {}
    for tbl in tables:
        try:
            res = repo.client.table(tbl).select("id", count="exact").limit(1).execute()
            counts[tbl] = int(res.count or 0)
        except Exception:
            counts[tbl] = 0
    return counts


def filter_radar_items(
    items: list[dict[str, Any]],
    competitors: list[dict[str, Any]],
    selected_tiers: list[int],
    selected_competitor_ids: list[str],
    include_market_news: bool = True,
) -> list[dict[str, Any]]:
    """Filter snapshot changes or news items by tier and competitor selection."""
    comp_by_id = {c["id"]: c for c in competitors}
    filtered: list[dict[str, Any]] = []
    for item in items:
        cid = item.get("competitor_id")
        if cid is None:
            if include_market_news:
                filtered.append(item)
            continue
        comp = comp_by_id.get(cid)
        if not comp:
            continue
        if selected_tiers and int(comp.get("tier", 9)) not in selected_tiers:
            continue
        if selected_competitor_ids and cid not in selected_competitor_ids:
            continue
        filtered.append(item)
    return filtered


def build_spec_matrix_df(
    products: list[dict[str, Any]],
    competitors: list[dict[str, Any]],
    selected_competitor_ids: list[str] | None = None,
    category_filter: str = "All",
    battery_filter: str = "All",
    capacity_range: tuple[float, float] | None = None,
    lift_range: tuple[float, float] | None = None,
) -> pd.DataFrame:
    """Build filtered Product Spec Matrix DataFrame anchored with Godrej MHE first."""
    comp_map = {c["id"]: c for c in competitors}
    rows: list[dict[str, Any]] = []
    for p in products:
        cid = p.get("competitor_id")
        comp = comp_map.get(cid, {})
        tier = int(comp.get("tier", 9))
        if selected_competitor_ids and cid not in selected_competitor_ids and tier != 0:
            continue

        cap = p.get("capacity_kg")
        lift = p.get("lift_height_mm")
        cat = p.get("category") or "General MHE"
        batt = p.get("battery_type") or "Not Specified"

        if category_filter != "All" and cat != category_filter:
            continue
        if battery_filter != "All" and batt != battery_filter:
            continue
        if capacity_filter_fails(cap, capacity_range):
            continue
        if capacity_filter_fails(lift, lift_range):
            continue

        rows.append(
            {
                "Tier": "Godrej (Baseline)" if tier == 0 else f"Tier {tier}",
                "_tier_sort": tier,
                "Competitor": comp.get("name", "Unknown"),
                "Model": p.get("model_name", ""),
                "Category": cat,
                "Capacity (kg)": float(cap) if cap is not None else None,
                "Lift Height (mm)": float(lift) if lift is not None else None,
                "Battery / Power": batt,
                "Safety Features": ", ".join(p.get("safety_features") or []) or "-",
                "Automation": ", ".join(p.get("automation_features") or []) or "-",
                "Source URL": p.get("source_url", ""),
            }
        )

    if not rows:
        return pd.DataFrame(
            columns=[
                "Tier",
                "Competitor",
                "Model",
                "Category",
                "Capacity (kg)",
                "Lift Height (mm)",
                "Battery / Power",
                "Safety Features",
                "Automation",
                "Source URL",
            ]
        )

    df = pd.DataFrame(rows).sort_values(
        by=["_tier_sort", "Competitor", "Model"], ascending=[True, True, True]
    )
    return df.drop(columns=["_tier_sort"]).reset_index(drop=True)


def capacity_filter_fails(
    value: Any,
    bounds: tuple[float, float] | None,
) -> bool:
    if bounds is None or value is None:
        return False
    num = float(value)
    return num < bounds[0] or num > bounds[1]


def _match_tracked_domain(domain: str, tracked_domains: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    clean = (domain or "").lower().removeprefix("www.")
    for tracked_dom, comp in tracked_domains.items():
        if clean == tracked_dom or clean.endswith(f".{tracked_dom}"):
            return comp
    return None


def compute_serp_visibility(
    serp_rankings: list[dict[str, Any]],
    serp_keywords: list[dict[str, Any]],
    competitors: list[dict[str, Any]],
) -> dict[str, pd.DataFrame]:
    """Compute Domain Share-of-Voice, keyword ranking matrix, and content gaps."""
    empty = {
        "sov_df": pd.DataFrame(
            columns=["Competitor", "Domain", "Tier", "Top 3", "Top 10", "Avg Pos", "Visibility Score"]
        ),
        "rankings_df": pd.DataFrame(
            columns=["Keyword", "Bucket", "Priority", "Position", "Domain", "Competitor", "URL", "Title"]
        ),
        "gaps_df": pd.DataFrame(
            columns=["Keyword", "Bucket", "Godrej Pos", "Top Competitor", "Competitor Pos", "Competitor URL"]
        ),
    }
    if not serp_rankings or not serp_keywords:
        return empty

    latest_ts = max((r.get("checked_at") or "") for r in serp_rankings)
    latest_rows = [r for r in serp_rankings if (r.get("checked_at") or "") == latest_ts]

    kw_map = {k["id"]: k for k in serp_keywords}
    tracked_domains = {
        (c.get("domain") or "").lower().removeprefix("www."): c
        for c in competitors
        if c.get("domain")
    }
    godrej_comp = next((c for c in competitors if int(c.get("tier", 9)) == 0), None)
    godrej_domain = (
        (godrej_comp.get("domain") or "").lower().removeprefix("www.") if godrej_comp else ""
    )

    ranking_records: list[dict[str, Any]] = []
    for row in latest_rows:
        kw = kw_map.get(row.get("keyword_id"))
        if not kw:
            continue
        dom = (row.get("domain") or "").lower().removeprefix("www.")
        comp = _match_tracked_domain(dom, tracked_domains)
        ranking_records.append(
            {
                "keyword_id": kw["id"],
                "Keyword": kw["keyword"],
                "Bucket": kw["bucket"],
                "Priority": int(kw.get("priority", 1)),
                "Position": int(row["position"]),
                "Domain": dom,
                "Competitor": comp["name"] if comp else "Other / Directory",
                "Tier": int(comp["tier"]) if comp else 99,
                "URL": row.get("url", ""),
                "Title": row.get("title", ""),
            }
        )

    if not ranking_records:
        return empty

    rankings_df = pd.DataFrame(ranking_records).sort_values(["Keyword", "Position"])

    # Domain Share-of-Voice (tracked domains + top organic domains)
    total_tracked_keywords = max(1, rankings_df["keyword_id"].nunique())
    sov_rows: list[dict[str, Any]] = []
    for dom, grp in rankings_df.groupby("Domain"):
        comp = _match_tracked_domain(dom, tracked_domains)
        best_per_kw = grp.groupby("keyword_id")["Position"].min()
        top3 = int((best_per_kw <= 3).sum())
        top10 = int((best_per_kw <= 10).sum())
        avg_pos = round(float(best_per_kw.mean()), 1)
        # Weighted score: rank #1 = 20 pts .. rank #20 = 1 pt, normalized out of 100
        raw_points = float(sum(max(0, 21 - int(p)) for p in best_per_kw))
        vis_score = round((raw_points / (total_tracked_keywords * 20.0)) * 100.0, 1)
        sov_rows.append(
            {
                "Competitor": comp["name"] if comp else dom,
                "Domain": dom,
                "Tier": "Godrej" if comp and comp["tier"] == 0 else (f"Tier {comp['tier']}" if comp else "Other"),
                "Top 3": top3,
                "Top 10": top10,
                "Avg Pos": avg_pos,
                "Visibility Score": vis_score,
            }
        )

    sov_df = (
        pd.DataFrame(sov_rows)
        .sort_values(["Visibility Score", "Top 10", "Top 3"], ascending=[False, False, False])
        .reset_index(drop=True)
    )

    # Content-Gap Opportunities: keywords where Tier 1/2 competitor ranks <=10 and Godrej >10 or absent
    gap_rows: list[dict[str, Any]] = []
    for kw_id, grp in rankings_df.groupby("keyword_id"):
        g_hits = grp[grp["Domain"].apply(lambda d: bool(godrej_domain and (d == godrej_domain or d.endswith(f".{godrej_domain}"))))]
        godrej_pos = int(g_hits["Position"].min()) if not g_hits.empty else None
        if godrej_pos is not None and godrej_pos <= 10:
            continue

        comp_top10 = grp[(grp["Tier"].isin([1, 2])) & (grp["Position"] <= 10)].sort_values("Position")
        if comp_top10.empty:
            continue
        top_row = comp_top10.iloc[0]
        gap_rows.append(
            {
                "Keyword": top_row["Keyword"],
                "Bucket": top_row["Bucket"],
                "Godrej Pos": str(godrej_pos) if godrej_pos is not None else "Not in Top 20",
                "Top Competitor": top_row["Competitor"],
                "Competitor Pos": int(top_row["Position"]),
                "Competitor URL": top_row["URL"],
            }
        )

    gaps_df = (
        pd.DataFrame(gap_rows).sort_values("Competitor Pos").reset_index(drop=True)
        if gap_rows
        else empty["gaps_df"]
    )

    return {
        "sov_df": sov_df,
        "rankings_df": rankings_df.drop(columns=["keyword_id", "Tier"]).reset_index(drop=True),
        "gaps_df": gaps_df,
    }


def answer_brochure_question(
    question: str,
    competitor_id: str | None,
    repo: SupabaseRepo,
    ai_client: GeminiClient,
    match_count: int = 6,
) -> tuple[str, list[dict[str, Any]]]:
    """Run pgvector Brochure RAG: embed query -> match_brochure_chunks -> gemini-3.8-flash."""
    clean_q = (question or "").strip()
    if not clean_q:
        return "Please enter a technical or specification question.", []

    query_vecs = ai_client.embed_texts([clean_q], task_type="RETRIEVAL_QUERY")
    chunks = repo.match_brochure_chunks(
        query_embedding=query_vecs[0],
        match_count=match_count,
        filter_competitor_id=competitor_id,
    )
    if not chunks:
        return (
            "No matching brochure chunks were found in Supabase yet. "
            "Run the brochure crawler (`crawl_sites.py`) after seeding PDF URLs.",
            [],
        )

    context_blocks = "\n\n".join(
        f"[{idx + 1}] Competitor: {c.get('competitor_name', 'Unknown')} | "
        f"Source: {c.get('source_url', '')} | Similarity: {round(float(c.get('similarity', 0)), 3)}\n"
        f"{c.get('chunk_text', '')}"
        for idx, c in enumerate(chunks)
    )
    prompt = (
        "Answer the user's question about Material Handling Equipment (MHE) using ONLY "
        "the brochure excerpts below. Cite sources inline using [1], [2], etc. "
        "If the answer is not in the excerpts, explicitly state that it is not specified "
        "in the indexed public brochures.\n\n"
        f"QUESTION: {clean_q}\n\n"
        f"BROCHURE EXCERPTS:\n{context_blocks}"
    )
    answer = ai_client.generate_strategic_text(prompt)
    return answer, chunks
