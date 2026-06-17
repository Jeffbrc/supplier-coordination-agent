"""
STEP 1 — PARSE REQUIREMENTS
Reads a plain-text requirements file and uses Claude to extract
a structured procurement list.
"""

import json
import logging

import anthropic

from models import ProcurementItem

logger = logging.getLogger(__name__)

PROMPT = """You are a procurement assistant for a biotech startup (protein engineering lab at EPFL).
Read the lab expansion requirements below and extract every item that needs to be purchased.

Requirements:
{requirements_text}

Return a JSON array. Each element must follow this exact structure:
{{
  "name": "specific product name",
  "quantity": 1,
  "unit": "units or boxes or litres etc",
  "category": "one of: Lab Equipment / Lab Consumables / Software & Subscriptions / Facilities / Professional Services / Other",
  "estimated_budget_chf": 0.0,
  "priority": "high or medium or low",
  "notes": "any important spec or model requirement, or empty string"
}}

Rules:
- Extract every distinct item mentioned
- If quantity is not specified, use 1
- If budget is not mentioned, estimate based on typical Swiss lab supplier pricing
- priority=high means needed before lab opens, medium=first month, low=nice to have
- Return ONLY the JSON array, no other text"""


def parse_requirements(text: str, client: anthropic.Anthropic) -> list[ProcurementItem]:
    """Use Claude to extract a structured procurement list from requirements text.

    Raises:
        ValueError: if Claude returns unparseable JSON.
        anthropic.APIError: on API failures (after SDK retries).
    """
    logger.debug("Parsing requirements (%d chars)", len(text))

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=2000,
        messages=[{"role": "user", "content": PROMPT.format(requirements_text=text[:8000])}],
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw[raw.index("\n") + 1:]
    if raw.endswith("```"):
        raw = raw[:raw.rfind("```")]

    try:
        items_data: list[dict] = json.loads(raw.strip())
    except json.JSONDecodeError as exc:
        raise ValueError(f"Claude returned non-JSON: {raw[:200]!r}") from exc

    items = [
        ProcurementItem(
            name=str(d.get("name", "")),
            quantity=int(d.get("quantity", 1)),
            unit=str(d.get("unit", "units")),
            category=str(d.get("category", "Other")),
            estimated_budget_chf=float(d.get("estimated_budget_chf", 0)),
            priority=str(d.get("priority", "medium")),
            notes=str(d.get("notes", "")),
        )
        for d in items_data
    ]

    logger.info("Parsed %d procurement items", len(items))
    return items
