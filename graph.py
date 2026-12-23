"""LangGraph workflow connecting extraction, deterministic reconciliation, and Gemini exception handling."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, TypedDict

from google import genai
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from data_gen import generate_synthetic_dataset
from rag import GSTRuleRetriever, RuleCitation
from reconciler import InvoiceReconReport, ReconStatus, ReconciliationSummary, reconcile_dataset


class VendorFollowupDraft(BaseModel):
    invoice_id: str
    invoice_number: str
    vendor_gstin: str
    vendor_name: str
    status: str
    action_type: str
    draft_message: str
    citations: list[RuleCitation] = Field(default_factory=list)
    llm_mode: str = Field(description="'gemini' or 'deterministic_fallback'")


class ReconGraphState(TypedDict, total=False):
    raw_dataset: dict[str, Any] | None
    dataset: dict[str, Any]
    summary: dict[str, Any]
    followups: list[dict[str, Any]]
    audit_trail: list[dict[str, Any]]


_RETRIEVER: GSTRuleRetriever | None = None


def _get_retriever() -> GSTRuleRetriever:
    global _RETRIEVER
    if _RETRIEVER is None:
        _RETRIEVER = GSTRuleRetriever()
    return _RETRIEVER


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def extract_node(state: ReconGraphState) -> ReconGraphState:
    """Extract and normalize PO, GRN, Invoice, and GSTR-2B payloads."""
    raw = state.get("raw_dataset")
    source = "request_payload"
    if not raw:
        raw = generate_synthetic_dataset()
        source = "synthetic_data_gen"

    dataset = {
        "purchase_orders": raw.get("purchase_orders", []),
        "grns": raw.get("grns", []),
        "invoices": raw.get("invoices", []),
        "gstr2b": raw.get("gstr2b", {}),
    }

    audit = list(state.get("audit_trail", []))
    audit.append(
        {
            "timestamp": _utc_now(),
            "stage": "extraction",
            "source": source,
            "counts": {
                "purchase_orders": len(dataset["purchase_orders"]),
                "grns": len(dataset["grns"]),
                "invoices": len(dataset["invoices"]),
                "gstr2b_suppliers": len(dataset["gstr2b"].get("docdata", {}).get("b2b", [])),
            },
        }
    )
    return {"dataset": dataset, "audit_trail": audit}


def reconcile_node(state: ReconGraphState) -> ReconGraphState:
    """Run deterministic Decimal 3-way match & GST reconciliation."""
    summary: ReconciliationSummary = reconcile_dataset(state["dataset"])
    summary_dict = summary.model_dump(mode="json")

    audit = list(state.get("audit_trail", []))
    audit.append(
        {
            "timestamp": _utc_now(),
            "stage": "deterministic_reconciliation",
            "total_invoices": summary.total_invoices,
            "matched_count": summary.matched_count,
            "exception_count": summary.exception_count,
            "blocked_count": summary.blocked_count,
            "total_itc_at_risk": str(summary.total_itc_at_risk),
        }
    )
    return {"summary": summary_dict, "audit_trail": audit}


def _build_query_for_report(report: dict[str, Any]) -> str:
    """Build a focused RAG query avoiding generic boilerplate that skews BM25."""
    parts: list[str] = []
    for ex in report.get("exceptions", []):
        mtype = ex.get("mismatch_type", "")
        if mtype == "BLOCKED_CREDIT_17_5":
            parts.extend([ex.get("hsn_sac", ""), ex.get("description", "")])
        else:
            parts.extend([mtype.replace("_", " "), "gstr-2b grn shortage duplicate"])
    return " ".join(p for p in parts if p and p != "N/A")


def _draft_with_gemini(
    report: dict[str, Any],
    citations: list[RuleCitation],
    api_key: str,
) -> tuple[str, str]:
    """Use Gemini API to draft a concise vendor follow-up or internal ITC block notice."""
    citation_block = "\n".join(
        f"- {c.citation}: {c.rule_text}" for c in citations
    )
    exceptions_block = "\n".join(
        f"- [{ex['mismatch_type']}] {ex['description']} (HSN/SAC {ex['hsn_sac']}): "
        f"Expected={ex['expected_value']}, Actual={ex['actual_value']}, "
        f"ITC at risk=INR {ex['itc_at_risk']}. {ex['details']}"
        for ex in report.get("exceptions", [])
    )

    prompt = (
        "You are FinRecon AI, an Indian GST reconciliation copilot.\n"
        "Draft a concise, professional follow-up message (under 140 words) for the finance/tax team "
        "or vendor based on the deterministic reconciliation exceptions below.\n"
        "Always cite the exact GST Act section(s) provided and state the exact INR ITC at risk.\n\n"
        f"Invoice: {report['invoice_number']} (ID: {report['invoice_id']})\n"
        f"Vendor: {report['vendor_name']} (GSTIN: {report['vendor_gstin']})\n"
        f"Status: {report['status']} | Total ITC at Risk: INR {report['itc_at_risk']}\n"
        f"Exceptions:\n{exceptions_block}\n\n"
        f"Relevant GST Rules:\n{citation_block}\n"
    )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    text = (response.text or "").strip()
    if not text:
        raise ValueError("Empty response from Gemini API")
    return text, "gemini"


def _draft_fallback(report: dict[str, Any], citations: list[RuleCitation]) -> tuple[str, str]:
    """Deterministic fallback template when GEMINI_API_KEY is unset or unavailable."""
    ex_lines = "; ".join(
        f"{ex['mismatch_type']} ({ex['details']})" for ex in report.get("exceptions", [])
    )
    cite_str = "; ".join(c.citation for c in citations) if citations else "CGST Act, 2017"
    if report["status"] == ReconStatus.BLOCKED.value:
        msg = (
            f"Internal Tax Hold — Invoice {report['invoice_number']} from {report['vendor_name']} "
            f"(GSTIN {report['vendor_gstin']}): ITC of INR {report['itc_at_risk']} is blocked/ineligible. "
            f"Findings: {ex_lines}. Statutory basis: {cite_str}. "
            "Action: Book GST component as expense / reverse in GSTR-3B."
        )
    else:
        msg = (
            f"Dear {report['vendor_name']} Team, regarding Invoice {report['invoice_number']} "
            f"(GSTIN {report['vendor_gstin']}, PO {report['po_number']}), our 3-way reconciliation "
            f"flagged: {ex_lines}. ITC of INR {report['itc_at_risk']} is currently on hold. "
            f"Please issue a Credit Note / amended invoice or confirm GSTR-1 filing. "
            f"Reference: {cite_str}."
        )
    return msg, "deterministic_fallback"


def exception_agent_node(state: ReconGraphState) -> ReconGraphState:
    """Enrich exceptions with hybrid RAG citations and draft vendor follow-ups via Gemini."""
    summary = state["summary"]
    retriever = _get_retriever()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    followups: list[dict[str, Any]] = []
    audit = list(state.get("audit_trail", []))

    for report in summary.get("reports", []):
        if report["status"] == ReconStatus.MATCHED.value:
            continue

        query = _build_query_for_report(report)
        citations = retriever.search(query, top_k=2)

        llm_error: str | None = None
        if api_key:
            try:
                draft_text, llm_mode = _draft_with_gemini(report, citations, api_key)
            except Exception as exc:
                llm_error = str(exc)
                draft_text, llm_mode = _draft_fallback(report, citations)
        else:
            draft_text, llm_mode = _draft_fallback(report, citations)

        action_type = (
            "INTERNAL_ITC_BLOCK_AND_REVERSAL"
            if report["status"] == ReconStatus.BLOCKED.value
            else "VENDOR_FOLLOWUP_AND_HOLD"
        )

        draft = VendorFollowupDraft(
            invoice_id=report["invoice_id"],
            invoice_number=report["invoice_number"],
            vendor_gstin=report["vendor_gstin"],
            vendor_name=report["vendor_name"],
            status=report["status"],
            action_type=action_type,
            draft_message=draft_text,
            citations=citations,
            llm_mode=llm_mode,
        )
        followups.append(draft.model_dump(mode="json"))

        audit_entry: dict[str, Any] = {
            "timestamp": _utc_now(),
            "stage": "exception_handling_agent",
            "invoice_id": report["invoice_id"],
            "action_type": action_type,
            "llm_mode": llm_mode,
            "citations_used": [c.citation for c in citations],
        }
        if llm_error:
            audit_entry["gemini_fallback_reason"] = llm_error
        audit.append(audit_entry)

    return {"followups": followups, "audit_trail": audit}


def build_recon_graph():
    """Compile the LangGraph StateGraph for FinRecon AI."""
    builder = StateGraph(ReconGraphState)
    builder.add_node("extract", extract_node)
    builder.add_node("reconcile", reconcile_node)
    builder.add_node("exception_agent", exception_agent_node)

    builder.add_edge(START, "extract")
    builder.add_edge("extract", "reconcile")
    builder.add_edge("reconcile", "exception_agent")
    builder.add_edge("exception_agent", END)
    return builder.compile()


_COMPILED_GRAPH = build_recon_graph()


def run_reconciliation_workflow(raw_dataset: dict[str, Any] | None = None) -> dict[str, Any]:
    """Execute the full FinRecon AI workflow and return audit-ready output."""
    result = _COMPILED_GRAPH.invoke({"raw_dataset": raw_dataset, "audit_trail": []})
    return {
        "summary": result["summary"],
        "vendor_followups": result["followups"],
        "audit_trail": result["audit_trail"],
    }
