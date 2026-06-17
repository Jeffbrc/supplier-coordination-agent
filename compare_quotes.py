"""
STEP 5 — COMPARE QUOTES
Claude compares all received quotes and produces a structured
recommendation with reasoning.
"""

import logging

import anthropic

from models import Quote

logger = logging.getLogger(__name__)

PROMPT = """You are a procurement analyst for a biotech startup (Adaptyv Bio SA, EPFL Lausanne).
Compare the following supplier quotes and recommend the best option.

Quotes received:
{quotes_summary}

Write a structured comparison covering:
1. RECOMMENDATION — which supplier and why (1-2 sentences, direct and specific)
2. PRICE COMPARISON — rank by total price CHF, note any significant differences
3. LEAD TIME — rank by lead time, flag anything over 30 days as a risk
4. TERMS — note any unusual payment terms or risks
5. RISK FLAGS — anything that should give us pause (e.g. short validity, upfront payment, no warranty mentioned)

Be direct. If one quote is clearly better, say so. If it's a trade-off, name it explicitly.
Tone: professional analyst, not a sales pitch.

End with a one-line VERDICT:
VERDICT: [Supplier name] — [price] — [lead time] days — [one-line reason]"""


def compare_quotes(quotes: list[Quote], client: anthropic.Anthropic) -> str:
    """Use Claude to compare quotes and generate a recommendation.

    Returns the full comparison report as plain text.
    Raises:
        ValueError: if fewer than 2 quotes are provided.
        anthropic.APIError: on API failures.
    """
    if len(quotes) < 2:
        # Single quote: still useful to summarise
        logger.info("Only 1 quote received — generating single-quote summary")

    quotes_summary = "\n\n".join(
        f"--- {q.supplier} ({q.file}) ---\n"
        f"Total price   : CHF {q.total_price_chf:,.2f} ({q.currency})\n"
        f"Unit price    : CHF {q.unit_price_chf:,.2f}\n"
        f"Lead time     : {q.lead_time_days} days\n"
        f"Payment terms : {q.payment_terms or 'Not specified'}\n"
        f"Quote validity: {q.validity_days} days\n"
        f"Item          : {q.item_description}\n"
        f"Notes         : {q.notes or 'None'}\n"
        f"Confidence    : {q.confidence}"
        for q in quotes
    )

    logger.debug("Comparing %d quotes", len(quotes))

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1000,
        messages=[{"role": "user", "content": PROMPT.format(quotes_summary=quotes_summary)}],
    )

    report = message.content[0].text.strip()
    logger.info("Quote comparison complete (%d quotes)", len(quotes))
    return report
