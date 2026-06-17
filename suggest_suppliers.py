"""
STEP 2 — SUGGEST SUPPLIERS
For each category of items, Claude identifies the best suppliers
with contact details relevant to Swiss biotech procurement.
"""

import json
import logging

import anthropic

from models import ProcurementItem, SupplierContact

logger = logging.getLogger(__name__)

PROMPT = """You are a procurement specialist for a biotech startup in Switzerland (EPFL, Lausanne).
Given the list of items below, identify the best suppliers for each item.
Focus on suppliers that serve the Swiss/European market and are common in biotech labs.

Items needed:
{items_summary}

Return a JSON array of supplier objects. Group items by supplier where appropriate
(one supplier can cover multiple items). Each element:
{{
  "company": "supplier company name",
  "contact_email": "procurement or sales email address",
  "website": "website URL",
  "items": ["item name 1", "item name 2"],
  "notes": "why this supplier for these items, or special terms"
}}

Common Swiss/EU biotech suppliers to consider:
- Sigma-Aldrich / Merck (reagents, chemicals, consumables)
- Fisher Scientific / Thermo Fisher (equipment, consumables)
- VWR International (general lab supplies)
- Eppendorf (pipettes, centrifuges, tubes)
- Tecan (liquid handlers, automation)
- Sartorius (balances, filtration, bioprocess)
- Bio-Rad (electrophoresis, PCR, imaging)
- Qiagen (molecular biology kits)
- New England Biolabs (enzymes, cloning)
- Illumina (sequencing)
- Carl Zeiss (microscopy)
- Leica Microsystems (microscopy)
- Hamilton Company (liquid handling, robotics)

Return ONLY the JSON array."""


def suggest_suppliers(
    items: list[ProcurementItem],
    client: anthropic.Anthropic,
) -> list[SupplierContact]:
    """Use Claude to suggest suppliers for the given procurement items.

    Raises:
        ValueError: if Claude returns unparseable JSON.
        anthropic.APIError: on API failures.
    """
    items_summary = "\n".join(
        f"- {item.name} (qty: {item.quantity} {item.unit}, "
        f"category: {item.category}, budget: CHF {item.estimated_budget_chf:,.0f}, "
        f"priority: {item.priority})"
        for item in items
    )

    logger.debug("Suggesting suppliers for %d items", len(items))

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2000,
        messages=[{"role": "user", "content": PROMPT.format(items_summary=items_summary)}],
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw[raw.index("\n") + 1:]
    if raw.endswith("```"):
        raw = raw[:raw.rfind("```")]

    try:
        suppliers_data: list[dict] = json.loads(raw.strip())
    except json.JSONDecodeError as exc:
        raise ValueError(f"Claude returned non-JSON: {raw[:200]!r}") from exc

    suppliers = [
        SupplierContact(
            company=str(d.get("company", "")),
            contact_email=str(d.get("contact_email", "")),
            website=str(d.get("website", "")),
            items=list(d.get("items", [])),
            notes=str(d.get("notes", "")),
        )
        for d in suppliers_data
    ]

    logger.info("Identified %d suppliers", len(suppliers))
    return suppliers
