# FinRecon AI

**An agentic Indian GST 3-way match & ITC reconciliation copilot that pairs deterministic `Decimal` math with hybrid Section 17(5) RAG and Gemini-drafted vendor follow-ups.**

## Architecture

```text
Extraction (data_gen.py)
        │
        ▼
Decimal 3-Way Match (reconciler.py: PO ↔ GRN ↔ Invoice ↔ GSTR-2B)
        │
        ▼
Hybrid RAG (rag.py: Qdrant :memory: + BM25 RRF over gst_section_17_5.json)
        │
        ▼
Exception Agent (graph.py: LangGraph + Gemini API via GEMINI_API_KEY)
        │
        ▼
FastAPI Audit-Trail JSON (main.py)
```

## Quickstart

```powershell
# 1. Install dependencies
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Configure API key (optional; falls back deterministically if unset)
Copy-Item .env.example .env
$env:GEMINI_API_KEY="your-gemini-api-key"

# 3. Generate synthetic PO / GRN / Invoice / GSTR-2B data (optional)
python data_gen.py

# 4. Run the API server
uvicorn main:app --reload --port 8000

# 5. Run reconciliation
curl -X POST http://127.0.0.1:8000/reconcile -H "Content-Type: application/json" -d "{}"

# 6. Run tests
pytest -v
```

## Sample Output (Section 17(5) Blocked Credit Caught)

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
