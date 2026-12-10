"""Free Public Domain Traffic Rank Fetcher (Tranco List API, ₹0/Month).

Fetches public global traffic rank trends for Godrej and tracked MHE domains
from https://tranco-list.eu/api/ranks/domain/<domain> and stores cached JSON in
`data/tranco_traffic.json` for `04 Traffic Intelligence`.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)

COMPETITORS_JSON = Path("config/competitors.json")
OUTPUT_JSON = Path("data/tranco_traffic.json")


def fetch_tranco_for_domain(domain: str, timeout_sec: int = 10) -> list[dict[str, Any]]:
    """Fetch public Tranco historical global rank series for one domain."""
    clean = domain.lower().removeprefix("www.").strip()
    if not clean:
        return []
    url = f"https://tranco-list.eu/api/ranks/domain/{clean}"
    resp = requests.get(url, timeout=timeout_sec)
    resp.raise_for_status()
    data = resp.json()
    ranks = data.get("ranks") or []
    return [{"date": str(r["date"]), "rank": int(r["rank"])} for r in ranks if r.get("date") and r.get("rank")]


def run_fetch_traffic() -> dict[str, Any]:
    """Fetch Tranco ranks for all competitors configured in competitors.json."""
    cfg = json.loads(COMPETITORS_JSON.read_text(encoding="utf-8"))
    domains_out: list[dict[str, Any]] = []

    for comp in cfg.get("competitors", []):
        dom = str(comp.get("domain") or "").lower().removeprefix("www.").strip()
        if not dom:
            continue
        try:
            series = fetch_tranco_for_domain(dom)
            series_sorted = sorted(series, key=lambda x: x["date"])
            latest_rank = series_sorted[-1]["rank"] if series_sorted else None
            earliest_rank = series_sorted[0]["rank"] if series_sorted else None
            delta = (earliest_rank - latest_rank) if (latest_rank and earliest_rank) else 0
            domains_out.append(
                {
                    "name": comp["name"],
                    "tier": comp.get("tier", 3),
                    "domain": dom,
                    "latestRank": latest_rank,
                    "earliestRank": earliest_rank,
                    "rankImprovement30d": delta,
                    "series": series_sorted[-30:],
                }
            )
            logger.info("Tranco %s -> latestRank=%s (points=%d)", dom, latest_rank, len(series_sorted))
        except Exception as exc:
            logger.warning("Tranco fetch failed for %s: %s", dom, exc)

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
        "domains": domains_out,
    }
    OUTPUT_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    out = run_fetch_traffic()
    print(json.dumps({"fetchedAt": out["fetchedAt"], "domains_fetched": len(out["domains"])}, indent=2))
