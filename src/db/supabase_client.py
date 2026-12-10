"""Supabase Free Tier repository wrapper (PostgreSQL + pgvector).

Reads credentials exclusively from environment variables (.env locally or
GitHub Actions / Streamlit secrets). Never logs or hardcodes secrets.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()
logger = logging.getLogger(__name__)


def _get_setting(name: str) -> str:
    """Read setting from environment variables, falling back safely to st.secrets."""
    val = os.getenv(name, "").strip()
    if val:
        return val
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return ""


class SupabaseRepo:
    """Typed repository for all Supabase table and pgvector RPC operations."""

    def __init__(self, client: Client | None = None) -> None:
        if client is not None:
            self.client = client
            return

        url = _get_setting("SUPABASE_URL")
        key = (
            _get_setting("SUPABASE_SECRET_KEY")
            or _get_setting("SUPABASE_SERVICE_KEY")
            or _get_setting("SUPABASE_PUBLISHABLE_KEY")
            or _get_setting("SUPABASE_ANON_KEY")
        )
        if not url or not key:
            raise ValueError(
                "SUPABASE_URL and one of SUPABASE_SECRET_KEY, SUPABASE_SERVICE_KEY, "
                "SUPABASE_PUBLISHABLE_KEY, or SUPABASE_ANON_KEY must be set."
            )
        self.client = create_client(url, key)

    def sync_competitors(self, competitors: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Upsert competitor definitions from config into the competitors table."""
        if not competitors:
            return []

        payload = [
            {
                "name": item["name"],
                "tier": int(item["tier"]),
                "domain": item["domain"],
                "urls_json": item.get("urls_json", {}),
                "active": bool(item.get("active", True)),
            }
            for item in competitors
        ]
        response = (
            self.client.table("competitors")
            .upsert(payload, on_conflict="name")
            .execute()
        )
        return response.data or []

    def get_active_competitors(self, tier: int | None = None) -> list[dict[str, Any]]:
        """Fetch active competitors ordered by tier and name."""
        query = (
            self.client.table("competitors")
            .select("*")
            .eq("active", True)
            .order("tier")
            .order("name")
        )
        if tier is not None:
            query = query.eq("tier", tier)
        response = query.execute()
        return response.data or []

    def get_latest_snapshot_hash(self, competitor_id: str, url: str) -> str | None:
        """Return the most recent SHA-256 content_hash for (competitor_id, url)."""
        response = (
            self.client.table("crawl_snapshots")
            .select("content_hash")
            .eq("competitor_id", competitor_id)
            .eq("url", url)
            .order("crawled_at", desc=True)
            .limit(1)
            .execute()
        )
        rows = response.data or []
        return rows[0]["content_hash"] if rows else None

    def insert_crawl_snapshot(
        self,
        competitor_id: str,
        url: str,
        content_hash: str,
        raw_markdown: str,
        summary_json: dict[str, Any],
        detected_change: bool,
    ) -> dict[str, Any]:
        """Insert a new crawl snapshot row and return the created record."""
        payload = {
            "competitor_id": competitor_id,
            "url": url,
            "content_hash": content_hash,
            "raw_markdown": raw_markdown,
            "summary_json": summary_json,
            "detected_change": detected_change,
            "crawled_at": datetime.now(timezone.utc).isoformat(),
        }
        response = self.client.table("crawl_snapshots").insert(payload).execute()
        rows = response.data or []
        return rows[0] if rows else payload

    def upsert_products(
        self,
        competitor_id: str,
        source_url: str,
        products: list[dict[str, Any]],
    ) -> int:
        """Upsert structured product specs keyed by (competitor_id, model_name)."""
        if not products:
            return 0

        now_iso = datetime.now(timezone.utc).isoformat()
        deduped: dict[str, dict[str, Any]] = {}
        for prod in products:
            model_name = (prod.get("model_name") or "").strip()
            if not model_name:
                continue
            deduped[model_name.lower()] = {
                "competitor_id": competitor_id,
                "model_name": model_name,
                "category": (prod.get("category") or "General MHE").strip(),
                "capacity_kg": prod.get("capacity_kg"),
                "lift_height_mm": prod.get("lift_height_mm"),
                "battery_type": prod.get("battery_type"),
                "safety_features": prod.get("safety_features") or [],
                "telematics": prod.get("telematics") or {},
                "automation_features": prod.get("automation_features") or [],
                "specs_json": prod.get("specs_json") or {},
                "source_url": source_url,
                "updated_at": now_iso,
            }

        if not deduped:
            return 0

        rows = list(deduped.values())
        self.client.table("products").upsert(
            rows, on_conflict="competitor_id,model_name"
        ).execute()
        return len(rows)

    def replace_brochure_chunks(
        self,
        competitor_id: str,
        source_url: str,
        chunks_with_embeddings: list[tuple[str, list[float]]],
    ) -> int:
        """Replace existing chunks for a brochure URL and insert updated 768-dim chunks."""
        (
            self.client.table("brochure_chunks")
            .delete()
            .eq("competitor_id", competitor_id)
            .eq("source_url", source_url)
            .execute()
        )
        if not chunks_with_embeddings:
            return 0

        payload = [
            {
                "competitor_id": competitor_id,
                "source_url": source_url,
                "chunk_text": chunk_text,
                "embedding": embedding,
            }
            for chunk_text, embedding in chunks_with_embeddings
        ]
        # Insert in batches of 50 to stay well within payload limits
        inserted = 0
        for idx in range(0, len(payload), 50):
            batch = payload[idx : idx + 50]
            self.client.table("brochure_chunks").insert(batch).execute()
            inserted += len(batch)
        return inserted

    def match_brochure_chunks(
        self,
        query_embedding: list[float],
        match_count: int = 6,
        filter_competitor_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query pgvector via the match_brochure_chunks RPC function."""
        params: dict[str, Any] = {
            "query_embedding": query_embedding,
            "match_count": match_count,
        }
        if filter_competitor_id:
            params["filter_competitor_id"] = filter_competitor_id

        response = self.client.rpc("match_brochure_chunks", params).execute()
        return response.data or []

    def get_existing_news_urls(self, urls: list[str]) -> set[str]:
        """Check which candidate news URLs already exist in news_events."""
        if not urls:
            return set()

        existing: set[str] = set()
        for idx in range(0, len(urls), 50):
            batch = urls[idx : idx + 50]
            response = (
                self.client.table("news_events")
                .select("url")
                .in_("url", batch)
                .execute()
            )
            for row in response.data or []:
                if row.get("url"):
                    existing.add(row["url"])
        return existing

    def insert_news_events(self, events: list[dict[str, Any]]) -> int:
        """Upsert deduplicated news events by URL and return count written."""
        if not events:
            return 0

        self.client.table("news_events").upsert(
            events, on_conflict="url", ignore_duplicates=True
        ).execute()
        return len(events)

    def keep_alive_touch(self) -> None:
        """Perform a lightweight read/write heartbeat so Supabase Free Tier never pauses."""
        try:
            response = (
                self.client.table("competitors")
                .select("id,name,tier,domain,urls_json,active")
                .limit(1)
                .execute()
            )
            rows = response.data or []
            if rows:
                # Re-upsert one existing competitor row to register write activity too
                row = rows[0]
                self.client.table("competitors").upsert(
                    {
                        "name": row["name"],
                        "tier": row["tier"],
                        "domain": row["domain"],
                        "urls_json": row.get("urls_json", {}),
                        "active": row.get("active", True),
                    },
                    on_conflict="name",
                ).execute()
        except Exception as exc:  # pragma: no cover - defensive log only
            logger.warning("Supabase keep-alive touch failed: %s", exc)

    # ------------------------------------------------------------------
    # Phase 2: SERP, Battle Cards & Digest Queries
    # ------------------------------------------------------------------

    def sync_serp_keywords(self, keywords: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Upsert seed keywords into serp_keywords keyed by keyword string."""
        if not keywords:
            return []

        payload = [
            {
                "keyword": row["keyword"].strip(),
                "bucket": row["bucket"].strip(),
                "priority": int(row["priority"]),
                "active": bool(row.get("active", True)),
            }
            for row in keywords
            if row.get("keyword", "").strip()
        ]
        if not payload:
            return []

        response = (
            self.client.table("serp_keywords")
            .upsert(payload, on_conflict="keyword")
            .execute()
        )
        return response.data or []

    def get_serp_keywords(
        self,
        priority: int | None = None,
        active_only: bool = True,
    ) -> list[dict[str, Any]]:
        """Fetch SERP keywords filtered by optional priority and active status."""
        query = self.client.table("serp_keywords").select("*").order("priority").order("keyword")
        if active_only:
            query = query.eq("active", True)
        if priority is not None:
            query = query.eq("priority", priority)
        response = query.execute()
        return response.data or []

    def insert_serp_rankings(self, rankings: list[dict[str, Any]]) -> int:
        """Insert batched SERP ranking rows into serp_rankings."""
        if not rankings:
            return 0

        inserted = 0
        for idx in range(0, len(rankings), 100):
            batch = rankings[idx : idx + 100]
            self.client.table("serp_rankings").insert(batch).execute()
            inserted += len(batch)
        return inserted

    def get_recent_snapshots(
        self,
        days: int = 30,
        changed_only: bool = False,
        competitor_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch crawl_snapshots from the last N days."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        query = (
            self.client.table("crawl_snapshots")
            .select("*")
            .gte("crawled_at", cutoff)
            .order("crawled_at", desc=True)
        )
        if changed_only:
            query = query.eq("detected_change", True)
        if competitor_id:
            query = query.eq("competitor_id", competitor_id)
        response = query.execute()
        return response.data or []

    def get_recent_news(
        self,
        days: int = 30,
        competitor_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch news_events created within the last N days."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        query = (
            self.client.table("news_events")
            .select("*")
            .gte("created_at", cutoff)
            .order("published_at", desc=True)
        )
        if competitor_id:
            query = query.eq("competitor_id", competitor_id)
        response = query.execute()
        return response.data or []

    def get_products(self, competitor_id: str | None = None) -> list[dict[str, Any]]:
        """Fetch extracted public product specs, optionally filtered by competitor."""
        query = self.client.table("products").select("*").order("updated_at", desc=True)
        if competitor_id:
            query = query.eq("competitor_id", competitor_id)
        response = query.execute()
        return response.data or []

    def get_recent_serp_rankings(self, days: int = 90) -> list[dict[str, Any]]:
        """Fetch SERP ranking rows within the last N days."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        response = (
            self.client.table("serp_rankings")
            .select("*")
            .gte("checked_at", cutoff)
            .order("checked_at", desc=True)
            .execute()
        )
        return response.data or []

    def upsert_battle_card(
        self,
        competitor_id: str,
        card: dict[str, Any],
    ) -> dict[str, Any]:
        """Upsert a Tier 1 public-data battle card keyed by competitor_id."""
        payload = {
            "competitor_id": competitor_id,
            "swot_json": card.get("swot_json") or {},
            "strengths": card.get("strengths") or "",
            "weaknesses": card.get("weaknesses") or "",
            "objection_handling": card.get("objection_handling") or "",
            "winning_strategy": card.get("winning_strategy") or "",
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        response = (
            self.client.table("battle_cards")
            .upsert(payload, on_conflict="competitor_id")
            .execute()
        )
        rows = response.data or []
        return rows[0] if rows else payload

    def get_battle_cards(self) -> list[dict[str, Any]]:
        """Fetch all battle_cards ordered by most recently updated."""
        response = (
            self.client.table("battle_cards")
            .select("*")
            .order("updated_at", desc=True)
            .execute()
        )
        return response.data or []
