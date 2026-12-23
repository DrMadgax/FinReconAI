"""Synthetic Indian GST data generator for FinRecon AI.

Generates realistic Purchase Orders (POs), Goods Receipt Notes (GRNs),
Tax Invoices, and GSTR-2B JSON payloads containing intentional:
- Clean 3-way matches
- Price mismatches (Invoice unit price > PO unit price)
- Quantity mismatches (Invoice qty > GRN received qty)
- Duplicate invoices (same vendor GSTIN + invoice number)
- Blocked-credit mismatches under CGST Section 17(5)
- Missing in GSTR-2B mismatches

All monetary values and quantities are serialized as decimal strings
to preserve exact precision without floating-point rounding errors.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).parent / "data"


def generate_synthetic_dataset() -> dict[str, Any]:
    """Return a deterministic synthetic Indian GST reconciliation dataset."""
    buyer_gstin = "27AABCF1234K1Z5"  # Maharashtra buyer

    purchase_orders = [
        {
            "po_number": "PO-2026-1001",
            "po_date": "2026-11-01",
            "vendor_gstin": "27AADCB2230M1Z2",
            "vendor_name": "Bharat Precision Components Pvt Ltd",
            "items": [
                {
                    "sku": "CNC-BLT-01",
                    "description": "Industrial CNC Alloy Bolts (Box of 100)",
                    "hsn_sac": "7318",
                    "quantity": "50",
                    "unit_price": "1200.00",
                    "gst_rate": "18",
                }
            ],
        },
        {
            "po_number": "PO-2026-1002",
            "po_date": "2026-11-03",
            "vendor_gstin": "29AAACS4891E1Z8",
            "vendor_name": "Sahyadri Cloud & Infra Solutions",
            "items": [
                {
                    "sku": "SRV-RACK-U4",
                    "description": "Enterprise Server Rack Mounting Kits",
                    "hsn_sac": "8517",
                    "quantity": "10",
                    "unit_price": "15000.00",
                    "gst_rate": "18",
                }
            ],
        },
        {
            "po_number": "PO-2026-1003",
            "po_date": "2026-11-05",
            "vendor_gstin": "27AABCM9981L1Z9",
            "vendor_name": "Metro Packaging & Logistics LLP",
            "items": [
                {
                    "sku": "PKG-CTN-50",
                    "description": "Corrugated Export Cartons 5-Ply",
                    "hsn_sac": "4819",
                    "quantity": "200",
                    "unit_price": "85.00",
                    "gst_rate": "12",
                }
            ],
        },
        {
            "po_number": "PO-2026-1004",
            "po_date": "2026-11-08",
            "vendor_gstin": "27AAACR5055K1Z1",
            "vendor_name": "Royal Executive Hospitality Services",
            "items": [
                {
                    "sku": "CAT-EVT-01",
                    "description": "Annual Offsite Outdoor Catering & Buffet",
                    "hsn_sac": "996331",
                    "quantity": "1",
                    "unit_price": "80000.00",
                    "gst_rate": "5",
                }
            ],
        },
        {
            "po_number": "PO-2026-1005",
            "po_date": "2026-11-10",
            "vendor_gstin": "27AABCA7712Q1Z4",
            "vendor_name": "Apex Auto Care & Fleet Services",
            "items": [
                {
                    "sku": "VEH-SVC-09",
                    "description": "Director Passenger Sedan Servicing & Spare Parts",
                    "hsn_sac": "998714",
                    "quantity": "1",
                    "unit_price": "24000.00",
                    "gst_rate": "18",
                }
            ],
        },
        {
            "po_number": "PO-2026-1006",
            "po_date": "2026-11-11",
            "vendor_gstin": "27AABCK3341P1Z7",
            "vendor_name": "Kaveri Industrial Valves Pvt Ltd",
            "items": [
                {
                    "sku": "VLV-SS-25",
                    "description": "Stainless Steel Gate Valves 25mm",
                    "hsn_sac": "8481",
                    "quantity": "20",
                    "unit_price": "2500.00",
                    "gst_rate": "18",
                }
            ],
        },
    ]

    grns = [
        {
            "grn_number": "GRN-2026-5001",
            "grn_date": "2026-11-12",
            "po_number": "PO-2026-1001",
            "items": [{"sku": "CNC-BLT-01", "received_quantity": "50"}],
        },
        {
            "grn_number": "GRN-2026-5002",
            "grn_date": "2026-11-13",
            "po_number": "PO-2026-1002",
            "items": [{"sku": "SRV-RACK-U4", "received_quantity": "10"}],
        },
        {
            "grn_number": "GRN-2026-5003",
            "grn_date": "2026-11-14",
            "po_number": "PO-2026-1003",
            # Quantity mismatch: PO was 200, only 160 received in good condition
            "items": [{"sku": "PKG-CTN-50", "received_quantity": "160"}],
        },
        {
            "grn_number": "GRN-2026-5004",
            "grn_date": "2026-11-15",
            "po_number": "PO-2026-1004",
            "items": [{"sku": "CAT-EVT-01", "received_quantity": "1"}],
        },
        {
            "grn_number": "GRN-2026-5005",
            "grn_date": "2026-11-16",
            "po_number": "PO-2026-1005",
            "items": [{"sku": "VEH-SVC-09", "received_quantity": "1"}],
        },
        {
            "grn_number": "GRN-2026-5006",
            "grn_date": "2026-11-17",
            "po_number": "PO-2026-1006",
            "items": [{"sku": "VLV-SS-25", "received_quantity": "20"}],
        },
    ]

    invoices = [
        # 1. Clean 3-way match + GSTR-2B match
        {
            "invoice_id": "INV-REC-001",
            "invoice_number": "BPC/26-27/0412",
            "invoice_date": "2026-11-12",
            "po_number": "PO-2026-1001",
            "grn_number": "GRN-2026-5001",
            "vendor_gstin": "27AADCB2230M1Z2",
            "vendor_name": "Bharat Precision Components Pvt Ltd",
            "buyer_gstin": buyer_gstin,
            "items": [
                {
                    "sku": "CNC-BLT-01",
                    "description": "Industrial CNC Alloy Bolts (Box of 100)",
                    "hsn_sac": "7318",
                    "quantity": "50",
                    "unit_price": "1200.00",
                    "taxable_value": "60000.00",
                    "gst_rate": "18",
                    "cgst_amount": "5400.00",
                    "sgst_amount": "5400.00",
                    "igst_amount": "0.00",
                    "total_amount": "70800.00",
                }
            ],
        },
        # 2. Price mismatch: PO unit_price is 15000.00, Invoice bills 16800.00
        {
            "invoice_id": "INV-REC-002",
            "invoice_number": "SCI/26-27/0889",
            "invoice_date": "2026-11-13",
            "po_number": "PO-2026-1002",
            "grn_number": "GRN-2026-5002",
            "vendor_gstin": "29AAACS4891E1Z8",
            "vendor_name": "Sahyadri Cloud & Infra Solutions",
            "buyer_gstin": buyer_gstin,
            "items": [
                {
                    "sku": "SRV-RACK-U4",
                    "description": "Enterprise Server Rack Mounting Kits",
                    "hsn_sac": "8517",
                    "quantity": "10",
                    "unit_price": "16800.00",
                    "taxable_value": "168000.00",
                    "gst_rate": "18",
                    "cgst_amount": "0.00",
                    "sgst_amount": "0.00",
                    "igst_amount": "30240.00",
                    "total_amount": "198240.00",
                }
            ],
        },
        # 3. Quantity mismatch: GRN received 160, Invoice bills 200
        {
            "invoice_id": "INV-REC-003",
            "invoice_number": "MPL/26-27/1104",
            "invoice_date": "2026-11-14",
            "po_number": "PO-2026-1003",
            "grn_number": "GRN-2026-5003",
            "vendor_gstin": "27AABCM9981L1Z9",
            "vendor_name": "Metro Packaging & Logistics LLP",
            "buyer_gstin": buyer_gstin,
            "items": [
                {
                    "sku": "PKG-CTN-50",
                    "description": "Corrugated Export Cartons 5-Ply",
                    "hsn_sac": "4819",
                    "quantity": "200",
                    "unit_price": "85.00",
                    "taxable_value": "17000.00",
                    "gst_rate": "12",
                    "cgst_amount": "1020.00",
                    "sgst_amount": "1020.00",
                    "igst_amount": "0.00",
                    "total_amount": "19040.00",
                }
            ],
        },
        # 4. Duplicate invoice: exact same vendor_gstin + invoice_number as INV-REC-001
        {
            "invoice_id": "INV-REC-004",
            "invoice_number": "BPC/26-27/0412",
            "invoice_date": "2026-11-12",
            "po_number": "PO-2026-1001",
            "grn_number": "GRN-2026-5001",
            "vendor_gstin": "27AADCB2230M1Z2",
            "vendor_name": "Bharat Precision Components Pvt Ltd",
            "buyer_gstin": buyer_gstin,
            "items": [
                {
                    "sku": "CNC-BLT-01",
                    "description": "Industrial CNC Alloy Bolts (Box of 100)",
                    "hsn_sac": "7318",
                    "quantity": "50",
                    "unit_price": "1200.00",
                    "taxable_value": "60000.00",
                    "gst_rate": "18",
                    "cgst_amount": "5400.00",
                    "sgst_amount": "5400.00",
                    "igst_amount": "0.00",
                    "total_amount": "70800.00",
                }
            ],
        },
        # 5. Blocked-credit mismatch (Section 17(5)(b)(i)): Outdoor Catering
        {
            "invoice_id": "INV-REC-005",
            "invoice_number": "REH/26-27/0290",
            "invoice_date": "2026-11-15",
            "po_number": "PO-2026-1004",
            "grn_number": "GRN-2026-5004",
            "vendor_gstin": "27AAACR5055K1Z1",
            "vendor_name": "Royal Executive Hospitality Services",
            "buyer_gstin": buyer_gstin,
            "items": [
                {
                    "sku": "CAT-EVT-01",
                    "description": "Annual Offsite Outdoor Catering & Buffet",
                    "hsn_sac": "996331",
                    "quantity": "1",
                    "unit_price": "80000.00",
                    "taxable_value": "80000.00",
                    "gst_rate": "5",
                    "cgst_amount": "2000.00",
                    "sgst_amount": "2000.00",
                    "igst_amount": "0.00",
                    "total_amount": "84000.00",
                }
            ],
        },
        # 6. Blocked-credit mismatch (Section 17(5)(ab)): Passenger Sedan Servicing
        {
            "invoice_id": "INV-REC-006",
            "invoice_number": "AAC/26-27/0773",
            "invoice_date": "2026-11-16",
            "po_number": "PO-2026-1005",
            "grn_number": "GRN-2026-5005",
            "vendor_gstin": "27AABCA7712Q1Z4",
            "vendor_name": "Apex Auto Care & Fleet Services",
            "buyer_gstin": buyer_gstin,
            "items": [
                {
                    "sku": "VEH-SVC-09",
                    "description": "Director Passenger Sedan Servicing & Spare Parts",
                    "hsn_sac": "998714",
                    "quantity": "1",
                    "unit_price": "24000.00",
                    "taxable_value": "24000.00",
                    "gst_rate": "18",
                    "cgst_amount": "2160.00",
                    "sgst_amount": "2160.00",
                    "igst_amount": "0.00",
                    "total_amount": "28320.00",
                }
            ],
        },
        # 7. Missing in GSTR-2B mismatch: clean 3-way match, omitted from gstr2b["docdata"]["b2b"]
        {
            "invoice_id": "INV-REC-007",
            "invoice_number": "KIV/26-27/0521",
            "invoice_date": "2026-11-17",
            "po_number": "PO-2026-1006",
            "grn_number": "GRN-2026-5006",
            "vendor_gstin": "27AABCK3341P1Z7",
            "vendor_name": "Kaveri Industrial Valves Pvt Ltd",
            "buyer_gstin": buyer_gstin,
            "items": [
                {
                    "sku": "VLV-SS-25",
                    "description": "Stainless Steel Gate Valves 25mm",
                    "hsn_sac": "8481",
                    "quantity": "20",
                    "unit_price": "2500.00",
                    "taxable_value": "50000.00",
                    "gst_rate": "18",
                    "cgst_amount": "4500.00",
                    "sgst_amount": "4500.00",
                    "igst_amount": "0.00",
                    "total_amount": "59000.00",
                }
            ],
        },
    ]

    # GSTR-2B structure modeled after GSTN B2B auto-drafted ITC statement
    gstr2b = {
        "gstin": buyer_gstin,
        "rtnprd": "112026",
        "docdata": {
            "b2b": [
                {
                    "ctin": "27AADCB2230M1Z2",
                    "trdnm": "Bharat Precision Components Pvt Ltd",
                    "inv": [
                        {
                            "inum": "BPC/26-27/0412",
                            "dt": "12-11-2026",
                            "val": "70800.00",
                            "txval": "60000.00",
                            "cgst": "5400.00",
                            "sgst": "5400.00",
                            "igst": "0.00",
                            "itcavl": "Y",
                        }
                    ],
                },
                {
                    "ctin": "29AAACS4891E1Z8",
                    "trdnm": "Sahyadri Cloud & Infra Solutions",
                    "inv": [
                        {
                            "inum": "SCI/26-27/0889",
                            "dt": "13-11-2026",
                            "val": "198240.00",
                            "txval": "168000.00",
                            "cgst": "0.00",
                            "sgst": "0.00",
                            "igst": "30240.00",
                            "itcavl": "Y",
                        }
                    ],
                },
                {
                    "ctin": "27AABCM9981L1Z9",
                    "trdnm": "Metro Packaging & Logistics LLP",
                    "inv": [
                        {
                            "inum": "MPL/26-27/1104",
                            "dt": "14-11-2026",
                            "val": "19040.00",
                            "txval": "17000.00",
                            "cgst": "1020.00",
                            "sgst": "1020.00",
                            "igst": "0.00",
                            "itcavl": "Y",
                        }
                    ],
                },
                {
                    "ctin": "27AAACR5055K1Z1",
                    "trdnm": "Royal Executive Hospitality Services",
                    "inv": [
                        {
                            "inum": "REH/26-27/0290",
                            "dt": "15-11-2026",
                            "val": "84000.00",
                            "txval": "80000.00",
                            "cgst": "2000.00",
                            "sgst": "2000.00",
                            "igst": "0.00",
                            "itcavl": "Y",
                        }
                    ],
                },
                {
                    "ctin": "27AABCA7712Q1Z4",
                    "trdnm": "Apex Auto Care & Fleet Services",
                    "inv": [
                        {
                            "inum": "AAC/26-27/0773",
                            "dt": "16-11-2026",
                            "val": "28320.00",
                            "txval": "24000.00",
                            "cgst": "2160.00",
                            "sgst": "2160.00",
                            "igst": "0.00",
                            "itcavl": "Y",
                        }
                    ],
                },
            ]
        },
    }

    return {
        "purchase_orders": purchase_orders,
        "grns": grns,
        "invoices": invoices,
        "gstr2b": gstr2b,
    }


def write_synthetic_dataset(output_dir: Path = DATA_DIR) -> dict[str, Path]:
    """Generate and write synthetic GST JSON files to disk."""
    output_dir.mkdir(parents=True, exist_ok=True)
    dataset = generate_synthetic_dataset()
    written: dict[str, Path] = {}
    for key, payload in dataset.items():
        target = output_dir / f"{key}.json"
        target.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        written[key] = target
    return written


if __name__ == "__main__":
    files = write_synthetic_dataset()
    for name, path in files.items():
        print(f"Wrote {name}: {path}")
