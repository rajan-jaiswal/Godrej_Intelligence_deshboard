"""Competitor Website & PDF Brochure Crawler Pipeline.

Workflow:
1. Sync `config/competitors.json` into Supabase `competitors` table.
2. Render product/news URLs via Playwright (Chromium) and extract clean text
   with `trafilatura`. Discover linked PDF brochures + seeded brochure URLs.
3. Extract PDF text via `pymupdf` (`fitz`).
4. Compute SHA-256 hash of normalized text and compare against the latest
   `crawl_snapshots` row for (competitor_id, url).
   - Unchanged -> 0 AI calls, 0 embedding calls.
   - Changed/New -> save snapshot, extract structured specs (`gemini-3.5-flash-lite`)
     into `products`, and chunk + embed PDF brochures (`gemini-embedding-2`, 768 dims)
     into `brochure_chunks`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import pymupdf
import requests
import trafilatura
from playwright.sync_api import sync_playwright

from src.ai.gemini_client import GeminiClient
from src.db.supabase_client import SupabaseRepo
from src.pipelines.enrich_product_images import extract_best_image_url

logger = logging.getLogger(__name__)

DEFAULT_CONFIG_PATH = Path("config/competitors.json")
MAX_PDF_BYTES = 25 * 1024 * 1024  # 25 MB safety ceiling
PDF_HREF_RE = re.compile(r'href=["\']([^"\']+\.pdf(?:\?[^"\']*)?)["\']', re.IGNORECASE)
WHITESPACE_RE = re.compile(r"\s+")
BAD_PDF_TERMS = (
    "sustainability", "csr", "cs_rpolicy", "privacy", "cookie", "ccpa",
    "annual-report", "quarterly-statement", "chorus-call", "corporate-presentation",
    "iso-14001", "iso-45001", "iso-9001", "ims-policy", "dummy.pdf",
    "website_content", "decostar", "customer-results", "irpocket", "policy",
)


def normalize_and_hash(text: str) -> str:
    """Normalize whitespace and return SHA-256 hex digest of cleaned text."""
    normalized = WHITESPACE_RE.sub(" ", (text or "").strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 150,
) -> list[str]:
    """Split text into overlapping character chunks aligned to word boundaries."""
    cleaned = WHITESPACE_RE.sub(" ", (text or "").strip())
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks: list[str] = []
    start = 0
    text_len = len(cleaned)
    while start < text_len:
        end = min(start + chunk_size, text_len)
        if end < text_len:
            # Prefer snapping back to a whitespace boundary for cleaner RAG context
            space_idx = cleaned.rfind(" ", start + int(chunk_size * 0.6), end)
            if space_idx != -1:
                end = space_idx
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= text_len:
            break
        start = max(end - overlap, start + 1)
    return chunks


def extract_pdf_links(html: str, base_url: str, max_links: int = 5) -> list[str]:
    """Discover unique absolute .pdf links from rendered HTML."""
    if not html:
        return []

    seen: set[str] = set()
    results: list[str] = []
    for raw_href in PDF_HREF_RE.findall(html):
        abs_url = urljoin(base_url, raw_href.strip())
        parsed = urlparse(abs_url)
        lower = abs_url.lower()
        if any(bad in lower for bad in BAD_PDF_TERMS):
            continue
        if parsed.scheme in ("http", "https") and abs_url not in seen:
            seen.add(abs_url)
            results.append(abs_url)
            if len(results) >= max_links:
                break
    return results


def extract_pdf_text_from_bytes(pdf_bytes: bytes) -> str:
    """Extract clean plain text from PDF bytes using PyMuPDF (fitz)."""
    if not pdf_bytes:
        return ""
    pages: list[str] = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for page in doc:
            page_text = page.get_text("text") or ""
            if page_text.strip():
                pages.append(page_text.strip())
    return "\n\n".join(pages)


def fetch_rendered_page(url: str, timeout_ms: int = 30000) -> tuple[str, str]:
    """Render URL with headless Chromium and return (raw_html, clean_markdown)."""
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/131.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
            try:
                page.wait_for_load_state("networkidle", timeout=8000)
            except Exception:
                # Many marketing sites keep analytics sockets open; proceed with DOM
                pass
            html = page.content()
        finally:
            browser.close()

    extracted = trafilatura.extract(
        html,
        output_format="markdown",
        include_tables=True,
        include_links=False,
    )
    return html, (extracted or "").strip()


def download_pdf_bytes(url: str, timeout_sec: int = 30) -> bytes:
    """Download a PDF brochure safely within MAX_PDF_BYTES."""
    resp = requests.get(
        url,
        timeout=timeout_sec,
        headers={"User-Agent": "Mozilla/5.0 (compatible; GodrejMHEIntelBot/1.0)"},
        stream=True,
    )
    resp.raise_for_status()
    chunks: list[bytes] = []
    total = 0
    for chunk in resp.iter_content(chunk_size=65536):
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_PDF_BYTES:
            raise ValueError(f"PDF exceeds {MAX_PDF_BYTES} bytes limit: {url}")
        chunks.append(chunk)
    return b"".join(chunks)


def load_competitors_config(config_path: Path = DEFAULT_CONFIG_PATH) -> list[dict[str, Any]]:
    """Load and validate competitors from JSON configuration."""
    data = json.loads(config_path.read_text(encoding="utf-8"))
    return data.get("competitors", [])


def process_content_item(
    repo: SupabaseRepo,
    ai_client: GeminiClient,
    competitor: dict[str, Any],
    url: str,
    cleaned_text: str,
    is_pdf: bool,
    dry_run: bool = False,
    raw_html: str = "",
) -> dict[str, int]:
    """Run SHA-256 diff gate and persist snapshot, specs, and brochure vectors if changed."""
    stats = {"checked": 1, "changed": 0, "unchanged": 0, "products": 0, "chunks": 0}
    if not cleaned_text.strip():
        return stats

    competitor_id = competitor["id"]
    competitor_name = competitor["name"]
    content_hash = normalize_and_hash(cleaned_text)
    prior_hash = repo.get_latest_snapshot_hash(competitor_id, url)

    if prior_hash == content_hash:
        stats["unchanged"] = 1
        logger.info("[UNCHANGED] %s | %s (0 AI calls)", competitor_name, url)
        return stats

    stats["changed"] = 1
    detected_change = prior_hash is not None
    logger.info(
        "[%s] %s | %s",
        "CHANGED" if detected_change else "NEW_BASELINE",
        competitor_name,
        url,
    )

    if dry_run:
        return stats

    extraction = ai_client.extract_page_intelligence(
        competitor_name=competitor_name,
        source_url=url,
        markdown_text=cleaned_text,
        is_pdf=is_pdf,
    )
    summary_dict = extraction.summary.model_dump()
    repo.insert_crawl_snapshot(
        competitor_id=competitor_id,
        url=url,
        content_hash=content_hash,
        raw_markdown=cleaned_text[:50000],
        summary_json=summary_dict,
        detected_change=detected_change,
    )

    product_dicts = [p.model_dump() for p in extraction.products]
    if raw_html and product_dicts:
        for pd_item in product_dicts:
            specs = dict(pd_item.get("specs_json") or {})
            if not specs.get("image_url"):
                img_url = extract_best_image_url(
                    raw_html, url, model_hint=pd_item.get("model_name", "")
                )
                if img_url:
                    specs["image_url"] = img_url
                    pd_item["specs_json"] = specs
    stats["products"] = repo.upsert_products(competitor_id, url, product_dicts)

    if is_pdf:
        chunks = chunk_text(cleaned_text, chunk_size=1000, overlap=150)
        if chunks:
            embeddings = ai_client.embed_texts(chunks, task_type="RETRIEVAL_DOCUMENT")
            stats["chunks"] = repo.replace_brochure_chunks(
                competitor_id=competitor_id,
                source_url=url,
                chunks_with_embeddings=list(zip(chunks, embeddings)),
            )

    return stats


def run_crawl(
    repo: SupabaseRepo | None = None,
    ai_client: GeminiClient | None = None,
    config_path: Path = DEFAULT_CONFIG_PATH,
    tier_filter: int | None = None,
    competitor_filter: str | None = None,
    limit_urls: int | None = None,
    dry_run: bool = False,
) -> dict[str, int]:
    """Execute the full website and PDF brochure crawl pipeline."""
    repo = repo or SupabaseRepo()
    ai_client = ai_client or GeminiClient()

    seeded = load_competitors_config(config_path)
    repo.sync_competitors(seeded)
    competitors = repo.get_active_competitors(tier=tier_filter)

    if competitor_filter:
        needle = competitor_filter.strip().lower()
        competitors = [c for c in competitors if needle in c["name"].lower()]

    totals = {"checked": 0, "changed": 0, "unchanged": 0, "products": 0, "chunks": 0, "errors": 0}

    for comp in competitors:
        urls_json = comp.get("urls_json") or {}
        html_urls = list(
            dict.fromkeys(
                (urls_json.get("product_urls") or []) + (urls_json.get("news_urls") or [])
            )
        )
        if limit_urls is not None:
            html_urls = html_urls[:limit_urls]

        discovered_pdfs: list[str] = list(urls_json.get("brochure_seed_urls") or [])

        for url in html_urls:
            try:
                raw_html, markdown = fetch_rendered_page(url)
                for pdf_url in extract_pdf_links(raw_html, url, max_links=3):
                    if pdf_url not in discovered_pdfs:
                        discovered_pdfs.append(pdf_url)
                res = process_content_item(
                    repo=repo,
                    ai_client=ai_client,
                    competitor=comp,
                    url=url,
                    cleaned_text=markdown,
                    is_pdf=False,
                    dry_run=dry_run,
                    raw_html=raw_html,
                )
                _accumulate(totals, res)
            except Exception as exc:
                totals["errors"] += 1
                logger.warning("HTML crawl failed for %s (%s): %s", comp["name"], url, exc)

        pdf_targets = discovered_pdfs[:limit_urls] if limit_urls is not None else discovered_pdfs[:5]
        for pdf_url in pdf_targets:
            try:
                pdf_bytes = download_pdf_bytes(pdf_url)
                pdf_text = extract_pdf_text_from_bytes(pdf_bytes)
                res = process_content_item(
                    repo=repo,
                    ai_client=ai_client,
                    competitor=comp,
                    url=pdf_url,
                    cleaned_text=pdf_text,
                    is_pdf=True,
                    dry_run=dry_run,
                )
                _accumulate(totals, res)
            except Exception as exc:
                totals["errors"] += 1
                logger.warning("PDF crawl failed for %s (%s): %s", comp["name"], pdf_url, exc)

    logger.info("Crawl finished: %s", totals)
    return totals


def _accumulate(totals: dict[str, int], delta: dict[str, int]) -> None:
    for key in ("checked", "changed", "unchanged", "products", "chunks"):
        totals[key] += delta.get(key, 0)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Crawl MHE competitor sites & PDF brochures.")
    parser.add_argument("--tier", type=int, choices=[0, 1, 2, 3], default=None)
    parser.add_argument("--competitor", type=str, default=None)
    parser.add_argument("--limit-urls", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    run_crawl(
        tier_filter=args.tier,
        competitor_filter=args.competitor,
        limit_urls=args.limit_urls,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
