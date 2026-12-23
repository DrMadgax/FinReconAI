# FinRecon AI

An agentic Indian GST 3-way match & ITC reconciliation copilot that pairs deterministic `Decimal` math with hybrid Section 17(5) RAG and Gemini-drafted vendor follow-ups.

## Architecture

```mermaid
flowchart LR
    A["Extraction<br/>(data_gen.py)"] --> B["Deterministic Decimal<br/>3-Way Match<br/>(reconciler.py)"]
    B --> C["Hybrid RAG<br/>Qdrant (:memory:) + BM25<br/>(rag.py)"]
    C --> D["Exception Agent<br/>LangGraph + Gemini API<br/>(graph.py)"]
    D --> E["FastAPI Audit-Trail JSON<br/>(main.py)"]
```

## Setup & Run Commands

```powershell
# 1. Create virtual environment & install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Configure Gemini API key (optional; uses deterministic fallback if unset)
Copy-Item .env.example .env
$env:GEMINI_API_KEY="your-gemini-api-key"

# 3. Run automated tests
.\.venv\Scripts\python.exe -m pytest -v

# 4. Launch FastAPI server
.\.venv\Scripts\uvicorn.exe main:app --reload --port 8000
```

Interactive Swagger UI is available at `http://127.0.0.1:8000/docs`.

### Key Endpoints
- `GET /health` — Service health, rule count, and Gemini key status.
- `POST /generate-sample` — Generate synthetic PO, GRN, Invoice, and GSTR-2B JSON payloads.
- `POST /reconcile` — Run the full LangGraph workflow and return audit-trail JSON.
- `GET /rules/search?q=...&top_k=3` — Hybrid Qdrant + BM25 search over `gst_section_17_5.json`.

## Sample Output (Caught Section 17(5) Mismatch)

```json
{
  "invoice_id": "INV-REC-005",
  "invoice_number": "REH/26-27/0290",
  "vendor_gstin": "27AAACR5055K1Z1",
  "vendor_name": "Royal Executive Hospitality Services",
  "status": "BLOCKED",
  "action_type": "INTERNAL_ITC_BLOCK_AND_REVERSAL",
  "draft_message": "Internal Tax Hold — Invoice REH/26-27/0290 from Royal Executive Hospitality Services (GSTIN 27AAACR5055K1Z1): ITC of INR 4000.00 is blocked/ineligible. Findings: BLOCKED_CREDIT_17_5 (Supply 'Annual Offsite Outdoor Catering & Buffet' (HSN/SAC 996331) falls under blocked credit provisions of CGST Act Section 17(5). ITC must be reversed/ineligible.). Statutory basis: Section 17(5)(b)(i), Central Goods and Services Tax (CGST) Act, 2017. Action: Book GST component as expense / reverse in GSTR-3B.",
  "citations": [
    {
      "rule_id": "cgst_17_5_b_i",
      "section": "CGST Act, 2017 - Section 17(5)(b)(i)",
      "citation": "Section 17(5)(b)(i), Central Goods and Services Tax (CGST) Act, 2017"
    }
  ]
}
```

## License

MIT License — Copyright (c) 2026 Harshul Raina. See [LICENSE](LICENSE).
