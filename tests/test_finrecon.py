"""End-to-end tests for FinRecon AI."""

from __future__ import annotations

from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

from data_gen import generate_synthetic_dataset
from main import app
from rag import GSTRuleRetriever
from reconciler import MismatchType, ReconStatus, _d, reconcile_dataset


def test_decimal_helper_rejects_float() -> None:
    with pytest.raises(TypeError):
        _d(12.34)
    assert _d("1200.50") == Decimal("1200.50")


def test_reconciler_detects_all_mismatch_types() -> None:
    dataset = generate_synthetic_dataset()
    summary = reconcile_dataset(dataset)

    assert summary.total_invoices == 7
    assert summary.matched_count == 1
    assert summary.exception_count == 4
    assert summary.blocked_count == 2

    by_id = {r.invoice_id: r for r in summary.reports}
    assert by_id["INV-REC-001"].status == ReconStatus.MATCHED
    assert by_id["INV-REC-002"].exceptions[0].mismatch_type == MismatchType.PRICE_MISMATCH
    assert by_id["INV-REC-003"].exceptions[0].mismatch_type == MismatchType.QUANTITY_MISMATCH
    assert by_id["INV-REC-004"].exceptions[0].mismatch_type == MismatchType.DUPLICATE_INVOICE
    assert by_id["INV-REC-005"].status == ReconStatus.BLOCKED
    assert by_id["INV-REC-005"].exceptions[0].mismatch_type == MismatchType.BLOCKED_CREDIT_17_5
    assert by_id["INV-REC-006"].status == ReconStatus.BLOCKED
    assert by_id["INV-REC-006"].exceptions[0].mismatch_type == MismatchType.BLOCKED_CREDIT_17_5
    assert by_id["INV-REC-007"].status == ReconStatus.EXCEPTION
    assert by_id["INV-REC-007"].in_gstr2b is False
    assert by_id["INV-REC-007"].exceptions[0].mismatch_type == MismatchType.MISSING_IN_GSTR2B


def test_hybrid_rag_citations() -> None:
    retriever = GSTRuleRetriever()

    catering_hits = retriever.search("outdoor catering buffet 996331", top_k=2)
    assert len(catering_hits) == 2
    assert "17(5)(b)(i)" in catering_hits[0].citation

    car_hits = retriever.search("passenger sedan servicing repair 998714", top_k=2)
    assert len(car_hits) == 2
    assert "17(5)(a)" in car_hits[0].citation


def test_fastapi_endpoints_and_audit_trail() -> None:
    client = TestClient(app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["gst_rules_indexed"] == 7

    rules = client.get("/rules/search", params={"q": "club membership", "top_k": 2})
    assert rules.status_code == 200
    assert "17(5)(b)(ii)" in rules.json()["results"][0]["citation"]

    recon = client.post("/reconcile", json={})
    assert recon.status_code == 200
    body = recon.json()
    assert body["summary"]["total_invoices"] == 7
    assert len(body["vendor_followups"]) == 6
    assert len(body["audit_trail"]) == 8  # 1 extraction + 1 recon + 6 exception agent entries
    assert isinstance(body["summary"]["total_itc_at_risk"], str)
