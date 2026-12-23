"""Deterministic 3-way match & GST reconciliation engine using Decimal.

Performs PO <-> GRN <-> Invoice <-> GSTR-2B reconciliation with zero
floating-point arithmetic and outputs structured Pydantic exception reports.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Annotated, Any

from pydantic import BaseModel, Field, PlainSerializer


def _fmt_qty(val: Decimal) -> str:
    """Format Decimal quantity cleanly without scientific notation."""
    return format(val.normalize(), "f")


def _parse_date(date_str: str) -> date | None:
    """Normalize YYYY-MM-DD (invoice) and DD-MM-YYYY (GSTR-2B) date strings."""
    cleaned = date_str.strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


DecimalStr = Annotated[
    Decimal,
    PlainSerializer(lambda v: str(v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), return_type=str),
]
QtyDecimal = Annotated[
    Decimal,
    PlainSerializer(_fmt_qty, return_type=str),
]

TWO_PLACES = Decimal("0.01")
HUNDRED = Decimal("100")

# Deterministic Section 17(5) HSN/SAC & keyword indicators
BLOCKED_HSN_SAC_PREFIXES = (
    "8703",    # Motor cars / passenger vehicles
    "998714",  # Maintenance & repair of motor vehicles
    "996331",  # Outdoor catering / restaurant services
    "996332",  # Catering services
    "996333",  # Event catering
    "999651",  # Club / fitness centre membership
    "9954",    # Works contract / construction of immovable property
)

BLOCKED_KEYWORDS = (
    "catering",
    "outdoor catering",
    "food",
    "beverages",
    "buffet",
    "passenger sedan",
    "passenger car",
    "motor vehicle",
    "car servicing",
    "club membership",
    "fitness centre",
    "gym",
    "personal consumption",
    "gift",
    "free sample",
)


def _d(val: Any) -> Decimal:
    """Safely parse any numeric/string value into Decimal without float."""
    if isinstance(val, Decimal):
        return val
    if isinstance(val, float):
        raise TypeError(f"Float values are forbidden in reconciler: {val!r}")
    return Decimal(str(val))


def _q2(val: Decimal) -> Decimal:
    """Quantize a Decimal to 2 decimal places using ROUND_HALF_UP."""
    return val.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


class MismatchType(str, Enum):
    PRICE_MISMATCH = "PRICE_MISMATCH"
    QUANTITY_MISMATCH = "QUANTITY_MISMATCH"
    DUPLICATE_INVOICE = "DUPLICATE_INVOICE"
    BLOCKED_CREDIT_17_5 = "BLOCKED_CREDIT_17_5"
    MISSING_IN_GSTR2B = "MISSING_IN_GSTR2B"
    MISSING_PO_OR_GRN = "MISSING_PO_OR_GRN"
    TAX_CALCULATION_MISMATCH = "TAX_CALCULATION_MISMATCH"


class ReconStatus(str, Enum):
    MATCHED = "MATCHED"
    EXCEPTION = "EXCEPTION"
    BLOCKED = "BLOCKED"


class LineItemException(BaseModel):
    sku: str
    description: str
    hsn_sac: str
    mismatch_type: MismatchType
    severity: str = Field(description="HIGH | MEDIUM | LOW")
    expected_value: str
    actual_value: str
    variance_amount: DecimalStr
    itc_at_risk: DecimalStr
    details: str


class InvoiceReconReport(BaseModel):
    invoice_id: str
    invoice_number: str
    invoice_date: str
    vendor_gstin: str
    vendor_name: str
    po_number: str
    grn_number: str
    status: ReconStatus
    in_gstr2b: bool
    invoice_total: DecimalStr
    total_tax: DecimalStr
    eligible_itc: DecimalStr
    itc_at_risk: DecimalStr
    exceptions: list[LineItemException] = Field(default_factory=list)


class ReconciliationSummary(BaseModel):
    total_invoices: int
    matched_count: int
    exception_count: int
    blocked_count: int
    total_invoiced_amount: DecimalStr
    total_eligible_itc: DecimalStr
    total_itc_at_risk: DecimalStr
    reports: list[InvoiceReconReport]


def _is_blocked_credit_17_5(hsn_sac: str, description: str) -> bool:
    """Check if an item triggers CGST Section 17(5) blocked-credit rules."""
    code = hsn_sac.strip()
    if any(code.startswith(prefix) for prefix in BLOCKED_HSN_SAC_PREFIXES):
        return True
    desc_lower = description.lower()
    return any(kw in desc_lower for kw in BLOCKED_KEYWORDS)


def _index_gstr2b(gstr2b: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    """Index GSTR-2B B2B invoices by (supplier_gstin, invoice_number)."""
    index: dict[tuple[str, str], dict[str, Any]] = {}
    for supplier in gstr2b.get("docdata", {}).get("b2b", []):
        ctin = supplier.get("ctin", "").strip().upper()
        for inv in supplier.get("inv", []):
            inum = inv.get("inum", "").strip()
            index[(ctin, inum)] = inv
    return index


def reconcile_dataset(dataset: dict[str, Any]) -> ReconciliationSummary:
    """Run deterministic 3-way match + GSTR-2B + Section 17(5) checks."""
    po_map = {po["po_number"]: po for po in dataset.get("purchase_orders", [])}
    grn_map = {grn["grn_number"]: grn for grn in dataset.get("grns", [])}
    gstr2b_index = _index_gstr2b(dataset.get("gstr2b", {}))

    seen_invoices: dict[tuple[str, str], str] = {}
    reports: list[InvoiceReconReport] = []

    total_invoiced = Decimal("0.00")
    total_eligible_itc = Decimal("0.00")
    total_itc_at_risk = Decimal("0.00")
    matched_count = 0
    exception_count = 0
    blocked_count = 0

    for inv in dataset.get("invoices", []):
        inv_id = inv["invoice_id"]
        inv_num = inv["invoice_number"]
        vendor_gstin = inv["vendor_gstin"].strip().upper()
        po_num = inv["po_number"]
        grn_num = inv["grn_number"]

        items = inv.get("items", [])
        inv_total = sum((_d(i["total_amount"]) for i in items), Decimal("0.00"))
        inv_tax = sum(
            (_d(i["cgst_amount"]) + _d(i["sgst_amount"]) + _d(i["igst_amount"]) for i in items),
            Decimal("0.00"),
        )
        total_invoiced += inv_total

        exceptions: list[LineItemException] = []
        gstr2b_inv = gstr2b_index.get((vendor_gstin, inv_num))
        in_gstr2b = gstr2b_inv is not None
        if gstr2b_inv is not None:
            inv_dt = _parse_date(inv["invoice_date"])
            gstr_dt = _parse_date(str(gstr2b_inv.get("dt", "")))
            if inv_dt is not None and gstr_dt is not None and inv_dt != gstr_dt:
                exceptions.append(
                    LineItemException(
                        sku="GSTR-2B-DATE",
                        description="Invoice date mismatch with GSTR-2B",
                        hsn_sac="N/A",
                        mismatch_type=MismatchType.MISSING_IN_GSTR2B,
                        severity="MEDIUM",
                        expected_value=inv_dt.isoformat(),
                        actual_value=gstr_dt.isoformat(),
                        variance_amount=Decimal("0.00"),
                        itc_at_risk=Decimal("0.00"),
                        details=(
                            f"Normalized invoice date ({inv_dt.isoformat()}) does not match "
                            f"GSTR-2B date ({gstr_dt.isoformat()})."
                        ),
                    )
                )

        # 1. Duplicate invoice check
        dup_key = (vendor_gstin, inv_num)
        if dup_key in seen_invoices:
            first_id = seen_invoices[dup_key]
            exceptions.append(
                LineItemException(
                    sku="INVOICE-HEADER",
                    description=f"Duplicate of {first_id}",
                    hsn_sac="N/A",
                    mismatch_type=MismatchType.DUPLICATE_INVOICE,
                    severity="HIGH",
                    expected_value=f"Unique invoice for {vendor_gstin}",
                    actual_value=f"{inv_num} (already booked as {first_id})",
                    variance_amount=_q2(inv_total),
                    itc_at_risk=_q2(inv_tax),
                    details=(
                        f"Invoice {inv_num} from GSTIN {vendor_gstin} was already processed "
                        f"under {first_id}. Duplicate ITC claim is disallowed."
                    ),
                )
            )
        else:
            seen_invoices[dup_key] = inv_id

        # 2. GSTR-2B presence check
        if not in_gstr2b:
            exceptions.append(
                LineItemException(
                    sku="GSTR-2B",
                    description="GSTR-2B Auto-Drafted Statement",
                    hsn_sac="N/A",
                    mismatch_type=MismatchType.MISSING_IN_GSTR2B,
                    severity="HIGH",
                    expected_value=f"Present in GSTR-2B for {vendor_gstin}",
                    actual_value="Not found in GSTR-2B",
                    variance_amount=_q2(inv_tax),
                    itc_at_risk=_q2(inv_tax),
                    details=(
                        f"Invoice {inv_num} is not reflected in GSTR-2B. "
                        "ITC cannot be availed under Section 16(2)(aa) until supplier files GSTR-1."
                    ),
                )
            )

        # 3. PO & GRN 3-way line-item matching
        po = po_map.get(po_num)
        grn = grn_map.get(grn_num)
        if po is None or grn is None:
            exceptions.append(
                LineItemException(
                    sku="DOC-LINK",
                    description="PO / GRN Reference",
                    hsn_sac="N/A",
                    mismatch_type=MismatchType.MISSING_PO_OR_GRN,
                    severity="HIGH",
                    expected_value=f"Valid PO ({po_num}) and GRN ({grn_num})",
                    actual_value=f"PO found={po is not None}, GRN found={grn is not None}",
                    variance_amount=_q2(inv_total),
                    itc_at_risk=_q2(inv_tax),
                    details="Missing Purchase Order or Goods Receipt Note for 3-way match.",
                )
            )
        else:
            po_items = {item["sku"]: item for item in po.get("items", [])}
            grn_items = {item["sku"]: item for item in grn.get("items", [])}

            for item in items:
                sku = item["sku"]
                desc = item["description"]
                hsn_sac = item["hsn_sac"]
                inv_qty = _d(item["quantity"])
                inv_price = _d(item["unit_price"])
                taxable_val = _d(item["taxable_value"])
                gst_rate = _d(item["gst_rate"])
                line_tax = _d(item["cgst_amount"]) + _d(item["sgst_amount"]) + _d(item["igst_amount"])

                # Tax math sanity check
                expected_taxable = _q2(inv_qty * inv_price)
                expected_tax = _q2(taxable_val * gst_rate / HUNDRED)
                if _q2(taxable_val) != expected_taxable or _q2(line_tax) != expected_tax:
                    exceptions.append(
                        LineItemException(
                            sku=sku,
                            description=desc,
                            hsn_sac=hsn_sac,
                            mismatch_type=MismatchType.TAX_CALCULATION_MISMATCH,
                            severity="MEDIUM",
                            expected_value=f"Taxable={expected_taxable}, Tax={expected_tax}",
                            actual_value=f"Taxable={_q2(taxable_val)}, Tax={_q2(line_tax)}",
                            variance_amount=_q2(abs(line_tax - expected_tax)),
                            itc_at_risk=_q2(abs(line_tax - expected_tax)),
                            details="Invoice line taxable value or GST amount does not match rate * value.",
                        )
                    )

                po_item = po_items.get(sku)
                if po_item is not None:
                    po_price = _d(po_item["unit_price"])
                    if inv_price != po_price:
                        price_diff = inv_price - po_price
                        base_var = _q2(abs(price_diff) * inv_qty)
                        tax_var = _q2(base_var * gst_rate / HUNDRED)
                        exceptions.append(
                            LineItemException(
                                sku=sku,
                                description=desc,
                                hsn_sac=hsn_sac,
                                mismatch_type=MismatchType.PRICE_MISMATCH,
                                severity="HIGH",
                                expected_value=str(_q2(po_price)),
                                actual_value=str(_q2(inv_price)),
                                variance_amount=base_var,
                                itc_at_risk=tax_var,
                                details=(
                                    f"Unit price billed ({_q2(inv_price)}) differs from PO "
                                    f"{po_num} unit price ({_q2(po_price)}) across {_fmt_qty(inv_qty)} units."
                                ),
                            )
                        )

                grn_item = grn_items.get(sku)
                if grn_item is not None:
                    grn_qty = _d(grn_item["received_quantity"])
                    if inv_qty > grn_qty:
                        qty_diff = inv_qty - grn_qty
                        base_var = _q2(qty_diff * inv_price)
                        tax_var = _q2(base_var * gst_rate / HUNDRED)
                        exceptions.append(
                            LineItemException(
                                sku=sku,
                                description=desc,
                                hsn_sac=hsn_sac,
                                mismatch_type=MismatchType.QUANTITY_MISMATCH,
                                severity="HIGH",
                                expected_value=_fmt_qty(grn_qty),
                                actual_value=_fmt_qty(inv_qty),
                                variance_amount=base_var,
                                itc_at_risk=tax_var,
                                details=(
                                    f"Billed quantity ({_fmt_qty(inv_qty)}) exceeds GRN {grn_num} "
                                    f"received quantity ({_fmt_qty(grn_qty)}). Short-receipt ITC disallowed "
                                    "under Section 16(2)(b)."
                                ),
                            )
                        )

                # 4. Blocked Credit Section 17(5) check
                if _is_blocked_credit_17_5(hsn_sac, desc):
                    exceptions.append(
                        LineItemException(
                            sku=sku,
                            description=desc,
                            hsn_sac=hsn_sac,
                            mismatch_type=MismatchType.BLOCKED_CREDIT_17_5,
                            severity="HIGH",
                            expected_value="Eligible business input (Non-17(5))",
                            actual_value=f"HSN/SAC {hsn_sac}: {desc}",
                            variance_amount=_q2(taxable_val),
                            itc_at_risk=_q2(line_tax),
                            details=(
                                f"Supply '{desc}' (HSN/SAC {hsn_sac}) falls under blocked credit "
                                "provisions of CGST Act Section 17(5). ITC must be reversed/ineligible."
                            ),
                        )
                    )

        # Aggregate ITC at risk for this invoice (capped at inv_tax)
        raw_risk = sum((ex.itc_at_risk for ex in exceptions), Decimal("0.00"))
        inv_itc_risk = min(_q2(raw_risk), _q2(inv_tax))
        inv_eligible_itc = _q2(inv_tax - inv_itc_risk)

        has_blocked = any(ex.mismatch_type == MismatchType.BLOCKED_CREDIT_17_5 for ex in exceptions)
        if not exceptions:
            status = ReconStatus.MATCHED
            matched_count += 1
        elif has_blocked:
            status = ReconStatus.BLOCKED
            blocked_count += 1
        else:
            status = ReconStatus.EXCEPTION
            exception_count += 1

        total_eligible_itc += inv_eligible_itc
        total_itc_at_risk += inv_itc_risk

        reports.append(
            InvoiceReconReport(
                invoice_id=inv_id,
                invoice_number=inv_num,
                invoice_date=inv["invoice_date"],
                vendor_gstin=vendor_gstin,
                vendor_name=inv["vendor_name"],
                po_number=po_num,
                grn_number=grn_num,
                status=status,
                in_gstr2b=in_gstr2b,
                invoice_total=_q2(inv_total),
                total_tax=_q2(inv_tax),
                eligible_itc=inv_eligible_itc,
                itc_at_risk=inv_itc_risk,
                exceptions=exceptions,
            )
        )

    return ReconciliationSummary(
        total_invoices=len(reports),
        matched_count=matched_count,
        exception_count=exception_count,
        blocked_count=blocked_count,
        total_invoiced_amount=_q2(total_invoiced),
        total_eligible_itc=_q2(total_eligible_itc),
        total_itc_at_risk=_q2(total_itc_at_risk),
        reports=reports,
    )
