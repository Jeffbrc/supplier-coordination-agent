# Supplier Coordination & Lab Expansion Agent

An autonomous procurement agent built with Claude AI, following the
Agentforce architecture: **Trigger → Reason → Act → Escalate**.

## What it does

Automates the full procurement cycle for lab expansion:

1. **RFQ mode** — give it a plain-text list of what the lab needs. The agent structures the requirements, identifies the right suppliers, and drafts professional Request for Quote emails. Everything lands in Notion, ready for you to review and send.

2. **Compare mode** — drop supplier quote PDFs into `/quotes/`. The agent extracts prices, lead times, and payment terms from each one, compares them side by side, and writes a recommendation.

## Usage

```bash
# Generate RFQ emails from a requirements document
python agent.py rfq requirements.txt

# Compare supplier quotes (PDF files in /quotes/ folder)
python agent.py compare
```

## Real-world workflow

```
Lab manager writes requirements.txt
         ↓
agent.py rfq requirements.txt
         ↓ (30 seconds)
5 RFQ email drafts appear in Notion — one per supplier
         ↓
You review and send each email
         ↓
Suppliers reply with PDF quotes → drop into /quotes/
         ↓
agent.py compare
         ↓ (30 seconds)
Comparison report + VERDICT in Notion
         ↓
Place the order
         ↓
Invoice arrives → process with finance-invoice-agent
```

## Setup

```bash
# 1. Create and activate virtual environment
python3 -m venv venv
source venv/bin/activate   # macOS/Linux
venv\Scripts\activate      # Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment
cp .env.example .env
# Edit .env — add ANTHROPIC_API_KEY at minimum
```

## Notion integration (optional)

Set `NOTION_API_KEY` and `NOTION_SUPPLIER_DB_ID` in `.env` to push RFQ drafts
and comparison reports to a Notion database automatically.

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `ANTHROPIC_API_KEY` | Yes | Claude API key |
| `NOTION_API_KEY` | No | Notion integration token (`ntn_...`) |
| `NOTION_SUPPLIER_DB_ID` | No | Notion database ID for supplier coordination |
| `BUDGET_THRESHOLD_CHF` | No | Alert threshold in CHF (default: 10000) |

## Project structure

```
supplier-coordination-agent/
├── agent.py                  # Main orchestrator — rfq and compare modes
├── models.py                 # ProcurementItem, SupplierContact, Quote dataclasses
├── parse_requirements.py     # Text → structured procurement list
├── suggest_suppliers.py      # Claude identifies suppliers per item
├── draft_rfq.py              # Claude drafts professional RFQ emails
├── extract_quote.py          # pdfplumber + Claude extracts quote data from PDFs
├── compare_quotes.py         # Claude compares quotes and writes a VERDICT
├── log.py                    # Notion logging
├── sample_requirements.txt   # Example lab expansion requirements (for demo)
├── requirements.txt
├── .env.example
├── quotes/                   # Drop supplier quote PDFs here
└── processed/                # Processed PDFs moved here automatically
```
