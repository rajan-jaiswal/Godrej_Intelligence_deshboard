"""Google AI Studio Free Tier client (google-genai SDK).

Enforces:
- Public-data-only prompts (no confidential pricing, bids, PII, or ERP/SFDC).
- Strict rate limiting for gemini-3.8-flash (5 RPM / 20 RPD free limits).
- Exponential backoff with jitter on transient 429/503 responses.
- gemini-embedding-2 with output_dimensionality=768.
"""

from __future__ import annotations

import json
import logging
import os
import random
import time
from typing import Any, Callable, TypeVar

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()
logger = logging.getLogger(__name__)

MODEL_FLASH_LITE = "gemini-3.5-flash-lite"
MODEL_FLASH_STRATEGIC = "gemini-3.8-flash"
MODEL_EMBEDDING = "gemini-embedding-2"
EMBEDDING_DIMS = 768

PUBLIC_DATA_GUARDRAIL = (
    "STRICT RULE: Analyze ONLY the provided public marketing, brochure, or news text. "
    "Do NOT invent specifications, pricing, tender bids, or confidential internal data. "
    "If a field is not explicitly present in the source text, return null or an empty list."
)

T = TypeVar("T")


class SpecKeyValue(BaseModel):
    """Key-value pair avoiding dict/additionalProperties in Gemini Developer API schemas."""

    key: str
    value: str


class _GeminiExtractedProduct(BaseModel):
    """Gemini Developer API-safe schema for product spec extraction."""

    model_name: str = Field(..., description="Official model name or series code")
    category: str = Field(
        default="General MHE",
        description=(
            "Category such as Electric Forklift, Diesel Forklift, Reach Truck, "
            "Stacker, Pallet Truck, Order Picker, Tow Truck, or AGV/AMR/ASRS"
        ),
    )
    capacity_kg: float | None = Field(
        default=None, description="Rated load capacity in kg if stated"
    )
    lift_height_mm: float | None = Field(
        default=None, description="Maximum lift height in mm if stated"
    )
    battery_type: str | None = Field(
        default=None, description="e.g., Lithium-Ion, Lead-Acid, Diesel, LPG"
    )
    safety_features: list[str] = Field(default_factory=list)
    telematics_items: list[SpecKeyValue] = Field(default_factory=list)
    automation_features: list[str] = Field(default_factory=list)
    extra_specs: list[SpecKeyValue] = Field(default_factory=list)


class ExtractedProduct(BaseModel):
    """Structured MHE product record extracted from public pages or brochures."""

    model_name: str = Field(..., description="Official model name or series code")
    category: str = Field(
        default="General MHE",
        description=(
            "Category such as Electric Forklift, Diesel Forklift, Reach Truck, "
            "Stacker, Pallet Truck, Order Picker, Tow Truck, or AGV/AMR/ASRS"
        ),
    )
    capacity_kg: float | None = Field(
        default=None, description="Rated load capacity in kg if stated"
    )
    lift_height_mm: float | None = Field(
        default=None, description="Maximum lift height in mm if stated"
    )
    battery_type: str | None = Field(
        default=None, description="e.g., Lithium-Ion, Lead-Acid, Diesel, LPG"
    )
    safety_features: list[str] = Field(default_factory=list)
    telematics: dict[str, Any] = Field(default_factory=dict)
    automation_features: list[str] = Field(default_factory=list)
    specs_json: dict[str, Any] = Field(default_factory=dict)


class PageChangeSummary(BaseModel):
    """Summary of what changed on a crawled competitor webpage or PDF brochure."""

    what_changed: str = Field(default="Initial baseline capture or content update.")
    significance: str = Field(default="low", description="low | medium | high")
    is_product_launch: bool = Field(default=False)
    key_highlights: list[str] = Field(default_factory=list)


class _GeminiPageExtractionResult(BaseModel):
    """Gemini Developer API-safe wrapper for page extraction."""

    summary: PageChangeSummary = Field(default_factory=PageChangeSummary)
    products: list[_GeminiExtractedProduct] = Field(default_factory=list)


class PageExtractionResult(BaseModel):
    """Combined structured output for a changed webpage or brochure."""

    summary: PageChangeSummary = Field(default_factory=PageChangeSummary)
    products: list[ExtractedProduct] = Field(default_factory=list)


class NewsSummaryResult(BaseModel):
    """Structured classification and summary for an India MHE news item."""

    category: str = Field(
        default="General",
        description=(
            "One of: Product Launch, Facility/Capex, Partnership/Deal, "
            "Automation/Tech, Leadership/Financial, General"
        ),
    )
    ai_summary: str = Field(
        default="",
        description="Concise 1-2 sentence competitive summary for India MHE.",
    )


class DailyQuotaExceededError(RuntimeError):
    """Raised when the local free-tier RPD safety cap for a model is reached."""


class RateLimiter:
    """Per-model throttling and exponential backoff handler."""

    def __init__(
        self,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.monotonic,
        strategic_min_interval: float = 15.0,
        lite_min_interval: float = 1.0,
        strategic_daily_cap: int = 20,
    ) -> None:
        self._sleep = sleep_fn
        self._clock = clock_fn
        self._min_intervals = {
            MODEL_FLASH_STRATEGIC: strategic_min_interval,
            MODEL_FLASH_LITE: lite_min_interval,
            MODEL_EMBEDDING: 0.5,
        }
        self._strategic_daily_cap = strategic_daily_cap
        self._last_call: dict[str, float] = {}
        self._daily_counts: dict[str, int] = {}

    def wait_for_slot(self, model: str) -> None:
        """Enforce RPM pacing and RPD cap before calling Gemini."""
        if model == MODEL_FLASH_STRATEGIC:
            count = self._daily_counts.get(model, 0)
            if count >= self._strategic_daily_cap:
                raise DailyQuotaExceededError(
                    f"Safety cap reached: {count}/{self._strategic_daily_cap} daily "
                    f"calls for {model}."
                )

        min_interval = self._min_intervals.get(model, 1.0)
        last_ts = self._last_call.get(model)
        now = self._clock()
        if last_ts is not None:
            elapsed = now - last_ts
            if elapsed < min_interval:
                self._sleep(min_interval - elapsed)

        self._last_call[model] = self._clock()
        self._daily_counts[model] = self._daily_counts.get(model, 0) + 1

    def execute_with_retry(
        self,
        model: str,
        fn: Callable[[], T],
        max_retries: int = 4,
        base_delay: float = 4.0,
    ) -> T:
        """Execute a Gemini API call with throttling and exponential backoff."""
        for attempt in range(max_retries + 1):
            self.wait_for_slot(model)
            try:
                return fn()
            except DailyQuotaExceededError:
                raise
            except Exception as exc:
                if _is_daily_quota_error(exc):
                    raise DailyQuotaExceededError(str(exc)) from exc
                if attempt >= max_retries or not _is_retryable_error(exc):
                    raise
                delay = base_delay * (2**attempt) + random.uniform(0.1, 1.0)
                logger.warning(
                    "Transient Gemini error on %s (attempt %d/%d): %s. "
                    "Backing off %.1fs.",
                    model,
                    attempt + 1,
                    max_retries,
                    exc,
                    delay,
                )
                self._sleep(delay)
        raise RuntimeError("Unreachable retry loop exit")  # pragma: no cover


def _is_daily_quota_error(exc: Exception) -> bool:
    """Return True if Gemini returned a daily (RPD) quota exhaustion rather than RPM."""
    msg = str(exc)
    return "PerDay" in msg or "GenerateRequestsPerDay" in msg


def _is_retryable_error(exc: Exception) -> bool:
    """Return True if the exception represents a transient rate-limit or server error."""
    if _is_daily_quota_error(exc):
        return False
    msg = str(exc).upper()
    retry_markers = ("429", "503", "500", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "TIMEOUT")
    return any(marker in msg for marker in retry_markers)


class GeminiClient:
    """Wrapper over google-genai SDK enforcing model tiering and free-tier safety."""

    def __init__(
        self,
        client: Any | None = None,
        rate_limiter: RateLimiter | None = None,
    ) -> None:
        if client is not None:
            self.client = client
        else:
            api_key = os.getenv("GEMINI_API_KEY", "").strip()
            if not api_key:
                raise ValueError("GEMINI_API_KEY must be set in environment variables.")
            self.client = genai.Client(api_key=api_key)

        self.rate_limiter = rate_limiter or RateLimiter()

    def extract_page_intelligence(
        self,
        competitor_name: str,
        source_url: str,
        markdown_text: str,
        is_pdf: bool = False,
    ) -> PageExtractionResult:
        """Extract change summary and product specs using gemini-3.5-flash-lite."""
        clipped_text = markdown_text[:28000]
        source_kind = "PDF brochure" if is_pdf else "webpage"
        prompt = (
            f"{PUBLIC_DATA_GUARDRAIL}\n\n"
            f"Competitor: {competitor_name}\n"
            f"Source ({source_kind}): {source_url}\n\n"
            "Extract:\n"
            "1. A concise summary of product/offering details or updates in this text.\n"
            "2. Every distinct material handling equipment model mentioned with its public "
            "technical specifications (capacity_kg as number, lift_height_mm as number, "
            "battery_type, safety_features, telematics, automation_features, specs_json).\n\n"
            f"--- SOURCE CONTENT ---\n{clipped_text}"
        )

        def _call() -> PageExtractionResult:
            response = self.client.models.generate_content(
                model=MODEL_FLASH_LITE,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=_GeminiPageExtractionResult,
                    temperature=0.1,
                ),
            )
            if isinstance(getattr(response, "parsed", None), PageExtractionResult):
                return response.parsed
            raw_res: _GeminiPageExtractionResult = _parse_structured_response(
                response, _GeminiPageExtractionResult
            )
            converted_products = [
                ExtractedProduct(
                    model_name=p.model_name,
                    category=p.category,
                    capacity_kg=p.capacity_kg,
                    lift_height_mm=p.lift_height_mm,
                    battery_type=p.battery_type,
                    safety_features=p.safety_features,
                    telematics={kv.key: kv.value for kv in p.telematics_items if kv.key},
                    automation_features=p.automation_features,
                    specs_json={kv.key: kv.value for kv in p.extra_specs if kv.key},
                )
                for p in raw_res.products
            ]
            return PageExtractionResult(summary=raw_res.summary, products=converted_products)

        return self.rate_limiter.execute_with_retry(MODEL_FLASH_LITE, _call)

    def summarize_news_item(
        self,
        competitor_name: str,
        title: str,
        snippet: str,
        url: str,
    ) -> NewsSummaryResult:
        """Classify and summarize an India MHE news event via gemini-3.5-flash-lite."""
        prompt = (
            f"{PUBLIC_DATA_GUARDRAIL}\n\n"
            f"Competitor/Topic: {competitor_name}\n"
            f"Headline: {title}\n"
            f"Snippet: {snippet[:1500]}\n"
            f"URL: {url}\n\n"
            "Classify into one category (Product Launch, Facility/Capex, Partnership/Deal, "
            "Automation/Tech, Leadership/Financial, General) and write a 1-2 sentence "
            "objective competitive summary relevant to the Indian MHE market."
        )

        def _call() -> NewsSummaryResult:
            response = self.client.models.generate_content(
                model=MODEL_FLASH_LITE,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=NewsSummaryResult,
                    temperature=0.1,
                ),
            )
            return _parse_structured_response(response, NewsSummaryResult)

        return self.rate_limiter.execute_with_retry(MODEL_FLASH_LITE, _call)

    def embed_texts(
        self,
        texts: list[str],
        task_type: str = "RETRIEVAL_DOCUMENT",
    ) -> list[list[float]]:
        """Generate 768-dimensional embeddings via gemini-embedding-2."""
        if not texts:
            return []

        vectors: list[list[float]] = []
        batch_size = 20
        for idx in range(0, len(texts), batch_size):
            batch = texts[idx : idx + batch_size]

            def _call(items: list[str] = batch) -> list[list[float]]:
                response = self.client.models.embed_content(
                    model=MODEL_EMBEDDING,
                    contents=items,
                    config=types.EmbedContentConfig(
                        task_type=task_type,
                        output_dimensionality=EMBEDDING_DIMS,
                    ),
                )
                return [list(emb.values) for emb in response.embeddings]

            vectors.extend(self.rate_limiter.execute_with_retry(MODEL_EMBEDDING, _call))
        return vectors

    def generate_strategic_json(
        self,
        prompt: str,
        response_schema: type[BaseModel],
    ) -> BaseModel:
        """Run strategic reasoning via gemini-3.8-flash with strict 5 RPM/20 RPD safety."""
        guarded_prompt = f"{PUBLIC_DATA_GUARDRAIL}\n\n{prompt}"

        def _call() -> BaseModel:
            response = self.client.models.generate_content(
                model=MODEL_FLASH_STRATEGIC,
                contents=guarded_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=response_schema,
                    temperature=0.2,
                ),
            )
            return _parse_structured_response(response, response_schema)

        return self.rate_limiter.execute_with_retry(MODEL_FLASH_STRATEGIC, _call)

    def generate_strategic_text(self, prompt: str) -> str:
        """Run free-form strategic or RAG synthesis via gemini-3.8-flash."""
        guarded_prompt = f"{PUBLIC_DATA_GUARDRAIL}\n\n{prompt}"

        def _call() -> str:
            response = self.client.models.generate_content(
                model=MODEL_FLASH_STRATEGIC,
                contents=guarded_prompt,
                config=types.GenerateContentConfig(temperature=0.2),
            )
            return (getattr(response, "text", "") or "").strip()

        return self.rate_limiter.execute_with_retry(MODEL_FLASH_STRATEGIC, _call)


def _parse_structured_response(response: Any, schema_cls: type[BaseModel]) -> Any:
    """Extract Pydantic model from google-genai response.parsed or JSON text."""
    parsed = getattr(response, "parsed", None)
    if parsed is not None:
        if isinstance(parsed, schema_cls):
            return parsed
        return schema_cls.model_validate(parsed)

    raw_text = (getattr(response, "text", "") or "").strip()
    if not raw_text:
        return schema_cls()
    return schema_cls.model_validate(json.loads(raw_text))
