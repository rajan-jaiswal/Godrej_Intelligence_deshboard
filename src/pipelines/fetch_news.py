"""India Google News RSS Monitor Pipeline.

Queries Google News RSS (`hl=en-IN&gl=IN&ceid=IN:en`) for each active
competitor plus broad Indian MHE industry keywords, deduplicates by URL
against `news_events`, summarizes unseen articles via `gemini-3.5-flash-lite`,
and stores them in Supabase.
"""

from __future__ import annotations

import argparse
import logging
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote_plus

import feedparser
import requests

from src.ai.gemini_client import GeminiClient
from src.db.supabase_client import SupabaseRepo

logger = logging.getLogger(__name__)

GOOGLE_NEWS_RSS_TEMPLATE = (
    "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
)

GENERAL_INDIA_MHE_QUERIES = [
    "India warehouse automation forklift intralogistics",
    "India electric forklift material handling equipment",
]


def build_google_news_rss_url(query: str, days: int = 30) -> str:
    """Build localized Google News India RSS search URL scoped to recent days."""
    q = query.strip()
    if "when:" not in q.lower():
        q = f"{q} when:{days}d"
    return GOOGLE_NEWS_RSS_TEMPLATE.format(query=quote_plus(q))


def parse_published_at(raw_date: str | None) -> str | None:
    """Convert RFC-2822 RSS date string into ISO-8601 UTC timestamp."""
    if not raw_date:
        return None
    try:
        dt = parsedate_to_datetime(raw_date)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    except Exception:
        return None


def parse_rss_entries(
    rss_content: str | bytes,
    competitor_id: str | None,
    competitor_name: str,
    max_entries: int = 8,
) -> list[dict[str, Any]]:
    """Parse Google News RSS XML into normalized candidate event dicts."""
    parsed = feedparser.parse(rss_content)
    items: list[dict[str, Any]] = []
    for entry in (parsed.entries or [])[:max_entries]:
        link = (getattr(entry, "link", "") or "").strip()
        title = (getattr(entry, "title", "") or "").strip()
        if not link or not title:
            continue

        source_obj = getattr(entry, "source", None)
        source_name = (
            getattr(source_obj, "title", None)
            or (source_obj.get("title") if isinstance(source_obj, dict) else None)
            or "Google News India"
        )
        snippet = (getattr(entry, "summary", "") or "").strip()
        published_at = parse_published_at(getattr(entry, "published", None))

        items.append(
            {
                "competitor_id": competitor_id,
                "competitor_name": competitor_name,
                "title": title,
                "url": link,
                "source_name": source_name,
                "published_at": published_at,
                "snippet": snippet,
            }
        )
    return items


def fetch_rss_xml(rss_url: str, timeout_sec: int = 20) -> bytes:
    """Fetch RSS XML payload over HTTP."""
    resp = requests.get(
        rss_url,
        timeout=timeout_sec,
        headers={"User-Agent": "Mozilla/5.0 (compatible; GodrejMHEIntelBot/1.0)"},
    )
    resp.raise_for_status()
    return resp.content


def run_fetch_news(
    repo: SupabaseRepo | None = None,
    ai_client: GeminiClient | None = None,
    competitor_filter: str | None = None,
    max_per_query: int = 6,
    dry_run: bool = False,
) -> dict[str, int]:
    """Fetch, deduplicate, summarize, and store India MHE news events."""
    repo = repo or SupabaseRepo()
    ai_client = ai_client or GeminiClient()

    competitors = repo.get_active_competitors()
    if competitor_filter:
        needle = competitor_filter.strip().lower()
        competitors = [c for c in competitors if needle in c["name"].lower()]

    candidates_by_url: dict[str, dict[str, Any]] = {}
    errors = 0

    query_jobs: list[tuple[str | None, str, str]] = []
    for comp in competitors:
        keywords = (comp.get("urls_json") or {}).get("news_keywords") or [
            f"{comp['name']} forklift India"
        ]
        for kw in keywords[:2]:
            query_jobs.append((comp["id"], comp["name"], kw))

    if not competitor_filter:
        for kw in GENERAL_INDIA_MHE_QUERIES:
            query_jobs.append((None, "India MHE Market", kw))

    for comp_id, comp_name, query in query_jobs:
        try:
            rss_url = build_google_news_rss_url(query)
            xml_bytes = fetch_rss_xml(rss_url)
            for item in parse_rss_entries(
                xml_bytes,
                competitor_id=comp_id,
                competitor_name=comp_name,
                max_entries=max_per_query,
            ):
                candidates_by_url.setdefault(item["url"], item)
        except Exception as exc:
            errors += 1
            logger.warning("RSS fetch failed for '%s': %s", query, exc)

    candidate_urls = list(candidates_by_url.keys())
    existing_urls = repo.get_existing_news_urls(candidate_urls)
    unseen = [item for url, item in candidates_by_url.items() if url not in existing_urls]

    stats = {
        "candidates": len(candidate_urls),
        "already_seen": len(existing_urls),
        "new_inserted": 0,
        "errors": errors,
    }

    if not unseen or dry_run:
        if not dry_run:
            repo.keep_alive_touch()
        logger.info("News fetch complete (dry_run=%s): %s", dry_run, stats)
        return stats

    rows_to_insert: list[dict[str, Any]] = []
    for item in unseen:
        try:
            summary = ai_client.summarize_news_item(
                competitor_name=item["competitor_name"],
                title=item["title"],
                snippet=item["snippet"],
                url=item["url"],
            )
            rows_to_insert.append(
                {
                    "competitor_id": item["competitor_id"],
                    "title": item["title"],
                    "url": item["url"],
                    "source_name": item["source_name"],
                    "published_at": item["published_at"],
                    "category": summary.category,
                    "ai_summary": summary.ai_summary,
                }
            )
        except Exception as exc:
            stats["errors"] += 1
            logger.warning("News summarization failed for %s: %s", item["url"], exc)

    stats["new_inserted"] = repo.insert_news_events(rows_to_insert)
    if stats["new_inserted"] == 0:
        repo.keep_alive_touch()

    logger.info("News fetch complete: %s", stats)
    return stats


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Fetch India Google News RSS for MHE.")
    parser.add_argument("--competitor", type=str, default=None)
    parser.add_argument("--max-per-query", type=int, default=6)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    run_fetch_news(
        competitor_filter=args.competitor,
        max_per_query=args.max_per_query,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
