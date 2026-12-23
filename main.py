"""FastAPI service exposing FinRecon AI GST 3-way match & audit-trail endpoints."""

from __future__ import annotations

import os
from typing import Any

from fastapi import FastAPI, Query
from pydantic import BaseModel, Field

from data_gen import generate_synthetic_dataset, write_synthetic_dataset
from graph import run_reconciliation_workflow
from rag import GSTRuleRetriever


app = FastAPI(
    title="FinRecon AI",
    description="Agentic Indian GST 3-way match & reconciliation copilot",
    version="0.1.0",
)

_retriever = GSTRuleRetriever()


class ReconcileRequest(BaseModel):
    purchase_orders: list[dict[str, Any]] | None = Field(default=None)
    grns: list[dict[str, Any]] | None = Field(default=None)
    invoices: list[dict[str, Any]] | None = Field(default=None)
    gstr2b: dict[str, Any] | None = Field(default=None)


@app.get("/health")
def health() -> dict[str, Any]:
    """Return service health and runtime configuration status."""
    return {
        "status": "ok",
        "gemini_api_key_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
        "gst_rules_indexed": len(_retriever.rules),
    }


@app.post("/generate-sample")
def generate_sample(persist: bool = Query(default=False, description="Write JSON files to data/")) -> dict[str, Any]:
    """Generate synthetic Indian GST POs, GRNs, Invoices, and GSTR-2B JSON."""
    if persist:
        written = write_synthetic_dataset()
        return {
            "persisted_files": {k: str(v) for k, v in written.items()},
            "dataset": generate_synthetic_dataset(),
        }
    return {"dataset": generate_synthetic_dataset()}


@app.post("/reconcile")
def reconcile(payload: ReconcileRequest | None = None) -> dict[str, Any]:
    """Run the LangGraph 3-way match, Section 17(5) RAG, and exception agent workflow."""
    raw_dataset: dict[str, Any] | None = None
    if payload is not None and any(
        [payload.purchase_orders, payload.grns, payload.invoices, payload.gstr2b]
    ):
        raw_dataset = {
            "purchase_orders": payload.purchase_orders or [],
            "grns": payload.grns or [],
            "invoices": payload.invoices or [],
            "gstr2b": payload.gstr2b or {},
        }
    return run_reconciliation_workflow(raw_dataset)


@app.get("/rules/search")
def search_rules(
    q: str = Query(..., min_length=1, description="Query for GST Section 17(5) / ITC rules"),
    top_k: int = Query(default=3, ge=1, le=7),
) -> dict[str, Any]:
    """Search Indian GST Section 17(5) ITC rules using Qdrant + BM25 hybrid search."""
    hits = _retriever.search(q, top_k=top_k)
    return {
        "query": q,
        "results": [h.model_dump(mode="json") for h in hits],
    }
