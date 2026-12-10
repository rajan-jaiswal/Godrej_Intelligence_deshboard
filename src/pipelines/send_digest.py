"""Monday Morning Executive HTML Email Digest Pipeline.

Renders a responsive HTML intelligence brief covering:
1. Top website & PDF brochure changes (`crawl_snapshots` with detected_change)
2. Newly extracted / updated competitor models (`products`)
3. India MHE news highlights (`news_events`)
4. India SERP top-10 share & movers (`serp_rankings`)
5. Tier 1 Battle Card highlights (`battle_cards`)

Sends via Python `smtplib` using Gmail SMTP (`smtp.gmail.com:465`) + App Password.
"""

from __future__ import annotations

import argparse
import html
import logging
import os
import smtplib
from collections import Counter
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any, Callable

from dotenv import load_dotenv

from src.db.supabase_client import SupabaseRepo

load_dotenv()
logger = logging.getLogger(__name__)

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465


def compute_serp_highlights(
    rankings: list[dict[str, Any]],
    competitors: list[dict[str, Any]],
) -> dict[str, Any]:
    """Summarize latest SERP Top-10 counts by tracked domain and period-over-period movers."""
    if not rankings:
        return {"top10_by_domain": [], "movers": []}

    timestamps = sorted({r.get("checked_at", "") for r in rankings if r.get("checked_at")}, reverse=True)
    latest_ts = timestamps[0] if timestamps else ""
    prev_ts = timestamps[1] if len(timestamps) > 1 else None

    latest_rows = [r for r in rankings if r.get("checked_at") == latest_ts]
    tracked_domains = {
        (c.get("domain") or "").lower().removeprefix("www."): c["name"]
        for c in competitors
        if c.get("domain")
    }

    top10_counter: Counter[str] = Counter()
    for row in latest_rows:
        domain = (row.get("domain") or "").lower().removeprefix("www.")
        if int(row.get("position", 99)) <= 10:
            for tracked_dom, comp_name in tracked_domains.items():
                if domain == tracked_dom or domain.endswith(f".{tracked_dom}"):
                    top10_counter[f"{comp_name} ({tracked_dom})"] += 1
                    break

    movers: list[dict[str, Any]] = []
    if prev_ts:
        prev_rows = [r for r in rankings if r.get("checked_at") == prev_ts]
        prev_best: dict[tuple[str, str], int] = {}
        for row in prev_rows:
            key = (str(row.get("keyword_id")), (row.get("domain") or "").lower())
            pos = int(row.get("position", 99))
            if key not in prev_best or pos < prev_best[key]:
                prev_best[key] = pos

        latest_best: dict[tuple[str, str], dict[str, Any]] = {}
        for row in latest_rows:
            key = (str(row.get("keyword_id")), (row.get("domain") or "").lower())
            pos = int(row.get("position", 99))
            if key not in latest_best or pos < int(latest_best[key]["position"]):
                latest_best[key] = row

        for key, row in latest_best.items():
            if key in prev_best:
                delta = prev_best[key] - int(row["position"])
                if abs(delta) >= 2:
                    movers.append(
                        {
                            "domain": row.get("domain"),
                            "title": row.get("title") or row.get("url"),
                            "old_pos": prev_best[key],
                            "new_pos": int(row["position"]),
                            "delta": delta,
                        }
                    )
        movers.sort(key=lambda m: abs(m["delta"]), reverse=True)

    return {
        "top10_by_domain": top10_counter.most_common(8),
        "movers": movers[:8],
    }


def render_digest_html(
    competitors: list[dict[str, Any]],
    changes: list[dict[str, Any]],
    products: list[dict[str, Any]],
    news: list[dict[str, Any]],
    serp_highlights: dict[str, Any],
    battle_cards: list[dict[str, Any]],
    report_date: str | None = None,
) -> str:
    """Render clean, inline-CSS Monday morning executive HTML report."""
    comp_names = {c["id"]: c["name"] for c in competitors}
    date_label = report_date or datetime.now(timezone.utc).strftime("%d %b %Y")

    def esc(val: Any) -> str:
        return html.escape(str(val or ""))

    # 1. Website & Brochure Changes
    if changes:
        change_items = "".join(
            f"<li style='margin-bottom:8px;'>"
            f"<strong>{esc(comp_names.get(c.get('competitor_id'), 'Competitor'))}</strong> — "
            f"<a href='{esc(c.get('url'))}' style='color:#0f4c81;'>{esc(c.get('url'))}</a><br/>"
            f"<span style='color:#374151;font-size:13px;'>"
            f"{esc((c.get('summary_json') or {}).get('what_changed', 'Content updated'))}</span>"
            f"</li>"
            for c in changes[:10]
        )
    else:
        change_items = "<li style='color:#6b7280;'>No website or brochure changes detected this week.</li>"

    # 2. Recent Product Updates
    if products:
        prod_rows = "".join(
            f"<tr>"
            f"<td style='padding:6px 8px;border-bottom:1px solid #e5e7eb;'>{esc(comp_names.get(p.get('competitor_id'), ''))}</td>"
            f"<td style='padding:6px 8px;border-bottom:1px solid #e5e7eb;'><strong>{esc(p.get('model_name'))}</strong></td>"
            f"<td style='padding:6px 8px;border-bottom:1px solid #e5e7eb;'>{esc(p.get('category'))}</td>"
            f"<td style='padding:6px 8px;border-bottom:1px solid #e5e7eb;'>{esc(p.get('capacity_kg') or '-')} kg</td>"
            f"<td style='padding:6px 8px;border-bottom:1px solid #e5e7eb;'>{esc(p.get('battery_type') or '-')}</td>"
            f"</tr>"
            for p in products[:12]
        )
    else:
        prod_rows = (
            "<tr><td colspan='5' style='padding:8px;color:#6b7280;'>"
            "No new product specifications extracted this week.</td></tr>"
        )

    # 3. India News Highlights
    if news:
        news_items = "".join(
            f"<li style='margin-bottom:8px;'>"
            f"<span style='background:#e0f2fe;color:#0369a1;padding:2px 6px;border-radius:4px;font-size:11px;'>"
            f"{esc(n.get('category', 'General'))}</span> "
            f"<a href='{esc(n.get('url'))}' style='color:#111827;font-weight:600;text-decoration:none;'>"
            f"{esc(n.get('title'))}</a> "
            f"<span style='color:#6b7280;font-size:12px;'>({esc(n.get('source_name'))})</span><br/>"
            f"<span style='color:#374151;font-size:13px;'>{esc(n.get('ai_summary'))}</span>"
            f"</li>"
            for n in news[:10]
        )
    else:
        news_items = "<li style='color:#6b7280;'>No new India MHE news events this week.</li>"

    # 4. SERP Top-10 & Movers
    top10_list = serp_highlights.get("top10_by_domain") or []
    serp_dom_html = (
        "".join(f"<li><strong>{esc(dom)}</strong>: {cnt} Top-10 rankings</li>" for dom, cnt in top10_list)
        if top10_list
        else "<li style='color:#6b7280;'>No SERP tracking data logged yet.</li>"
    )
    movers_list = serp_highlights.get("movers") or []
    movers_html = (
        "".join(
            f"<li><strong>{esc(m['domain'])}</strong> ({esc(m['title'][:60])}): "
            f"#{m['old_pos']} &rarr; #{m['new_pos']} ({'+' if m['delta'] > 0 else ''}{m['delta']})</li>"
            for m in movers_list
        )
        if movers_list
        else "<li style='color:#6b7280;'>Month-over-month movers appear after 2+ SERP checkpoints.</li>"
    )

    # 5. Tier 1 Battle Card Highlights
    if battle_cards:
        bc_blocks = "".join(
            f"<div style='border:1px solid #e5e7eb;border-radius:6px;padding:10px;margin-bottom:10px;background:#f9fafb;'>"
            f"<div style='font-weight:700;color:#0f4c81;'>{esc(comp_names.get(b.get('competitor_id'), 'Tier 1 Competitor'))}</div>"
            f"<div style='font-size:13px;color:#1f2937;margin-top:4px;'><strong>Winning Strategy:</strong> "
            f"{esc((b.get('winning_strategy') or '')[:320])}</div>"
            f"</div>"
            for b in battle_cards[:5]
        )
    else:
        bc_blocks = "<p style='color:#6b7280;'>No Tier 1 battle cards generated yet.</p>"

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8" /><title>Godrej MHE Weekly Competitor Intelligence</title></head>
<body style="font-family:Arial,Helvetica,sans-serif;background:#f3f4f6;margin:0;padding:20px;color:#111827;">
  <div style="max-width:740px;margin:0 auto;background:#ffffff;border-radius:8px;overflow:hidden;border:1px solid #e5e7eb;">
    <div style="background:#0f4c81;color:#ffffff;padding:20px 24px;">
      <h1 style="margin:0;font-size:20px;">Godrej MHE — Weekly Competitor Intelligence</h1>
      <p style="margin:6px 0 0 0;font-size:13px;opacity:0.9;">India &amp; Global MHE Radar | Report Date: {esc(date_label)}</p>
    </div>
    <div style="background:#fef3c7;color:#92400e;padding:10px 24px;font-size:12px;border-bottom:1px solid #fde68a;">
      <strong>Public-Data Draft — Add Internal Pricing Offline:</strong> Compiled strictly from public competitor websites, PDF brochures, Google News India, and public SERPs.
    </div>
    <div style="padding:20px 24px;">
      <h2 style="font-size:16px;color:#0f4c81;border-bottom:2px solid #e5e7eb;padding-bottom:4px;">1. Website &amp; Brochure Changes ({len(changes)})</h2>
      <ul style="padding-left:18px;">{change_items}</ul>

      <h2 style="font-size:16px;color:#0f4c81;border-bottom:2px solid #e5e7eb;padding-bottom:4px;margin-top:20px;">2. Newly Extracted Product Specs ({len(products)})</h2>
      <table style="width:100%;border-collapse:collapse;font-size:13px;">
        <thead>
          <tr style="background:#f3f4f6;text-align:left;">
            <th style="padding:6px 8px;">Competitor</th>
            <th style="padding:6px 8px;">Model</th>
            <th style="padding:6px 8px;">Category</th>
            <th style="padding:6px 8px;">Capacity</th>
            <th style="padding:6px 8px;">Power</th>
          </tr>
        </thead>
        <tbody>{prod_rows}</tbody>
      </table>

      <h2 style="font-size:16px;color:#0f4c81;border-bottom:2px solid #e5e7eb;padding-bottom:4px;margin-top:20px;">3. India MHE News ({len(news)})</h2>
      <ul style="padding-left:18px;">{news_items}</ul>

      <h2 style="font-size:16px;color:#0f4c81;border-bottom:2px solid #e5e7eb;padding-bottom:4px;margin-top:20px;">4. India Google SERP Snapshot</h2>
      <p style="font-size:13px;font-weight:600;margin-bottom:4px;">Top-10 Share by Tracked Domain:</p>
      <ul style="padding-left:18px;font-size:13px;">{serp_dom_html}</ul>
      <p style="font-size:13px;font-weight:600;margin-bottom:4px;">Notable Movers:</p>
      <ul style="padding-left:18px;font-size:13px;">{movers_html}</ul>

      <h2 style="font-size:16px;color:#0f4c81;border-bottom:2px solid #e5e7eb;padding-bottom:4px;margin-top:20px;">5. Tier 1 Battle Cards</h2>
      {bc_blocks}
    </div>
    <div style="background:#f9fafb;color:#6b7280;padding:12px 24px;font-size:11px;border-top:1px solid #e5e7eb;">
      Automated ₹0 Stack Intelligence Digest | Public Data Only
    </div>
  </div>
</body>
</html>"""


def send_gmail_html(
    sender: str,
    app_password: str,
    recipients: list[str],
    subject: str,
    html_body: str,
    smtp_factory: Callable[..., Any] = smtplib.SMTP_SSL,
) -> None:
    """Send an HTML email through Gmail SMTP SSL."""
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtp_factory(SMTP_HOST, SMTP_PORT) as server:
        server.login(sender, app_password)
        server.sendmail(sender, recipients, msg.as_string())


def run_send_digest(
    repo: SupabaseRepo | None = None,
    days: int = 7,
    dry_run: bool = False,
    smtp_factory: Callable[..., Any] = smtplib.SMTP_SSL,
) -> dict[str, Any]:
    """Assemble weekly intelligence from Supabase and send Monday morning digest."""
    repo = repo or SupabaseRepo()
    competitors = repo.get_active_competitors()
    changes = repo.get_recent_snapshots(days=days, changed_only=True)

    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    all_products = repo.get_products()
    recent_products = [p for p in all_products if (p.get("updated_at") or "") >= cutoff]

    news = repo.get_recent_news(days=days)
    serp_rankings = repo.get_recent_serp_rankings(days=90)
    serp_highlights = compute_serp_highlights(serp_rankings, competitors)
    battle_cards = repo.get_battle_cards()

    date_str = datetime.now(timezone.utc).strftime("%d %b %Y")
    subject = f"[Godrej MHE Intel] Weekly Competitor Brief — {date_str}"
    html_body = render_digest_html(
        competitors=competitors,
        changes=changes,
        products=recent_products,
        news=news,
        serp_highlights=serp_highlights,
        battle_cards=battle_cards,
        report_date=date_str,
    )

    result: dict[str, Any] = {
        "subject": subject,
        "changes": len(changes),
        "products": len(recent_products),
        "news": len(news),
        "battle_cards": len(battle_cards),
        "sent": False,
        "html_length": len(html_body),
    }

    if dry_run:
        result["html_preview"] = html_body
        logger.info("Digest dry-run rendered (%d chars).", len(html_body))
        return result

    sender = (os.getenv("GMAIL_SENDER", "").strip() or os.getenv("GMAIL_USER", "").strip())
    app_password = os.getenv("GMAIL_APP_PASSWORD", "").strip()
    recipients_raw = os.getenv("DIGEST_RECIPIENTS", "").strip()
    recipients = [r.strip() for r in recipients_raw.split(",") if r.strip()]

    if not sender or not app_password or not recipients:
        raise ValueError(
            "GMAIL_USER (or GMAIL_SENDER), GMAIL_APP_PASSWORD, and DIGEST_RECIPIENTS must be set."
        )

    send_gmail_html(
        sender=sender,
        app_password=app_password,
        recipients=recipients,
        subject=subject,
        html_body=html_body,
        smtp_factory=smtp_factory,
    )
    repo.keep_alive_touch()
    result["sent"] = True
    result["recipient_count"] = len(recipients)
    logger.info("Monday digest sent to %d recipients.", len(recipients))
    return result


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Send weekly MHE intelligence digest.")
    parser.add_argument("--days", type=int, default=7)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    res = run_send_digest(days=args.days, dry_run=args.dry_run)
    if args.dry_run:
        print(f"Dry-run digest rendered: {res['subject']} ({res['html_length']} bytes)")


if __name__ == "__main__":
    main()
