"""Weekly Tier 1 Battle Cards & SWOT Synthesis Pipeline.

Aggregates strictly PUBLIC intelligence (crawl_snapshots, products,
news_events, and serp_rankings) for each active Tier 1 competitor and uses
`gemini-3.8-flash` (with 15s RPM pacing + 20 RPD safety cap + backoff) to
update `battle_cards` in Supabase.
"""

from __future__ import annotations

import argparse
import json
import logging
from typing import Any

from pydantic import BaseModel, Field

from src.ai.gemini_client import DailyQuotaExceededError, GeminiClient
from src.db.supabase_client import SupabaseRepo

logger = logging.getLogger(__name__)


class SwotGrid(BaseModel):
    """Structured SWOT bullets derived strictly from public intelligence."""

    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    opportunities: list[str] = Field(default_factory=list)
    threats: list[str] = Field(default_factory=list)


class BattleCardSchema(BaseModel):
    """Structured Tier 1 battle card output from gemini-3.8-flash."""

    swot_json: SwotGrid = Field(default_factory=SwotGrid)
    strengths: str = Field(default="")
    weaknesses: str = Field(default="")
    objection_handling: str = Field(default="")
    winning_strategy: str = Field(default="")


def _domain_matches(ranking_domain: str, target_domain: str) -> bool:
    r = (ranking_domain or "").lower().removeprefix("www.")
    t = (target_domain or "").lower().removeprefix("www.")
    return bool(r and t and (r == t or r.endswith(f".{t}")))


def build_competitor_context(
    competitor: dict[str, Any],
    godrej: dict[str, Any] | None,
    snapshots: list[dict[str, Any]],
    products: list[dict[str, Any]],
    news: list[dict[str, Any]],
    serp_rankings: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assemble strictly public intelligence context for one Tier 1 competitor."""
    comp_id = competitor["id"]
    comp_domain = competitor.get("domain", "")

    comp_changes = [
        {
            "url": s.get("url"),
            "crawled_at": s.get("crawled_at"),
            "summary": s.get("summary_json") or {},
        }
        for s in snapshots
        if s.get("competitor_id") == comp_id and s.get("detected_change")
    ][:8]

    comp_products = [
        {
            "model_name": p.get("model_name"),
            "category": p.get("category"),
            "capacity_kg": p.get("capacity_kg"),
            "lift_height_mm": p.get("lift_height_mm"),
            "battery_type": p.get("battery_type"),
            "safety_features": p.get("safety_features"),
            "telematics": p.get("telematics"),
            "automation_features": p.get("automation_features"),
        }
        for p in products
        if p.get("competitor_id") == comp_id
    ][:20]

    comp_news = [
        {
            "title": n.get("title"),
            "category": n.get("category"),
            "published_at": n.get("published_at"),
            "ai_summary": n.get("ai_summary"),
        }
        for n in news
        if n.get("competitor_id") == comp_id
    ][:10]

    comp_serp_top10 = [
        {"domain": r.get("domain"), "position": r.get("position"), "title": r.get("title")}
        for r in serp_rankings
        if _domain_matches(r.get("domain", ""), comp_domain) and int(r.get("position", 99)) <= 10
    ][:15]

    godrej_context: dict[str, Any] = {}
    if godrej:
        g_id = godrej["id"]
        g_domain = godrej.get("domain", "")
        godrej_context = {
            "public_product_count": sum(1 for p in products if p.get("competitor_id") == g_id),
            "sample_categories": sorted(
                {str(p.get("category")) for p in products if p.get("competitor_id") == g_id and p.get("category")}
            )[:10],
            "india_serp_top10_hits": sum(
                1
                for r in serp_rankings
                if _domain_matches(r.get("domain", ""), g_domain) and int(r.get("position", 99)) <= 10
            ),
        }

    return {
        "competitor": {
            "name": competitor["name"],
            "tier": competitor["tier"],
            "domain": comp_domain,
        },
        "godrej_public_baseline": godrej_context,
        "recent_site_changes": comp_changes,
        "public_products": comp_products,
        "recent_india_news": comp_news,
        "india_serp_top10_samples": comp_serp_top10,
    }


def build_battlecard_prompt(context: dict[str, Any]) -> str:
    """Construct public-data-only strategic prompt for gemini-3.8-flash."""
    return (
        "You are a Senior Competitive Intelligence Strategist for Godrej Material Handling "
        "(Godrej MHE) in India.\n"
        "Using ONLY the public intelligence JSON below, generate an executive Sales Battle Card "
        "comparing this competitor against Godrej MHE in the Indian material handling market.\n"
        "IMPORTANT: Never reference or invent confidential pricing, tender discounts, or internal "
        "Godrej ERP/SFDC numbers. Frame commercial guidance around publicly observable product "
        "specs, battery/automation positioning, India service footprint, and total cost of ownership.\n\n"
        "Return structured JSON with:\n"
        "- swot_json: {strengths, weaknesses, opportunities, threats} (3-5 concise bullets each)\n"
        "- strengths: concise paragraph of competitor's strongest public value propositions\n"
        "- weaknesses: concise paragraph of observable gaps or vulnerabilities in India\n"
        "- objection_handling: practical talk tracks when an Indian buyer cites this competitor\n"
        "- winning_strategy: actionable positioning for Godrej MHE sales engineers\n\n"
        f"PUBLIC INTELLIGENCE CONTEXT:\n{json.dumps(context, ensure_ascii=False, default=str)[:24000]}"
    )


def run_generate_battlecards(
    repo: SupabaseRepo | None = None,
    ai_client: GeminiClient | None = None,
    competitor_filter: str | None = None,
    lookback_days: int = 30,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Generate and upsert weekly battle cards for active Tier 1 competitors."""
    repo = repo or SupabaseRepo()
    ai_client = ai_client or GeminiClient()

    all_active = repo.get_active_competitors()
    godrej = next((c for c in all_active if int(c.get("tier", 9)) == 0), None)
    tier1 = [c for c in all_active if int(c.get("tier", 9)) == 1]

    if competitor_filter:
        needle = competitor_filter.strip().lower()
        tier1 = [c for c in tier1 if needle in c["name"].lower()]

    snapshots = repo.get_recent_snapshots(days=lookback_days, changed_only=True)
    products = repo.get_products()
    news = repo.get_recent_news(days=lookback_days)
    serp_rankings = repo.get_recent_serp_rankings(days=90)

    stats: dict[str, Any] = {
        "tier1_targeted": len(tier1),
        "updated": 0,
        "errors": 0,
        "updated_names": [],
    }

    if not tier1 or dry_run:
        if not dry_run:
            repo.keep_alive_touch()
        logger.info("Battle cards run complete (dry_run=%s): %s", dry_run, stats)
        return stats

    for comp in tier1:
        try:
            context = build_competitor_context(
                competitor=comp,
                godrej=godrej,
                snapshots=snapshots,
                products=products,
                news=news,
                serp_rankings=serp_rankings,
            )
            prompt = build_battlecard_prompt(context)
            card_obj = ai_client.generate_strategic_json(prompt, BattleCardSchema)
            repo.upsert_battle_card(comp["id"], card_obj.model_dump())
            stats["updated"] += 1
            stats["updated_names"].append(comp["name"])
            logger.info("Updated Tier 1 battle card: %s", comp["name"])
        except DailyQuotaExceededError as exc:
            stats["errors"] += 1
            logger.warning("Stopping battle card generation on RPD cap: %s", exc)
            break
        except Exception as exc:
            stats["errors"] += 1
            logger.warning("Battle card generation failed for %s: %s", comp["name"], exc)

    if stats["updated"] == 0:
        repo.keep_alive_touch()

    logger.info("Battle cards run finished: %s", stats)
    return stats


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Generate weekly Tier 1 battle cards.")
    parser.add_argument("--competitor", type=str, default=None)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    run_generate_battlecards(
        competitor_filter=args.competitor,
        lookback_days=args.days,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
