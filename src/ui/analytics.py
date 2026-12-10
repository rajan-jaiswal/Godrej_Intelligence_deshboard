"""Dynamic analytics engine computing KPIs, rankings, proxies, and insights from Supabase.

All metrics are derived dynamically from live Supabase tables (`competitors`,
`crawl_snapshots`, `products`, `news_events`, `serp_keywords`, `serp_rankings`,
`battle_cards`). Where paid third-party tools (SimilarWeb, Semrush, Ahrefs,
LinkedIn API) or confidential Godrej bids are excluded by `AGENTS.md`, transparent
public-data proxies and badges are used.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd

CTR_WEIGHTS = {
    1: 28.0,
    2: 15.0,
    3: 11.0,
    4: 8.0,
    5: 6.0,
    6: 4.5,
    7: 3.5,
    8: 3.0,
    9: 2.5,
    10: 2.0,
}

HIRING_TERMS = (
    "hire",
    "hiring",
    "recruit",
    "talent",
    "workforce",
    "engineer",
    "ceo",
    "md",
    "managing director",
    "head of",
    "appointed",
    "leadership",
    "plant",
    "factory",
    "manufacturing",
    "facility",
    "service center",
    "branch",
    "dealer",
    "expansion",
)

POSITIVE_TERMS = ("launch", "expand", "growth", "win", "award", "partner", "invest", "new", "record", "boost")
NEGATIVE_TERMS = ("recall", "delay", "strike", "decline", "loss", "penalty", "dispute", "shortage", "shutdown")
TENDER_TERMS = ("tender", "gem", "psu", "railways", "defence", "concor", "fci", "procurement", "order win")


def _norm_domain(domain: str | None) -> str:
    return (domain or "").lower().removeprefix("www.").strip()


def _domain_matches(ranking_domain: str | None, target_domain: str | None) -> bool:
    r = _norm_domain(ranking_domain)
    t = _norm_domain(target_domain)
    return bool(r and t and (r == t or r.endswith(f".{t}")))


def _iso_days_ago(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def _ctr_proxy_for_pos(pos: int) -> float:
    if pos <= 10:
        return CTR_WEIGHTS.get(pos, 2.0)
    if pos <= 20:
        return 1.0
    return 0.2


def compute_competitor_scoreboard(bundle: dict[str, Any]) -> pd.DataFrame:
    """Compute dynamic composite rankings across Godrej MHE and all 15 competitors."""
    competitors = bundle.get("competitors", [])
    snapshots = bundle.get("snapshots", [])
    products = bundle.get("products", [])
    news = bundle.get("news", [])
    serp_rankings = bundle.get("serp_rankings", [])

    timestamps = sorted({r.get("checked_at", "") for r in serp_rankings if r.get("checked_at")}, reverse=True)
    latest_ts = timestamps[0] if timestamps else None
    prev_ts = timestamps[1] if len(timestamps) > 1 else None

    latest_serp = [r for r in serp_rankings if r.get("checked_at") == latest_ts] if latest_ts else []
    prev_serp = [r for r in serp_rankings if r.get("checked_at") == prev_ts] if prev_ts else []
    total_kw_latest = max(1, len({r.get("keyword_id") for r in latest_serp}))
    total_kw_prev = max(1, len({r.get("keyword_id") for r in prev_serp}))

    week_cutoff = _iso_days_ago(7)

    rows: list[dict[str, Any]] = []
    for comp in competitors:
        cid = comp["id"]
        tier = int(comp.get("tier", 3))
        dom = _norm_domain(comp.get("domain"))

        # SERP Visibility (Latest vs Previous)
        comp_latest = [r for r in latest_serp if _domain_matches(r.get("domain"), dom)]
        best_latest: dict[str, int] = {}
        for r in comp_latest:
            kid = str(r.get("keyword_id"))
            pos = int(r.get("position", 99))
            if kid not in best_latest or pos < best_latest[kid]:
                best_latest[kid] = pos

        vis_raw = sum(max(0, 21 - p) for p in best_latest.values())
        vis_score = round(min(100.0, (vis_raw / (total_kw_latest * 20.0)) * 100.0 * 4.0), 1)
        top10_count = sum(1 for p in best_latest.values() if p <= 10)
        traffic_proxy = int(round(sum(_ctr_proxy_for_pos(p) * 45.0 for p in best_latest.values())))

        comp_prev = [r for r in prev_serp if _domain_matches(r.get("domain"), dom)]
        best_prev: dict[str, int] = {}
        for r in comp_prev:
            kid = str(r.get("keyword_id"))
            pos = int(r.get("position", 99))
            if kid not in best_prev or pos < best_prev[kid]:
                best_prev[kid] = pos
        prev_vis = (
            round(min(100.0, (sum(max(0, 21 - p) for p in best_prev.values()) / (total_kw_prev * 20.0)) * 100.0 * 4.0), 1)
            if prev_serp
            else vis_score
        )

        # Products & Innovation
        comp_prods = [p for p in products if p.get("competitor_id") == cid]
        li_ion_count = sum(1 for p in comp_prods if "lithium" in str(p.get("battery_type") or "").lower())
        auto_count = sum(1 for p in comp_prods if p.get("automation_features"))
        prod_score = min(100.0, len(comp_prods) * 10.0 + li_ion_count * 6.0 + auto_count * 8.0)

        # Site Changes & News Momentum
        comp_changes = [s for s in snapshots if s.get("competitor_id") == cid and s.get("detected_change")]
        weekly_changes = sum(1 for s in comp_changes if (s.get("crawled_at") or "") >= week_cutoff)
        comp_news = [n for n in news if n.get("competitor_id") == cid]
        weekly_news = sum(1 for n in comp_news if (n.get("created_at") or "") >= week_cutoff)

        hiring_hits = sum(
            1
            for n in comp_news
            if any(t in f"{n.get('title', '')} {n.get('ai_summary', '')}".lower() for t in HIRING_TERMS)
        )
        hiring_score = round(min(100.0, hiring_hits * 22.0 + (12.0 if weekly_news > 0 else 0.0)), 1)

        news_score = min(100.0, len(comp_news) * 14.0 + weekly_changes * 12.0)
        growth_score = round(
            min(100.0, 0.45 * news_score + 0.35 * prod_score + 0.20 * max(0.0, vis_score - prev_vis + 20.0)),
            1,
        )

        tier_weight = {0: 35.0, 1: 35.0, 2: 22.0, 3: 12.0}.get(tier, 10.0)
        market_influence = round(min(100.0, tier_weight + 0.35 * vis_score + 0.20 * prod_score + 0.15 * news_score), 1)

        # Threat Score is for competitors vs Godrej (Tier 0 baseline has 0 self-threat)
        threat_score = (
            0.0
            if tier == 0
            else round(min(100.0, tier_weight * 1.1 + 0.30 * vis_score + 0.25 * growth_score), 1)
        )
        # Opportunity Score: high where competitor has weaker SERP or fewer modern products
        opportunity_score = (
            0.0
            if tier == 0
            else round(max(10.0, min(100.0, 75.0 - 0.35 * vis_score - 0.20 * prod_score + (10.0 if tier == 1 else 0.0))), 1)
        )

        composite_score = round(
            0.35 * market_influence + 0.30 * vis_score + 0.20 * growth_score + 0.15 * prod_score,
            1,
        )

        rows.append(
            {
                "competitor_id": cid,
                "Competitor": comp["name"],
                "Tier": "Godrej (Baseline)" if tier == 0 else f"Tier {tier}",
                "_tier_num": tier,
                "Domain": dom,
                "Composite Score": composite_score,
                "Market Influence": market_influence,
                "Visibility Score": vis_score,
                "Growth Score": growth_score,
                "Hiring Signal": hiring_score,
                "Threat Score": threat_score,
                "Opportunity Score": opportunity_score,
                "SERP Top 10": top10_count,
                "Traffic Proxy": traffic_proxy,
                "Products Tracked": len(comp_prods),
                "News (30d)": len(comp_news),
                "Weekly Activity": weekly_changes + weekly_news,
                "_prev_proxy_score": round(0.35 * tier_weight + 0.45 * prev_vis + 0.20 * prod_score, 1),
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df

    df = df.sort_values(["Composite Score", "Visibility Score"], ascending=[False, False]).reset_index(drop=True)
    df["Overall Rank"] = df.index + 1

    if prev_ts:
        prev_order = df.sort_values("_prev_proxy_score", ascending=False).reset_index(drop=True)
        prev_rank_map = {cid: idx + 1 for idx, cid in enumerate(prev_order["competitor_id"])}
        movements: list[str] = []
        for _, r in df.iterrows():
            delta = prev_rank_map.get(r["competitor_id"], int(r["Overall Rank"])) - int(r["Overall Rank"])
            if delta > 0:
                movements.append(f"↑ +{delta}")
            elif delta < 0:
                movements.append(f"↓ {delta}")
            else:
                movements.append("→ 0")
        df["Rank Movement"] = movements
    else:
        df["Rank Movement"] = "→ Baseline"

    return df.drop(columns=["_prev_proxy_score"])


def compute_dashboard_kpis(bundle: dict[str, Any], scoreboard_df: pd.DataFrame) -> dict[str, Any]:
    """Compute the 10 executive Home KPIs dynamically from Supabase data."""
    competitors = bundle.get("competitors", [])
    snapshots = bundle.get("snapshots", [])
    products = bundle.get("products", [])
    news = bundle.get("news", [])
    serp_rankings = bundle.get("serp_rankings", [])

    week_cutoff = _iso_days_ago(7)
    weekly_changes = sum(1 for s in snapshots if s.get("detected_change") and (s.get("crawled_at") or "") >= week_cutoff)
    weekly_news = sum(1 for n in news if (n.get("created_at") or "") >= week_cutoff)
    launch_news = sum(1 for n in news if "launch" in str(n.get("category") or "").lower())
    launch_snaps = sum(1 for s in snapshots if (s.get("summary_json") or {}).get("is_product_launch"))

    godrej_row = scoreboard_df[scoreboard_df["_tier_num"] == 0] if not scoreboard_df.empty else pd.DataFrame()
    comp_rows = scoreboard_df[scoreboard_df["_tier_num"] > 0] if not scoreboard_df.empty else pd.DataFrame()

    godrej_vis = float(godrej_row["Visibility Score"].iloc[0]) if not godrej_row.empty else 0.0
    godrej_comp_score = float(godrej_row["Composite Score"].iloc[0]) if not godrej_row.empty else 0.0
    hiring_avg = round(float(comp_rows["Hiring Signal"].mean()), 1) if not comp_rows.empty else 0.0
    opp_score = round(float(comp_rows["Opportunity Score"].mean()), 1) if not comp_rows.empty else 0.0
    threat_score = round(float(comp_rows["Threat Score"].max()), 1) if not comp_rows.empty else 0.0

    # Traffic Proxy Growth across SERP checkpoints
    timestamps = sorted({r.get("checked_at", "") for r in serp_rankings if r.get("checked_at")}, reverse=True)
    traffic_growth_label = "Baseline (1 run)"
    if len(timestamps) >= 2 and not godrej_row.empty:
        g_dom = _norm_domain(godrej_row["Domain"].iloc[0])
        latest_pts = sum(
            _ctr_proxy_for_pos(int(r["position"]))
            for r in serp_rankings
            if r.get("checked_at") == timestamps[0] and _domain_matches(r.get("domain"), g_dom)
        )
        prev_pts = sum(
            _ctr_proxy_for_pos(int(r["position"]))
            for r in serp_rankings
            if r.get("checked_at") == timestamps[1] and _domain_matches(r.get("domain"), g_dom)
        )
        if prev_pts > 0:
            pct = round(((latest_pts - prev_pts) / prev_pts) * 100.0, 1)
            traffic_growth_label = f"{'+' if pct >= 0 else ''}{pct}% (SERP Proxy)"

    # News Sentiment
    news_df = enrich_news_intelligence(news, competitors)
    if news_df.empty:
        sentiment_label = "Neutral (No news yet)"
    else:
        pos_c = int((news_df["Sentiment"] == "Positive").sum())
        neg_c = int((news_df["Sentiment"] == "Negative").sum())
        if pos_c > neg_c:
            sentiment_label = f"Active / Expansion ({pos_c}+ / {neg_c}-)"
        elif neg_c > pos_c:
            sentiment_label = f"Cautious ({pos_c}+ / {neg_c}-)"
        else:
            sentiment_label = f"Balanced ({pos_c}+ / {neg_c}-)"

    return {
        "total_competitors": sum(1 for c in competitors if int(c.get("tier", 9)) > 0),
        "weekly_activities": weekly_changes + weekly_news,
        "new_product_launches": launch_news + launch_snaps + len(products),
        "seo_visibility_score": godrej_vis,
        "traffic_growth_label": traffic_growth_label,
        "hiring_growth_score": hiring_avg,
        "opportunity_score": opp_score,
        "threat_score": threat_score,
        "market_sentiment": sentiment_label,
        "godrej_competitive_score": godrej_comp_score,
    }


def categorize_monitoring_events(bundle: dict[str, Any]) -> dict[str, pd.DataFrame]:
    """Split monitored events into Products, Business Updates, and Content Updates."""
    comp_map = {c["id"]: c["name"] for c in bundle.get("competitors", [])}
    products_rows: list[dict[str, Any]] = []
    business_rows: list[dict[str, Any]] = []
    content_rows: list[dict[str, Any]] = []

    for p in bundle.get("products", []):
        products_rows.append(
            {
                "Date": str(p.get("updated_at", ""))[:10],
                "Competitor": comp_map.get(p.get("competitor_id"), "Competitor"),
                "Type": "Model / Spec Extracted",
                "Detail": f"{p.get('model_name')} ({p.get('category')}, {p.get('capacity_kg') or '-'} kg)",
                "URL": p.get("source_url", ""),
            }
        )

    for s in bundle.get("snapshots", []):
        url = s.get("url", "")
        summary = s.get("summary_json") or {}
        comp_name = comp_map.get(s.get("competitor_id"), "Competitor")
        date_str = str(s.get("crawled_at", ""))[:10]
        what = summary.get("what_changed") or "Captured page snapshot"

        if url.lower().endswith(".pdf") or summary.get("is_product_launch"):
            products_rows.append(
                {
                    "Date": date_str,
                    "Competitor": comp_name,
                    "Type": "New Brochure / Launch" if url.lower().endswith(".pdf") else "Product Update",
                    "Detail": what,
                    "URL": url,
                }
            )
        else:
            content_rows.append(
                {
                    "Date": date_str,
                    "Competitor": comp_name,
                    "Type": "Website / Content Update" if s.get("detected_change") else "Baseline Monitored Page",
                    "Detail": what,
                    "URL": url,
                }
            )

    for n in bundle.get("news", []):
        cat = str(n.get("category") or "General")
        row = {
            "Date": str(n.get("published_at") or n.get("created_at") or "")[:10],
            "Competitor": comp_map.get(n.get("competitor_id"), "India MHE Market"),
            "Type": cat,
            "Detail": f"{n.get('title', '')} — {n.get('ai_summary', '')}".strip(" —"),
            "URL": n.get("url", ""),
        }
        lower_text = f"{cat} {n.get('title', '')} {n.get('ai_summary', '')}".lower()
        if "launch" in lower_text or "model" in lower_text:
            products_rows.append(row)
        elif any(k in lower_text for k in ("partner", "acqui", "capex", "facility", "plant", "branch", "service", "deal")):
            business_rows.append(row)
        else:
            content_rows.append(row)

    return {
        "products": pd.DataFrame(products_rows),
        "business": pd.DataFrame(business_rows),
        "content": pd.DataFrame(content_rows),
    }


def compute_traffic_proxy(bundle: dict[str, Any], scoreboard_df: pd.DataFrame) -> dict[str, Any]:
    """Compute SERP-derived organic traffic proxy, channel intent mix, and trends."""
    serp_rankings = bundle.get("serp_rankings", [])
    serp_keywords = bundle.get("serp_keywords", [])
    competitors = bundle.get("competitors", [])

    if not serp_rankings or not serp_keywords:
        return {
            "domain_df": pd.DataFrame(),
            "trend_df": pd.DataFrame(),
            "bucket_mix_df": pd.DataFrame(),
        }

    kw_map = {k["id"]: k for k in serp_keywords}
    tracked = {_norm_domain(c.get("domain")): c for c in competitors if c.get("domain")}

    # Trend across all SERP timestamps
    trend_records: list[dict[str, Any]] = []
    for r in serp_rankings:
        dom = _norm_domain(r.get("domain"))
        comp = next((c for d, c in tracked.items() if dom == d or dom.endswith(f".{d}")), None)
        if not comp:
            continue
        kw = kw_map.get(r.get("keyword_id"))
        if not kw:
            continue
        trend_records.append(
            {
                "Date": str(r.get("checked_at", ""))[:10],
                "Competitor": comp["name"],
                "Domain": dom,
                "Bucket": kw["bucket"],
                "Est Visits Proxy": round(_ctr_proxy_for_pos(int(r.get("position", 20))) * 45.0, 1),
            }
        )

    trend_raw = pd.DataFrame(trend_records)
    if trend_raw.empty:
        return {"domain_df": pd.DataFrame(), "trend_df": pd.DataFrame(), "bucket_mix_df": pd.DataFrame()}

    trend_df = trend_raw.groupby(["Date", "Competitor"], as_index=False)["Est Visits Proxy"].sum()
    bucket_mix_df = trend_raw.groupby("Bucket", as_index=False)["Est Visits Proxy"].sum().sort_values(
        "Est Visits Proxy", ascending=False
    )

    domain_df = (
        scoreboard_df[scoreboard_df["Traffic Proxy"] > 0][
            ["Competitor", "Domain", "Tier", "Traffic Proxy", "SERP Top 10", "Visibility Score"]
        ]
        .sort_values("Traffic Proxy", ascending=False)
        .reset_index(drop=True)
    )
    return {"domain_df": domain_df, "trend_df": trend_df, "bucket_mix_df": bucket_mix_df}


def compute_seo_intelligence(bundle: dict[str, Any]) -> dict[str, Any]:
    """Compute head-to-head Godrej vs Key Tier 1 SEO matchups and SERP trends."""
    serp_rankings = bundle.get("serp_rankings", [])
    serp_keywords = bundle.get("serp_keywords", [])
    competitors = bundle.get("competitors", [])

    if not serp_rankings or not serp_keywords:
        return {"matchups": {}, "trend_df": pd.DataFrame()}

    kw_map = {k["id"]: k for k in serp_keywords}
    latest_ts = max((r.get("checked_at") or "") for r in serp_rankings)
    latest_rows = [r for r in serp_rankings if r.get("checked_at") == latest_ts]

    godrej_comp = next((c for c in competitors if int(c.get("tier", 9)) == 0), None)
    godrej_dom = _norm_domain(godrej_comp.get("domain")) if godrej_comp else "godrejenterprises.com"

    # Best position per keyword for a domain
    def best_positions_for_domain(target_dom: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for r in latest_rows:
            if _domain_matches(r.get("domain"), target_dom):
                kid = str(r.get("keyword_id"))
                pos = int(r["position"])
                if kid not in out or pos < out[kid]:
                    out[kid] = pos
        return out

    godrej_pos = best_positions_for_domain(godrej_dom)
    targets = {
        "Godrej vs Toyota": "toyotamaterialhandlingindia.com",
        "Godrej vs Yale": "yale.com",
        "Godrej vs Jungheinrich": "jungheinrich.in",
        "Godrej vs Linde / KION": "lindemhe.com",
    }

    matchups: dict[str, pd.DataFrame] = {}
    for label, comp_dom in targets.items():
        comp_pos = best_positions_for_domain(comp_dom)
        # Also include kiongroup.com for Linde/KION
        if comp_dom == "lindemhe.com":
            for k, p in best_positions_for_domain("kiongroup.com").items():
                if k not in comp_pos or p < comp_pos[k]:
                    comp_pos[k] = p

        all_kids = sorted(set(godrej_pos.keys()) | set(comp_pos.keys()))
        m_rows: list[dict[str, Any]] = []
        for kid in all_kids:
            kw = kw_map.get(kid)
            if not kw:
                continue
            gp = godrej_pos.get(kid)
            cp = comp_pos.get(kid)
            if gp is not None and (cp is None or gp < cp):
                winner = "Godrej MHE"
            elif cp is not None and (gp is None or cp < gp):
                winner = label.replace("Godrej vs ", "")
            else:
                winner = "Tie"
            m_rows.append(
                {
                    "Keyword": kw["keyword"],
                    "Bucket": kw["bucket"],
                    "Godrej Pos": gp if gp is not None else "-",
                    "Competitor Pos": cp if cp is not None else "-",
                    "Leader": winner,
                }
            )
        matchups[label] = pd.DataFrame(m_rows)

    # Keyword count trend across timestamps
    trend_rows: list[dict[str, Any]] = []
    tracked_doms = {_norm_domain(c.get("domain")): c["name"] for c in competitors if c.get("domain")}
    for ts in sorted({r.get("checked_at", "") for r in serp_rankings if r.get("checked_at")}):
        sub = [r for r in serp_rankings if r.get("checked_at") == ts and int(r.get("position", 99)) <= 10]
        for dom, name in tracked_doms.items():
            cnt = len({r.get("keyword_id") for r in sub if _domain_matches(r.get("domain"), dom)})
            if cnt > 0:
                trend_rows.append({"Date": ts[:10], "Competitor": name, "Top 10 Keywords": cnt})

    return {"matchups": matchups, "trend_df": pd.DataFrame(trend_rows)}


def enrich_news_intelligence(news: list[dict[str, Any]], competitors: list[dict[str, Any]]) -> pd.DataFrame:
    """Enrich news_events dynamically with Sentiment, Impact Score, and Trending flag."""
    if not news:
        return pd.DataFrame(
            columns=["Date", "Competitor", "Category", "Title", "Source", "Sentiment", "Impact Score", "Summary", "URL"]
        )

    comp_map = {c["id"]: c["name"] for c in competitors}
    rows: list[dict[str, Any]] = []
    for idx, n in enumerate(news):
        text = f"{n.get('title', '')} {n.get('ai_summary', '')}".lower()
        pos_hits = sum(1 for t in POSITIVE_TERMS if t in text)
        neg_hits = sum(1 for t in NEGATIVE_TERMS if t in text)
        sentiment = "Positive" if pos_hits > neg_hits else ("Negative" if neg_hits > pos_hits else "Neutral")

        cat = n.get("category") or "General"
        base_impact = {"Product Launch": 8, "Facility/Capex": 9, "Partnership/Deal": 7, "Automation/Tech": 8}.get(cat, 5)
        impact = min(10, base_impact + (1 if n.get("competitor_id") else 0))

        rows.append(
            {
                "Date": str(n.get("published_at") or n.get("created_at") or "")[:10],
                "Competitor": comp_map.get(n.get("competitor_id"), "India MHE Market"),
                "Category": cat,
                "Title": n.get("title", ""),
                "Source": n.get("source_name", "Google News India"),
                "Sentiment": sentiment,
                "Impact Score": impact,
                "Trending": idx < 5 or impact >= 8,
                "Summary": n.get("ai_summary", ""),
                "URL": n.get("url", ""),
            }
        )
    return pd.DataFrame(rows)


def extract_hiring_signals(bundle: dict[str, Any]) -> pd.DataFrame:
    """Extract public hiring, leadership, and facility expansion signals (no LinkedIn scraping)."""
    comp_map = {c["id"]: c["name"] for c in bundle.get("competitors", [])}
    rows: list[dict[str, Any]] = []

    for n in bundle.get("news", []):
        blob = f"{n.get('title', '')} {n.get('ai_summary', '')}".lower()
        matched_terms = [t for t in HIRING_TERMS if t in blob]
        if not matched_terms:
            continue
        signal_type = (
            "Leadership Change"
            if any(k in blob for k in ("ceo", "md", "managing director", "appointed", "head of", "leadership"))
            else ("Facility / Network Expansion" if any(k in blob for k in ("plant", "factory", "facility", "branch", "service center")) else "Hiring / Workforce")
        )
        rows.append(
            {
                "Date": str(n.get("published_at") or n.get("created_at") or "")[:10],
                "Competitor": comp_map.get(n.get("competitor_id"), "India MHE Market"),
                "Signal Type": signal_type,
                "Headline": n.get("title", ""),
                "Matched Signals": ", ".join(matched_terms[:4]),
                "URL": n.get("url", ""),
            }
        )
    return pd.DataFrame(rows)


def compute_feature_gaps(
    products: list[dict[str, Any]],
    competitors: list[dict[str, Any]],
    target_comp_id: str,
) -> pd.DataFrame:
    """Build Godrej MHE vs Competitor capability/feature gap table."""
    godrej = next((c for c in competitors if int(c.get("tier", 9)) == 0), None)
    target = next((c for c in competitors if c["id"] == target_comp_id), None)
    if not target:
        return pd.DataFrame()

    def summarize_comp(cid: str | None) -> dict[str, Any]:
        if not cid:
            return {"Models": 0, "Max Capacity (kg)": 0, "Max Lift (mm)": 0, "Li-Ion Models": 0, "Safety Specs": 0, "Telematics": 0, "Automation": 0}
        sub = [p for p in products if p.get("competitor_id") == cid]
        caps = [float(p["capacity_kg"]) for p in sub if p.get("capacity_kg") is not None]
        lifts = [float(p["lift_height_mm"]) for p in sub if p.get("lift_height_mm") is not None]
        return {
            "Models": len(sub),
            "Max Capacity (kg)": int(max(caps)) if caps else 0,
            "Max Lift (mm)": int(max(lifts)) if lifts else 0,
            "Li-Ion Models": sum(1 for p in sub if "lithium" in str(p.get("battery_type") or "").lower()),
            "Safety Specs": sum(1 for p in sub if p.get("safety_features")),
            "Telematics": sum(1 for p in sub if p.get("telematics")),
            "Automation": sum(1 for p in sub if p.get("automation_features")),
        }

    g_stats = summarize_comp(godrej["id"] if godrej else None)
    t_stats = summarize_comp(target_comp_id)

    rows: list[dict[str, Any]] = []
    for metric in g_stats:
        gv = g_stats[metric]
        tv = t_stats[metric]
        status = "Godrej Ahead" if gv > tv else ("Competitor Ahead" if tv > gv else "Parity")
        rows.append(
            {
                "Capability": metric,
                "Godrej MHE": gv,
                target["name"]: tv,
                "Gap Status": status,
            }
        )
    return pd.DataFrame(rows)


def compute_opportunities_and_tenders(
    bundle: dict[str, Any],
    scoreboard_df: pd.DataFrame,
) -> dict[str, Any]:
    """Identify untapped industries, high-potential keywords, emerging tech, and public tenders."""
    serp_keywords = bundle.get("serp_keywords", [])
    serp_rankings = bundle.get("serp_rankings", [])
    competitors = bundle.get("competitors", [])
    products = bundle.get("products", [])
    news = bundle.get("news", [])

    comp_map = {c["id"]: c["name"] for c in competitors}
    kw_map = {k["id"]: k for k in serp_keywords}

    # Public Tender Visibility from `Tenders` bucket + tender-related news
    tender_kws = [k for k in serp_keywords if str(k.get("bucket", "")).lower() == "tenders"]
    tender_kw_ids = {k["id"] for k in tender_kws}
    tender_ranks: list[dict[str, Any]] = []
    for r in serp_rankings:
        if r.get("keyword_id") in tender_kw_ids and int(r.get("position", 99)) <= 10:
            kw = kw_map.get(r["keyword_id"], {})
            tender_ranks.append(
                {
                    "Keyword": kw.get("keyword", ""),
                    "Position": int(r["position"]),
                    "Domain": _norm_domain(r.get("domain")),
                    "Title": r.get("title", ""),
                    "URL": r.get("url", ""),
                }
            )

    tender_news = [
        {
            "Date": str(n.get("published_at") or n.get("created_at") or "")[:10],
            "Competitor": comp_map.get(n.get("competitor_id"), "India MHE Market"),
            "Headline": n.get("title", ""),
            "Summary": n.get("ai_summary", ""),
            "URL": n.get("url", ""),
        }
        for n in news
        if any(t in f"{n.get('title', '')} {n.get('ai_summary', '')}".lower() for t in TENDER_TERMS)
    ]

    # Untapped Industry keywords & emerging tech keywords
    industry_kws = [k for k in serp_keywords if k.get("bucket") == "Industry"]
    automation_kws = [k for k in serp_keywords if k.get("bucket") == "Automation"]

    emerging_products = [
        {
            "Competitor": comp_map.get(p.get("competitor_id"), "Competitor"),
            "Model": p.get("model_name"),
            "Category": p.get("category"),
            "Battery": p.get("battery_type") or "-",
            "Automation": ", ".join(p.get("automation_features") or []) or "-",
        }
        for p in products
        if "lithium" in str(p.get("battery_type") or "").lower() or p.get("automation_features")
    ]

    return {
        "industry_keywords_df": (
            pd.DataFrame(industry_kws) if industry_kws else pd.DataFrame(columns=["keyword", "priority"])
        ),
        "automation_keywords_df": (
            pd.DataFrame(automation_kws) if automation_kws else pd.DataFrame(columns=["keyword", "priority"])
        ),
        "emerging_products_df": pd.DataFrame(emerging_products),
        "tender_keywords_df": (
            pd.DataFrame(tender_kws) if tender_kws else pd.DataFrame(columns=["keyword", "priority"])
        ),
        "tender_serp_df": pd.DataFrame(tender_ranks),
        "tender_news_df": pd.DataFrame(tender_news),
        "top_opportunity_competitors": (
            scoreboard_df[scoreboard_df["_tier_num"] > 0]
            .sort_values("Opportunity Score", ascending=False)[["Competitor", "Tier", "Opportunity Score", "Visibility Score"]]
            .head(8)
            if not scoreboard_df.empty
            else pd.DataFrame()
        ),
    }


def build_executive_summary_payload(
    bundle: dict[str, Any],
    scoreboard_df: pd.DataFrame,
    kpis: dict[str, Any],
) -> dict[str, Any]:
    """Assemble weekly & monthly executive brief, threats, opportunities, and action items."""
    comp_rows = scoreboard_df[scoreboard_df["_tier_num"] > 0] if not scoreboard_df.empty else pd.DataFrame()
    top_threats = (
        comp_rows.sort_values("Threat Score", ascending=False)[["Competitor", "Threat Score", "Visibility Score"]]
        .head(5)
        .to_dict("records")
        if not comp_rows.empty
        else []
    )
    top_opportunities = (
        comp_rows.sort_values("Opportunity Score", ascending=False)[["Competitor", "Opportunity Score", "SERP Top 10"]]
        .head(5)
        .to_dict("records")
        if not comp_rows.empty
        else []
    )

    news_df = enrich_news_intelligence(bundle.get("news", []), bundle.get("competitors", []))
    recent_news = news_df.head(6).to_dict("records") if not news_df.empty else []

    actions = [
        "Prioritize SEO landing pages for Industry & Problem-Based buckets where Tier 1/2 competitors rank Top 10 and Godrej MHE is outside Top 10.",
        "Equip regional sales engineers with Tier 1 Public-Data Battle Cards and append offline regional dealer pricing before customer bids.",
        "Highlight Godrej MHE nationwide parts/AMC network and Lithium-Ion portfolio against imported lead-time competitors.",
        "Monitor monthly SerpApi priority=1 shifts across GeM/PSU Tenders and AGV/AMR Automation queries.",
    ]

    sections = [
        (
            "Executive KPIs",
            [
                f"Competitors Monitored: {kpis['total_competitors']}",
                f"Weekly Detected Activities: {kpis['weekly_activities']}",
                f"Godrej Competitive Score: {kpis['godrej_competitive_score']}/100",
                f"Godrej SEO Visibility Score: {kpis['seo_visibility_score']}/100",
                f"Market Sentiment: {kpis['market_sentiment']}",
            ],
        ),
        (
            "Top Threats (Tier 1-3)",
            [
                f"{t['Competitor']} — Threat Score {t['Threat Score']}/100 (Visibility {t['Visibility Score']})"
                for t in top_threats
            ],
        ),
        (
            "Top Opportunities",
            [
                f"{o['Competitor']} — Opportunity Score {o['Opportunity Score']}/100 (Top 10 SERP: {o['SERP Top 10']})"
                for o in top_opportunities
            ],
        ),
        (
            "Recent India News Highlights",
            [f"[{n['Category']}] {n['Title']} ({n['Sentiment']}, Impact {n['Impact Score']}/10)" for n in recent_news],
        ),
        ("Recommended Weekly Actions", actions),
    ]

    return {
        "top_threats": top_threats,
        "top_opportunities": top_opportunities,
        "recent_news": recent_news,
        "actions": actions,
        "sections": sections,
    }


def compute_market_activity_series(bundle: dict[str, Any]) -> pd.DataFrame:
    """Compute daily activity counts across News, Tenders, Hiring, and Website Changes."""
    records: list[dict[str, Any]] = []
    for s in bundle.get("snapshots", []):
        d = str(s.get("crawled_at", ""))[:10]
        if d:
            records.append({"Date": d, "Channel": "Website Changes"})

    for n in bundle.get("news", []):
        d = str(n.get("published_at") or n.get("created_at") or "")[:10]
        if not d:
            continue
        blob = f"{n.get('title', '')} {n.get('ai_summary', '')} {n.get('category', '')}".lower()
        if any(t in blob for t in TENDER_TERMS):
            ch = "Tenders"
        elif any(t in blob for t in HIRING_TERMS):
            ch = "Hiring"
        else:
            ch = "News"
        records.append({"Date": d, "Channel": ch})

    if not records:
        return pd.DataFrame(columns=["Date", "Channel", "Count"])

    df = pd.DataFrame(records)
    return df.groupby(["Date", "Channel"], as_index=False).size().rename(columns={"size": "Count"}).sort_values("Date")


def compute_ranking_distribution(bundle: dict[str, Any]) -> pd.DataFrame:
    """Compute Godrej MHE ranking bucket distribution (Top 3, 4-10, 11-20, Unranked)."""
    serp_keywords = bundle.get("serp_keywords", [])
    serp_rankings = bundle.get("serp_rankings", [])
    competitors = bundle.get("competitors", [])

    if not serp_keywords or not serp_rankings:
        return pd.DataFrame(columns=["Band", "Keywords"])

    godrej_comp = next((c for c in competitors if int(c.get("tier", 9)) == 0), None)
    godrej_dom = _norm_domain(godrej_comp.get("domain")) if godrej_comp else "godrejenterprises.com"

    latest_ts = max((r.get("checked_at") or "") for r in serp_rankings)
    latest_rows = [r for r in serp_rankings if r.get("checked_at") == latest_ts]

    best_pos: dict[str, int] = {}
    for r in latest_rows:
        if _domain_matches(r.get("domain"), godrej_dom):
            kid = str(r.get("keyword_id"))
            pos = int(r["position"])
            if kid not in best_pos or pos < best_pos[kid]:
                best_pos[kid] = pos

    counts = {"Top 3": 0, "4-10": 0, "11-20": 0, "Unranked (>20)": 0}
    checked_kw_ids = {str(r.get("keyword_id")) for r in latest_rows}
    for kid in checked_kw_ids:
        pos = best_pos.get(kid)
        if pos is None:
            counts["Unranked (>20)"] += 1
        elif pos <= 3:
            counts["Top 3"] += 1
        elif pos <= 10:
            counts["4-10"] += 1
        else:
            counts["11-20"] += 1

    return pd.DataFrame([{"Band": k, "Keywords": v} for k, v in counts.items()])


def compute_hiring_heatmap(bundle: dict[str, Any]) -> pd.DataFrame:
    """Compute Competitor x Month public hiring & expansion activity counts."""
    hiring_df = extract_hiring_signals(bundle)
    if hiring_df.empty:
        return pd.DataFrame(columns=["Competitor", "Month", "Signals"])

    hiring_df = hiring_df.copy()
    hiring_df["Month"] = hiring_df["Date"].str.slice(0, 7)
    return (
        hiring_df.groupby(["Competitor", "Month"], as_index=False)
        .size()
        .rename(columns={"size": "Signals"})
    )


def compute_opportunities_list(
    bundle: dict[str, Any],
    scoreboard_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build scored Opportunity Center table from SERP gaps and emerging MHE buckets."""
    from src.ui.data_helpers import compute_serp_visibility

    serp_data = compute_serp_visibility(
        bundle.get("serp_rankings", []),
        bundle.get("serp_keywords", []),
        bundle.get("competitors", []),
    )
    gaps_df = serp_data["gaps_df"]
    rows: list[dict[str, Any]] = []

    if not gaps_df.empty:
        for _, g in gaps_df.head(15).iterrows():
            comp_pos = int(g["Competitor Pos"])
            score = min(98, max(55, 100 - comp_pos * 3))
            status = "High" if score >= 85 else ("Qualified" if score >= 70 else "New")
            rows.append(
                {
                    "Opportunity": f"Target SERP gap: '{g['Keyword']}'",
                    "Segment": g["Bucket"],
                    "Score": score,
                    "Competing Leader": g["Top Competitor"],
                    "Godrej Rank": g["Godrej Pos"],
                    "Status": status,
                }
            )

    # Add industry/automation keyword priorities if SERP gaps are sparse
    if len(rows) < 6:
        for kw in bundle.get("serp_keywords", []):
            if kw.get("bucket") in ("Industry", "Automation", "Tenders") and int(kw.get("priority", 2)) == 1:
                rows.append(
                    {
                        "Opportunity": f"Capture India demand: '{kw['keyword']}'",
                        "Segment": kw["bucket"],
                        "Score": 78 if kw["bucket"] == "Automation" else 72,
                        "Competing Leader": "Tier 1 / 2 Competitors",
                        "Godrej Rank": "Pending SERP Check",
                        "Status": "New",
                    }
                )
            if len(rows) >= 12:
                break

    return pd.DataFrame(rows)


def build_alerts_feed(bundle: dict[str, Any]) -> pd.DataFrame:
    """Generate dynamic prioritized alerts from site changes, news, tenders, and hiring."""
    comp_map = {c["id"]: c["name"] for c in bundle.get("competitors", [])}
    alerts: list[dict[str, Any]] = []

    for s in bundle.get("snapshots", []):
        if not s.get("detected_change"):
            continue
        summary = s.get("summary_json") or {}
        sig = str(summary.get("significance", "medium")).capitalize()
        sev = "High" if sig.lower() == "high" else "Medium"
        alerts.append(
            {
                "Severity": sev,
                "Type": "Website Change",
                "Competitor": comp_map.get(s.get("competitor_id"), "Competitor"),
                "Alert": summary.get("what_changed") or f"Updated page: {s.get('url')}",
                "Date": str(s.get("crawled_at", ""))[:10],
                "URL": s.get("url", ""),
            }
        )

    news_df = enrich_news_intelligence(bundle.get("news", []), bundle.get("competitors", []))
    for _, n in news_df.iterrows():
        blob = f"{n['Title']} {n['Summary']}".lower()
        if any(t in blob for t in TENDER_TERMS):
            atype = "Tender"
        elif any(t in blob for t in HIRING_TERMS):
            atype = "Hiring"
        else:
            atype = "News"
        impact = int(n["Impact Score"])
        sev = "High" if impact >= 8 else ("Medium" if impact >= 6 else "Low")
        alerts.append(
            {
                "Severity": sev,
                "Type": atype,
                "Competitor": n["Competitor"],
                "Alert": n["Title"],
                "Date": n["Date"],
                "URL": n["URL"],
            }
        )

    if not alerts:
        return pd.DataFrame(columns=["Severity", "Type", "Competitor", "Alert", "Date", "URL"])

    df = pd.DataFrame(alerts).sort_values("Date", ascending=False).reset_index(drop=True)
    return df
