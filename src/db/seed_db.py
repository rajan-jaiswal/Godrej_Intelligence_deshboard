"""Database connection check & idempotent seed script for Supabase.

Usage:
    python -m src.db.seed_db
    python -m src.db.seed_db --check-only
"""

from __future__ import annotations

import argparse
import csv
import json
import logging
import sys
from pathlib import Path
from typing import Any

from src.db.supabase_client import SupabaseRepo

logger = logging.getLogger(__name__)

DEFAULT_COMPETITORS_JSON = Path("config/competitors.json")
DEFAULT_KEYWORDS_CSV = Path("config/keywords_india_mhe.csv")


def load_competitors_seed(config_path: Path = DEFAULT_COMPETITORS_JSON) -> list[dict[str, Any]]:
    """Load and deduplicate competitor definitions from config/competitors.json."""
    data = json.loads(config_path.read_text(encoding="utf-8"))
    deduped: dict[str, dict[str, Any]] = {}
    for item in data.get("competitors", []):
        name = (item.get("name") or "").strip()
        if not name:
            continue
        deduped[name.lower()] = item
    return list(deduped.values())


def load_keywords_seed(csv_path: Path = DEFAULT_KEYWORDS_CSV) -> list[dict[str, Any]]:
    """Load and deduplicate India MHE SERP keywords from config/keywords_india_mhe.csv."""
    deduped: dict[str, dict[str, Any]] = {}
    with csv_path.open("r", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            keyword = (row.get("keyword") or "").strip()
            if not keyword:
                continue
            deduped[keyword.lower()] = {
                "keyword": keyword,
                "bucket": (row.get("bucket") or "Generic Product").strip(),
                "priority": int(row.get("priority") or 1),
                "active": str(row.get("active", "true")).strip().lower() == "true",
            }
    return list(deduped.values())


def verify_connection(repo: SupabaseRepo) -> int:
    """Verify Supabase connectivity and that schema tables exist."""
    response = repo.client.table("competitors").select("id").limit(1).execute()
    return len(response.data or [])


def run_seed_db(
    repo: SupabaseRepo | None = None,
    competitors_path: Path = DEFAULT_COMPETITORS_JSON,
    keywords_path: Path = DEFAULT_KEYWORDS_CSV,
    check_only: bool = False,
) -> dict[str, Any]:
    """Verify Supabase connection and idempotently upsert competitors & SERP keywords."""
    repo = repo or SupabaseRepo()
    verify_connection(repo)

    if check_only:
        logger.info("Supabase connection check succeeded.")
        return {"connected": True, "competitors_seeded": 0, "keywords_seeded": 0}

    competitors = load_competitors_seed(competitors_path)
    keywords = load_keywords_seed(keywords_path)

    seeded_comps = repo.sync_competitors(competitors)
    seeded_kws = repo.sync_serp_keywords(keywords)

    result = {
        "connected": True,
        "competitors_seeded": len(seeded_comps) or len(competitors),
        "keywords_seeded": len(seeded_kws) or len(keywords),
    }
    logger.info(
        "Database seed complete: %d competitors, %d SERP keywords upserted.",
        result["competitors_seeded"],
        result["keywords_seeded"],
    )
    return result


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(
        description="Verify Supabase connection and seed competitors + SERP keywords."
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Verify Supabase connection without writing seed rows.",
    )
    args = parser.parse_args()

    try:
        res = run_seed_db(check_only=args.check_only)
        print(
            f"Supabase OK | competitors_seeded={res['competitors_seeded']} | "
            f"keywords_seeded={res['keywords_seeded']}"
        )
    except Exception as exc:
        print(
            f"Supabase seed/connection failed: {exc}\n"
            "Checklist:\n"
            "  1. Ensure supabase/schema.sql has been executed in Supabase SQL Editor.\n"
            "  2. Set SUPABASE_URL and SUPABASE_SECRET_KEY (or SUPABASE_SERVICE_KEY) in .env "
            "if RLS blocks publishable-key writes.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
