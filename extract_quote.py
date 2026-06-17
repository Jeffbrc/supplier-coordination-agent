"""
STEP 4 — EXTRACT QUOTE
Reads a supplier quote PDF and uses Claude to extract
pricing, lead time, and terms into a structured Quote object.
"""

import json
import logging

import anthropic
import pdfplumber

from models import Quote

logger = logging.getLogger(__name__)

PROMPT = """You are a procurement analyst for a biotech startup. Extract the key commercial
terms from this supplier quote document.

Quote text:
{quote_text}

Return ONLY this JSON structure:
{{
  "supplier": "supplier company name",
  "item_description": "what is being quoted (one sentence)",
  "unit_price_chf": 0.0,
  "total_price_chf": 0.0,
  "currency": "CHF or EUR or USD",
  "lead_time_days": 0,
  "payment_terms": "e.g. Net 30 or 50% upfront",
  "validity_days": 30,
  "notes": "any important conditions, exclusions, or remarks",
  "confidence": "high or medium or low"
}}

Rules:
- If prices are in EUR/USD, convert to CHF at approximate rate (EUR: x1.05, USD: x0.92) and note in currency field
- If lead time is given in weeks, convert to days (1 week = 7 days)
- If validity is not stated, default to 30
- confidence = your confidence in the extraction accuracy"""


def extract_text_from_pdf(pdf_path: str) -> str:
    """Extract raw text from a quote PDF."""
    text_parts: list[str] = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
    raw = "\n".join(text_parts)
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    return "\n".join(lines)


def extract_quote(pdf_path: str, client: anthropic.Anthropic) -> Quote:
    """Extract structured quote data from a supplier PDF.

    Raises:
        FileNotFoundError: if the PDF does not exist.
        ValueError: if Claude returns unparseable JSON or the PDF has no text.
        anthropic.APIError: on API failures.
    """
    import os
    file_name = os.path.basename(pdf_path)
    logger.debug("Extracting quote from %s", file_name)

    text = extract_text_from_pdf(pdf_path)
    if not text.strip():
        raise ValueError(f"No text found in quote PDF: {file_name}")

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=600,
        messages=[{"role": "user", "content": PROMPT.format(quote_text=text[:6000])}],
    )

    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw[raw.index("\n") + 1:]
    if raw.endswith("```"):
        raw = raw[:raw.rfind("```")]

    try:
        data = json.loads(raw.strip())
    except json.JSONDecodeError as exc:
        raise ValueError(f"Claude returned non-JSON for {file_name}: {raw[:200]!r}") from exc

    quote = Quote(
        supplier=str(data.get("supplier", file_name)),
        file=file_name,
        unit_price_chf=float(data.get("unit_price_chf", 0)),
        total_price_chf=float(data.get("total_price_chf", 0)),
        currency=str(data.get("currency", "CHF")),
        lead_time_days=int(data.get("lead_time_days", 0)),
        payment_terms=str(data.get("payment_terms", "")),
        validity_days=int(data.get("validity_days", 30)),
        item_description=str(data.get("item_description", "")),
        notes=str(data.get("notes", "")),
        confidence=str(data.get("confidence", "medium")),
    )

    logger.info("Extracted quote: %s — CHF %.2f, %d days lead time", quote.supplier, quote.total_price_chf, quote.lead_time_days)
    return quote
