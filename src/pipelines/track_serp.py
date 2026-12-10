"""India SERP Visibility & Keyword Tracking Pipeline.

Modes:
- --mode=baseline : Queries Serper.dev (`SERPER_API_KEY`) across all active
  keywords in `config/keywords_india_mhe.csv` (Google India `gl=in`).
- --mode=monthly  : Queries SerpApi (`SERPAPI_KEY`) strictly on `priority=1`
  active keywords, hard-capped at <= 250 queries/month (`gl=in`).
"""

from __future__ import annotations

import argparse
import csv
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv

from src.db.supabase_client import SupabaseRepo

load_dotenv()
logger = logging.getLogger(__name__)

DEFAULT_KEYWORDS_CSV = Path("config/keywords_india_mhe.csv")
SERPER_ENDPOINT = "https://google.serper.dev/search"
MONTHLY_SERPAPI_CAP = 250


class SerpBudgetExceededError(RuntimeError):
    """Raised when a monthly SerpApi run would exceed the 250-query free cap."""


def load_keywords_csv(csv_path: Path = DEFAULT_KEYWORDS_CSV) -> list[dict[str, Any]]:
    """Load seeded India MHE keywords across all 12 buyer-journey buckets."""
    rows: list[dict[str, Any]] = []
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            keyword = (row.get("keyword") or "").strip()
            if not keyword:
                continue
            rows.append(
                {
                    "keyword": keyword,
                    "bucket": (row.get("bucket") or "Generic Product").strip(),
                    "priority": int(row.get("priority") or 1),
                    "active": str(row.get("active", "true")).strip().lower() == "true",
                }
            )
    return rows


def extract_domain(url: str) -> str:
    """Return normalized lowercase domain without leading www."""
    netloc = urlparse((url or "").strip()).netloc.lower()
    if ":" in netloc:
        netloc = netloc.split(":", 1)[0]
    return netloc.removeprefix("www.")


def enforce_monthly_cap(
    keywords: list[dict[str, Any]],
    cap: int = MONTHLY_SERPAPI_CAP,
) -> list[dict[str, Any]]:
    """Enforce hard monthly SerpApi query ceiling (250/month free tier)."""
    if len(keywords) > cap:
        raise SerpBudgetExceededError(
            f"Monthly SerpApi run requested {len(keywords)} queries, which exceeds "
            f"the strict {cap}/month free-tier limit. Reduce priority=1 keywords."
        )
    return keywords


def query_serper_india(
    keyword: str,
    api_key: str,
    num_results: int = 20,
    timeout_sec: int = 20,
) -> list[dict[str, Any]]:
    """Query Serper.dev Google India (gl=in) and return normalized organic results."""
    resp = requests.post(
        SERPER_ENDPOINT,
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        json={"q": keyword, "gl": "in", "hl": "en", "num": num_results},
        timeout=timeout_sec,
    )
    resp.raise_for_status()
    data = resp.json()
    organic = data.get("organic") or []
    results: list[dict[str, Any]] = []
    for idx, item in enumerate(organic, start=1):
        link = (item.get("link") or "").strip()
        if not link:
            continue
        results.append(
            {
                "position": int(item.get("position") or idx),
                "url": link,
                "domain": extract_domain(link),
                "title": (item.get("title") or "").strip(),
            }
        )
    return results


def query_serpapi_india(
    keyword: str,
    api_key: str,
    num_results: int = 20,
) -> list[dict[str, Any]]:
    """Query SerpApi Google India (gl=in) and return normalized organic results."""
    from serpapi import GoogleSearch

    search = GoogleSearch(
        {
            "engine": "google",
            "q": keyword,
            "gl": "in",
            "hl": "en",
            "google_domain": "google.co.in",
            "num": num_results,
            "api_key": api_key,
        }
    )
    data = search.get_dict()
    if data.get("error"):
        raise RuntimeError(f"SerpApi error: {data['error']}")

    organic = data.get("organic_results") or []
    results: list[dict[str, Any]] = []
    for idx, item in enumerate(organic, start=1):
        link = (item.get("link") or "").strip()
        if not link:
            continue
        results.append(
            {
                "position": int(item.get("position") or idx),
                "url": link,
                "domain": extract_domain(link),
                "title": (item.get("title") or "").strip(),
            }
        )
    return results


def run_track_serp(
    mode: str,
    repo: SupabaseRepo | None = None,
    keywords_csv: Path = DEFAULT_KEYWORDS_CSV,
    limit: int | None = None,
    dry_run: bool = False,
    serper_fn: Callable[[str, str], list[dict[str, Any]]] | None = None,
    serpapi_fn: Callable[[str, str], list[dict[str, Any]]] | None = None,
) -> dict[str, int]:
    """Seed keywords and track Google India SERP positions in baseline or monthly mode."""
    if mode not in ("baseline", "monthly"):
        raise ValueError(f"Unsupported mode '{mode}'. Use 'baseline' or 'monthly'.")

    repo = repo or SupabaseRepo()
    seeded_rows = load_keywords_csv(keywords_csv)
    repo.sync_serp_keywords(seeded_rows)

    priority_filter = 1 if mode == "monthly" else None
    target_keywords = repo.get_serp_keywords(priority=priority_filter, active_only=True)
    if limit is not None:
        target_keywords = target_keywords[:limit]

    if mode == "monthly":
        target_keywords = enforce_monthly_cap(target_keywords, cap=MONTHLY_SERPAPI_CAP)

    if mode == "baseline":
        api_key = os.getenv("SERPER_API_KEY", "").strip()
        if not api_key and not dry_run and serper_fn is None:
            raise ValueError("SERPER_API_KEY must be set for --mode=baseline.")
        query_fn = serper_fn or (lambda kw, k: query_serper_india(kw, k))
    else:
        api_key = os.getenv("SERPAPI_KEY", "").strip()
        if not api_key and not dry_run and serpapi_fn is None:
            raise ValueError("SERPAPI_KEY must be set for --mode=monthly.")
        query_fn = serpapi_fn or (lambda kw, k: query_serpapi_india(kw, k))

    stats = {
        "keywords_targeted": len(target_keywords),
        "queries_executed": 0,
        "rankings_inserted": 0,
        "errors": 0,
    }

    if dry_run or not target_keywords:
        if not dry_run:
            repo.keep_alive_touch()
        logger.info("SERP run complete (dry_run=%s): %s", dry_run, stats)
        return stats

    checked_at = datetime.now(timezone.utc).isoformat()
    ranking_rows: list[dict[str, Any]] = []

    for kw_row in target_keywords:
        if mode == "monthly" and stats["queries_executed"] >= MONTHLY_SERPAPI_CAP:
            logger.warning("Reached hard monthly cap (%d). Stopping.", MONTHLY_SERPAPI_CAP)
            break

        try:
            hits = query_fn(kw_row["keyword"], api_key)
            stats["queries_executed"] += 1
            for hit in hits:
                if not hit.get("domain"):
                    continue
                ranking_rows.append(
                    {
                        "keyword_id": kw_row["id"],
                        "domain": hit["domain"],
                        "position": int(hit["position"]),
                        "url": hit["url"],
                        "title": hit.get("title", ""),
                        "checked_at": checked_at,
                    }
                )
        except Exception as exc:
            stats["errors"] += 1
            logger.warning("SERP lookup failed for '%s': %s", kw_row["keyword"], exc)

    stats["rankings_inserted"] = repo.insert_serp_rankings(ranking_rows)
    if stats["rankings_inserted"] == 0:
        repo.keep_alive_touch()

    logger.info("SERP run (%s) complete: %s", mode, stats)
    return stats


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Track India MHE SERP rankings.")
    parser.add_argument(
        "--mode",
        type=str,
        required=True,
        choices=["baseline", "monthly"],
        help="baseline (Serper.dev) or monthly (SerpApi <=250 queries/month)",
    )
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    run_track_serp(mode=args.mode, limit=args.limit, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
