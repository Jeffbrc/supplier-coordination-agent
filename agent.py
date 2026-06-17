"""
Supplier Coordination & Lab Expansion Agent
============================================
Agentforce-style autonomous agent for procurement coordination.

Architecture:
  TRIGGER   → requirements file (rfq mode) or /quotes/ folder (compare mode)
  REASON    → Claude structures items, identifies suppliers, drafts emails, compares quotes
  ACT       → Saves RFQ drafts + comparison reports to Notion
  ESCALATE  → Flags missing quotes, over-budget items, long lead times

Usage:
  python agent.py rfq requirements.txt      # generate RFQ drafts from requirements
  python agent.py compare                   # compare all PDFs in /quotes/ folder
"""

import logging
import os
import shutil
import sys
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from compare_quotes import compare_quotes
from draft_rfq import draft_rfq_email, rfq_subject
from extract_quote import extract_quote
from log import log_comparison_to_notion, log_rfq_to_notion
from models import ProcurementItem, Quote
from parse_requirements import parse_requirements
from suggest_suppliers import suggest_suppliers

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(name)s — %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)

QUOTES_DIR = Path(__file__).parent / "quotes"
PROCESSED_DIR = Path(__file__).parent / "processed"
THRESHOLD_CHF = float(os.environ.get("BUDGET_THRESHOLD_CHF", 10_000))


# ── Mode 1: RFQ ───────────────────────────────────────────────────────────────

def run_rfq(requirements_path: Path, client: anthropic.Anthropic) -> None:
    """Parse requirements, identify suppliers, draft RFQ emails, log to Notion."""
    print(f"\n{'━' * 55}")
    print(f"📋 RFQ MODE — {requirements_path.name}")
    print("━" * 55)

    # TRIGGER
    print("\n  [1/4] Reading requirements...")
    try:
        text = requirements_path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"  ✗ Could not read file: {exc}")
        return

    # REASON — parse items
    print("  [2/4] Structuring procurement list with Claude...")
    try:
        items: list[ProcurementItem] = parse_requirements(text, client)
    except (ValueError, anthropic.APIError) as exc:
        print(f"  ✗ Failed to parse requirements: {exc}")
        return

    total_budget = sum(i.estimated_budget_chf for i in items)
    high_priority = [i for i in items if i.priority == "high"]

    print(f"\n  Found {len(items)} items  |  Total est. budget: CHF {total_budget:,.0f}")
    print(f"  High priority: {len(high_priority)}  |  Items:\n")
    for item in items:
        icon = "🔴" if item.priority == "high" else "🟡" if item.priority == "medium" else "🟢"
        print(f"    {icon} {item.name}  ×{item.quantity} {item.unit}  — CHF {item.estimated_budget_chf:,.0f}")

    # ESCALATE — budget check
    if total_budget > THRESHOLD_CHF:
        print(f"\n  ⚠  Total estimated budget CHF {total_budget:,.0f} exceeds threshold of CHF {THRESHOLD_CHF:,.0f}")
        print(f"     Proceeding — all RFQs will be flagged for budget review in Notion.")

    # REASON — identify suppliers
    print(f"\n  [3/4] Identifying suppliers with Claude...")
    try:
        suppliers = suggest_suppliers(items, client)
    except (ValueError, anthropic.APIError) as exc:
        print(f"  ✗ Failed to identify suppliers: {exc}")
        return

    print(f"  Found {len(suppliers)} supplier(s):")
    for s in suppliers:
        print(f"    • {s.company} ({s.contact_email}) — covers: {', '.join(s.items[:3])}")

    # ACT — draft + log RFQs
    print(f"\n  [4/4] Drafting RFQ emails and logging to Notion...")
    for supplier in suppliers:
        print(f"\n  📧 {supplier.company}...")
        try:
            body = draft_rfq_email(supplier, items, client)
            subject = rfq_subject(supplier)
        except anthropic.APIError as exc:
            print(f"    ✗ Draft failed: {exc}")
            continue

        notion_ok = log_rfq_to_notion(supplier, items, subject, body)
        if not notion_ok:
            # Fallback: save to file
            safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in supplier.company)
            out_file = Path(__file__).parent / f"rfq_{safe_name}.txt"
            out_file.write_text(f"Subject: {subject}\n\n{body}", encoding="utf-8")
            print(f"    ✓ Saved to {out_file.name} (Notion not configured)")

    print(f"\n{'━' * 55}")
    print(f"✅ RFQ mode complete — {len(suppliers)} draft(s) ready in Notion")
    print(f"   Review each page, then send the email to the supplier.")
    print("━" * 55)


# ── Mode 2: Compare quotes ────────────────────────────────────────────────────

def run_compare(client: anthropic.Anthropic) -> None:
    """Extract all PDFs in /quotes/, compare them, push report to Notion."""
    print(f"\n{'━' * 55}")
    print(f"📊 COMPARE MODE — {QUOTES_DIR}")
    print("━" * 55)

    pdf_files = sorted(QUOTES_DIR.glob("*.pdf"))
    if not pdf_files:
        print(f"  ✗ No PDF files found in {QUOTES_DIR}")
        print(f"    Drop supplier quote PDFs into /quotes/ and run again.")
        return

    print(f"\n  [1/3] Found {len(pdf_files)} quote(s) to process:")
    for f in pdf_files:
        print(f"    • {f.name}")

    # REASON — extract each quote
    print(f"\n  [2/3] Extracting quote data with Claude...")
    quotes: list[Quote] = []
    failed: list[str] = []

    for pdf_path in pdf_files:
        print(f"    {pdf_path.name}... ", end="", flush=True)
        try:
            quote = extract_quote(str(pdf_path), client)
            quotes.append(quote)
            print(f"CHF {quote.total_price_chf:,.2f}  |  {quote.lead_time_days}d  ✓")
        except (ValueError, OSError) as exc:
            print(f"✗ {exc}")
            failed.append(pdf_path.name)

    if not quotes:
        print(f"\n  ✗ No quotes could be extracted. Check PDF files.")
        return

    if failed:
        print(f"\n  ⚠  {len(failed)} file(s) failed extraction: {', '.join(failed)}")

    # ESCALATE — flag long lead times or low-confidence extractions
    long_lead = [q for q in quotes if q.lead_time_days > 30]
    low_conf = [q for q in quotes if q.confidence == "low"]
    if long_lead:
        print(f"\n  ⚠  Long lead time (>30 days): {', '.join(q.supplier for q in long_lead)}")
    if low_conf:
        print(f"  ⚠  Low-confidence extraction: {', '.join(q.supplier for q in low_conf)} — verify manually")

    # REASON — compare
    print(f"\n  [3/3] Comparing quotes with Claude...")
    try:
        report = compare_quotes(quotes, client)
    except anthropic.APIError as exc:
        print(f"  ✗ Comparison failed: {exc}")
        return

    # ACT — log to Notion
    print()
    notion_ok = log_comparison_to_notion(quotes, report)
    if not notion_ok:
        out_file = Path(__file__).parent / "quote_comparison.txt"
        out_file.write_text(report, encoding="utf-8")
        print(f"  ✓ Saved to {out_file.name} (Notion not configured)")

    # Move processed PDFs
    PROCESSED_DIR.mkdir(exist_ok=True)
    for pdf_path in pdf_files:
        shutil.move(str(pdf_path), str(PROCESSED_DIR / pdf_path.name))
    print(f"  ✓ Moved {len(pdf_files)} PDF(s) to /processed/")

    # Print verdict
    for line in report.splitlines():
        if line.strip().startswith("VERDICT:"):
            print(f"\n  {line.strip()}")
            break

    print(f"\n{'━' * 55}")
    print(f"✅ Compare mode complete — report saved to Notion")
    print("━" * 55)


# ── Entry point ───────────────────────────────────────────────────────────────

def main() -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("✗ ANTHROPIC_API_KEY not set. Copy .env.example to .env and add your key.")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key, max_retries=3)

    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    mode = sys.argv[1].lower()

    if mode == "rfq":
        if len(sys.argv) < 3:
            print("✗ Usage: python agent.py rfq <requirements_file>")
            sys.exit(1)
        req_path = Path(sys.argv[2])
        if not req_path.exists():
            print(f"✗ File not found: {req_path}")
            sys.exit(1)
        run_rfq(req_path, client)

    elif mode == "compare":
        QUOTES_DIR.mkdir(exist_ok=True)
        run_compare(client)

    else:
        print(f"✗ Unknown mode '{mode}'. Use: rfq <file>  |  compare")
        sys.exit(1)


if __name__ == "__main__":
    main()
