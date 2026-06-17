"""
LOGGING — NOTION
Pushes RFQ drafts and quote comparison reports to Notion.
All data goes into page body blocks (compatible with ntn_* tokens).
"""

import logging
import os
from datetime import date

from models import ProcurementItem, Quote, SupplierContact

logger = logging.getLogger(__name__)


def _get_notion_client():
    """Return an authenticated Notion client, or raise if not configured."""
    from notion_client import Client
    key = os.environ.get("NOTION_API_KEY")
    if not key:
        raise EnvironmentError("NOTION_API_KEY not set")
    return Client(auth=key)


def _block_heading(text: str, level: int = 2) -> dict:
    return {
        "object": "block", "type": f"heading_{level}",
        f"heading_{level}": {"rich_text": [{"type": "text", "text": {"content": text}}]},
    }


def _block_paragraph(text: str, bold: bool = False) -> dict:
    return {
        "object": "block", "type": "paragraph",
        "paragraph": {"rich_text": [{"type": "text", "text": {"content": text}, "annotations": {"bold": bold}}]},
    }


def _block_bullet(label: str, value: str) -> dict:
    return {
        "object": "block", "type": "bulleted_list_item",
        "bulleted_list_item": {"rich_text": [
            {"type": "text", "text": {"content": label + "  "}, "annotations": {"bold": True}},
            {"type": "text", "text": {"content": value}},
        ]},
    }


def _block_callout(text: str, emoji: str, color: str) -> dict:
    return {
        "object": "block", "type": "callout",
        "callout": {
            "icon": {"type": "emoji", "emoji": emoji},
            "color": color,
            "rich_text": [{"type": "text", "text": {"content": text}}],
        },
    }


def _block_divider() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}


def _block_code(text: str) -> dict:
    return {
        "object": "block", "type": "code",
        "code": {
            "language": "plain text",
            "rich_text": [{"type": "text", "text": {"content": text}}],
        },
    }


def log_rfq_to_notion(
    supplier: SupplierContact,
    items: list[ProcurementItem],
    email_subject: str,
    email_body: str,
) -> bool:
    """Push a drafted RFQ to Notion as a 'Ready to Send' page."""
    db_id = os.environ.get("NOTION_SUPPLIER_DB_ID")
    if not db_id:
        logger.warning("NOTION_SUPPLIER_DB_ID not set — skipping Notion log")
        return False

    try:
        notion = _get_notion_client()

        total_budget = sum(i.estimated_budget_chf for i in items if i.name in supplier.items) or \
                       sum(i.estimated_budget_chf for i in items)
        high_priority = sum(1 for i in items if i.priority == "high" and i.name in supplier.items)

        blocks = [
            _block_callout(
                f"📧 Ready to send to {supplier.contact_email}   |   "
                f"{len(supplier.items)} item(s)   |   "
                f"Est. CHF {total_budget:,.0f}   |   "
                f"{high_priority} high-priority",
                emoji="📧", color="blue_background",
            ),
            _block_divider(),
            _block_heading("Supplier", 2),
            _block_bullet("Company", supplier.company),
            _block_bullet("Email", supplier.contact_email),
            _block_bullet("Website", supplier.website),
            _block_bullet("Notes", supplier.notes or "—"),
            _block_divider(),
            _block_heading("Items Requested", 2),
        ]

        for item in items:
            if item.name in supplier.items or not supplier.items:
                priority_icon = "🔴" if item.priority == "high" else "🟡" if item.priority == "medium" else "🟢"
                blocks.append(_block_bullet(
                    f"{priority_icon} {item.name}",
                    f"{item.quantity} {item.unit}  ·  CHF {item.estimated_budget_chf:,.0f}  ·  {item.category}"
                    + (f"  ·  {item.notes}" if item.notes else ""),
                ))

        blocks += [
            _block_divider(),
            _block_heading("Email to Send", 2),
            _block_paragraph(f"Subject: {email_subject}", bold=True),
            _block_paragraph(""),
            _block_code(email_body),
            _block_divider(),
            _block_bullet("Generated", date.today().isoformat()),
            _block_bullet("Status", "📧 Ready to Send — review and send manually"),
        ]

        title = f"RFQ — {supplier.company} — {date.today().isoformat()}"
        notion.pages.create(
            parent={"database_id": db_id},
            icon={"type": "emoji", "emoji": "📧"},
            properties={"Name": {"title": [{"type": "text", "text": {"content": title}}]}},
            children=blocks,
        )

        logger.info("RFQ logged to Notion: %r", title)
        print(f"  ✓ Logged to Notion → Supplier Coordination: {title}")
        return True

    except Exception as exc:
        logger.warning("Notion RFQ log failed: %s", exc)
        print(f"  ⚠  Notion logging failed: {exc}")
        return False


def log_comparison_to_notion(
    quotes: list[Quote],
    comparison_report: str,
    item_context: str = "",
) -> bool:
    """Push a quote comparison report to Notion."""
    db_id = os.environ.get("NOTION_SUPPLIER_DB_ID")
    if not db_id:
        logger.warning("NOTION_SUPPLIER_DB_ID not set — skipping Notion log")
        return False

    try:
        notion = _get_notion_client()

        # Extract VERDICT line for the callout
        verdict = ""
        for line in comparison_report.splitlines():
            if line.strip().startswith("VERDICT:"):
                verdict = line.replace("VERDICT:", "").strip()
                break

        best_price = min(quotes, key=lambda q: q.total_price_chf)
        fastest = min(quotes, key=lambda q: q.lead_time_days)

        blocks = [
            _block_callout(
                verdict or f"{len(quotes)} quotes compared — see recommendation below",
                emoji="📊", color="green_background",
            ),
            _block_divider(),
            _block_heading("Quote Summary", 2),
        ]

        for q in sorted(quotes, key=lambda x: x.total_price_chf):
            icon = "🥇" if q.supplier == best_price.supplier else "  "
            blocks.append(_block_bullet(
                f"{icon} {q.supplier}",
                f"CHF {q.total_price_chf:,.2f}  ·  {q.lead_time_days} days lead time  ·  {q.payment_terms or 'terms TBC'}",
            ))

        blocks += [
            _block_divider(),
            _block_heading("Full Analysis", 2),
            _block_code(comparison_report),
            _block_divider(),
            _block_bullet("Cheapest", f"{best_price.supplier} — CHF {best_price.total_price_chf:,.2f}"),
            _block_bullet("Fastest", f"{fastest.supplier} — {fastest.lead_time_days} days"),
            _block_bullet("Generated", date.today().isoformat()),
        ]

        if item_context:
            blocks.insert(1, _block_bullet("Item", item_context))

        title = f"Quote Comparison — {date.today().isoformat()} — {len(quotes)} suppliers"
        notion.pages.create(
            parent={"database_id": db_id},
            icon={"type": "emoji", "emoji": "📊"},
            properties={"Name": {"title": [{"type": "text", "text": {"content": title}}]}},
            children=blocks,
        )

        logger.info("Comparison logged to Notion: %r", title)
        print(f"  ✓ Logged to Notion → Supplier Coordination: {title}")
        return True

    except Exception as exc:
        logger.warning("Notion comparison log failed: %s", exc)
        print(f"  ⚠  Notion logging failed: {exc}")
        return False
