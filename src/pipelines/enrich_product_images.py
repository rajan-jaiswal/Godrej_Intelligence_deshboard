"""Enrich Supabase `products` with verified official product image URLs.

Fetches `og:image`, `twitter:image`, or largest product `<img>` from each
product's `source_url` (or competitor domain homepage) and stores it in
`products.specs_json.image_url` without altering SQL schema.
"""

from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import urljoin

import requests

from src.db.supabase_client import SupabaseRepo

logger = logging.getLogger(__name__)

META_IMG_RE = re.compile(
    r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
META_IMG_REV_RE = re.compile(
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\']',
    re.IGNORECASE,
)
IMG_SRC_RE = re.compile(
    r'<img[^>]+src=["\']([^"\']+\.(?:png|jpg|jpeg|webp)(?:\?[^"\']*)?)["\']',
    re.IGNORECASE,
)
BAD_IMG_TERMS = (
    "logo",
    "icon",
    "favicon",
    "sprite",
    "pixel",
    "svg",
    "avatar",
    "banner-ad",
    "flag",
    "share-image",
    "default-share",
    "og-default",
)


def extract_best_image_url(html_text: str, base_url: str, model_hint: str = "") -> str | None:
    """Extract the best official product or og:image URL from HTML."""
    if not html_text:
        return None

    tokens = [t.lower() for t in re.split(r"[\s\-_/]+", model_hint) if len(t) >= 2]
    candidates: list[tuple[int, str]] = []
    for raw_src in IMG_SRC_RE.findall(html_text):
        abs_url = urljoin(base_url, raw_src.strip())
        lower = abs_url.lower()
        if not lower.startswith("http"):
            continue
        if any(bad in lower for bad in BAD_IMG_TERMS):
            continue
        score = sum(4 for tok in tokens if tok in lower)
        if any(k in lower for k in ("forklift", "truck", "reach", "stacker", "pallet", "product", "equipment")):
            score += 2
        candidates.append((score, abs_url))

    if candidates:
        candidates.sort(key=lambda item: item[0], reverse=True)
        if candidates[0][0] > 0:
            return candidates[0][1]

    for pattern in (META_IMG_RE, META_IMG_REV_RE):
        match = pattern.search(html_text)
        if match:
            candidate = urljoin(base_url, match.group(1).strip())
            lower = candidate.lower()
            if candidate.startswith("http") and not any(bad in lower for bad in BAD_IMG_TERMS):
                return candidate

    if candidates:
        return candidates[0][1]
    return None


def fetch_page_html(url: str, timeout_sec: int = 12) -> str:
    """Fetch HTML with a browser-like User-Agent."""
    resp = requests.get(
        url,
        timeout=timeout_sec,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        },
    )
    resp.raise_for_status()
    return resp.text


def _is_weak_image_url(url: str) -> bool:
    if not url:
        return True
    low = url.lower()
    return any(bad in low for bad in BAD_IMG_TERMS)


def run_enrich_images(
    repo: SupabaseRepo | None = None,
    max_urls: int = 40,
    refresh_weak: bool = False,
) -> dict[str, int]:
    """Fetch and persist real official image URLs into specs_json.image_url."""
    repo = repo or SupabaseRepo()
    competitors = repo.get_active_competitors()
    comp_map = {c["id"]: c for c in competitors}
    products = repo.get_products()

    html_cache: dict[str, str] = {}
    updated = 0
    errors = 0

    for prod in products:
        specs = dict(prod.get("specs_json") or {})
        existing = specs.get("image_url") or ""
        if existing and not (refresh_weak and _is_weak_image_url(existing)):
            continue

        src_url = prod.get("source_url") or ""
        comp = comp_map.get(prod.get("competitor_id"), {})
        fallback_url = f"https://www.{comp['domain']}" if comp.get("domain") else ""
        target_url = src_url if src_url.startswith("http") else fallback_url
        if not target_url:
            continue

        # Prefer HTML page over PDF for og:image / product thumbnail
        if target_url.lower().endswith(".pdf") and fallback_url:
            target_url = fallback_url

        if target_url not in html_cache:
            if len(html_cache) >= max_urls:
                continue
            try:
                html_cache[target_url] = fetch_page_html(target_url)
            except Exception as exc:
                errors += 1
                logger.warning("Image lookup failed for %s: %s", target_url, exc)
                html_cache[target_url] = ""

        img_url = extract_best_image_url(
            html_cache[target_url],
            target_url,
            model_hint=prod.get("model_name", ""),
        )
        if not img_url and fallback_url and fallback_url != target_url:
            if fallback_url not in html_cache and len(html_cache) < max_urls:
                try:
                    html_cache[fallback_url] = fetch_page_html(fallback_url)
                except Exception:
                    html_cache[fallback_url] = ""
            img_url = extract_best_image_url(
                html_cache.get(fallback_url, ""),
                fallback_url,
                model_hint=prod.get("model_name", ""),
            )

        if img_url:
            specs["image_url"] = img_url
            (
                repo.client.table("products")
                .update({"specs_json": specs})
                .eq("id", prod["id"])
                .execute()
            )
            updated += 1

    logger.info("Image enrichment complete: updated=%d, errors=%d", updated, errors)
    return {"updated": updated, "errors": errors, "total_products": len(products)}


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    parser = argparse.ArgumentParser(description="Enrich product specs_json.image_url")
    parser.add_argument("--refresh-weak", action="store_true")
    args = parser.parse_args()
    print(run_enrich_images(refresh_weak=args.refresh_weak))
