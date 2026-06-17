"""
STEP 3 — DRAFT RFQ
Claude writes a professional Request for Quote email
for each supplier, listing the specific items they can provide.
"""

import logging

import anthropic

from models import ProcurementItem, SupplierContact

logger = logging.getLogger(__name__)

PROMPT = """You are drafting a professional Request for Quote (RFQ) email on behalf of
Adaptyv Bio SA, a protein engineering startup at EPFL Innovation Park, Lausanne, Switzerland.

Supplier: {supplier_company}
Items to quote:
{items_detail}

Write a concise, professional RFQ email. Include:
1. Brief introduction of Adaptyv Bio (protein engineering, EPFL spinoff, growing lab)
2. Clear table or list of items with quantities and any specifications
3. Request for: unit price, total price, lead time, payment terms, quote validity
4. Preferred currency: CHF (or EUR if CHF not available)
5. Ask them to reply with a formal quotation document (PDF preferred)
6. Professional closing

Tone: professional but friendly, startup energy. Not overly formal.
Sign off as: Procurement Team, Adaptyv Bio SA

Return ONLY the email body (no subject line, no headers). Plain text."""


def draft_rfq_email(
    supplier: SupplierContact,
    items: list[ProcurementItem],
    client: anthropic.Anthropic,
) -> str:
    """Draft a professional RFQ email for a supplier.

    Returns the email body as a plain text string.
    Raises:
        anthropic.APIError: on API failures.
    """
    # Filter to only items this supplier covers
    supplier_items = [i for i in items if i.name in supplier.items]
    if not supplier_items:
        supplier_items = items  # fallback: include all

    items_detail = "\n".join(
        f"- {item.name}: {item.quantity} {item.unit}"
        + (f" | Spec: {item.notes}" if item.notes else "")
        + f" | Est. budget: CHF {item.estimated_budget_chf:,.0f}"
        for item in supplier_items
    )

    logger.debug("Drafting RFQ for %s (%d items)", supplier.company, len(supplier_items))

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=800,
        messages=[{
            "role": "user",
            "content": PROMPT.format(
                supplier_company=supplier.company,
                items_detail=items_detail,
            ),
        }],
    )

    body = message.content[0].text.strip()
    logger.debug("RFQ drafted for %s (%d chars)", supplier.company, len(body))
    return body


def rfq_subject(supplier: SupplierContact) -> str:
    """Generate a professional subject line for the RFQ."""
    return f"Request for Quote — Adaptyv Bio SA Lab Expansion | {supplier.company}"
