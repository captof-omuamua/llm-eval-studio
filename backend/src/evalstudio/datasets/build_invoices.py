"""Build gst-invoice-extract-50.jsonl: 50 synthetic Indian GST invoices (seeded, no network).

All names, addresses and numbers are fictional; GSTINs are format-valid (correct state code and
check digit) but do not belong to real taxpayers. Synthetic data, no license restrictions.
Run:  uv run python -m evalstudio.datasets.build_invoices
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

OUT = Path(__file__).with_name("gst-invoice-extract-50.jsonl")
N = 50
SEED = 20260307

STATES = {  # code: (name, cities)
    "27": ("Maharashtra", ["Pune", "Mumbai", "Nashik", "Nagpur"]),
    "29": ("Karnataka", ["Bengaluru", "Mysuru", "Hubballi"]),
    "33": ("Tamil Nadu", ["Chennai", "Coimbatore", "Madurai"]),
    "07": ("Delhi", ["New Delhi"]),
    "24": ("Gujarat", ["Ahmedabad", "Surat", "Vadodara"]),
    "36": ("Telangana", ["Hyderabad", "Warangal"]),
    "19": ("West Bengal", ["Kolkata", "Howrah"]),
    "09": ("Uttar Pradesh", ["Lucknow", "Noida", "Kanpur"]),
    "08": ("Rajasthan", ["Jaipur", "Jodhpur"]),
    "32": ("Kerala", ["Kochi", "Thiruvananthapuram"]),
    "06": ("Haryana", ["Gurugram", "Faridabad"]),
}
CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
NAME_A = [
    "Shree",
    "Sai",
    "Bharat",
    "Om",
    "Lakshmi",
    "Ganesh",
    "Annapurna",
    "Vijay",
    "Kaveri",
    "Maruti",
    "Sunrise",
    "Prime",
    "Apex",
    "Nova",
    "Deccan",
    "Himalaya",
    "Konkan",
    "Malabar",
]
NAME_B = [
    "Traders",
    "Enterprises",
    "Industries",
    "Electricals",
    "Agro Foods",
    "Textiles",
    "Logistics",
    "Hardware",
    "Stationers",
    "Pharma",
    "Engineering Works",
    "Distributors",
    "Packaging",
    "Auto Components",
    "Infotech",
    "Steel",
]
SUFFIX = ["Pvt Ltd", "LLP", "& Co.", "Private Limited", ""]
ITEMS = [
    ("MS Steel Pipe 25mm", "7306", 640.0, 5),
    ("LED Panel Light 15W", "9405", 285.0, 18),
    ("A4 Copier Paper (ream)", "4802", 238.0, 12),
    ("Cotton Fabric (mtr)", "5208", 142.0, 5),
    ("Laptop Bag", "4202", 899.0, 18),
    ("Packed Basmati Rice 5kg", "1006", 560.0, 5),
    ("Server Rack Maintenance (AMC)", "9987", 12500.0, 18),
    ("Brake Pad Set", "8708", 1450.0, 28),
    ("Paracetamol 500mg (strip)", "3004", 22.0, 12),
    ("Corrugated Box 5-ply", "4819", 38.0, 12),
    ("Industrial Lubricant 20L", "2710", 3150.0, 18),
    ("Courier & Freight Charges", "9965", 4200.0, 18),
    ("Office Chair Ergonomic", "9401", 6900.0, 18),
    ("Copper Wire 2.5 sqmm (coil)", "8544", 2750.0, 18),
    ("Software Support Hours", "9983", 1800.0, 18),
    ("Safety Helmet", "6506", 325.0, 18),
]
STREETS = [
    "MG Road",
    "Industrial Estate, Phase 2",
    "Station Road",
    "Gandhi Nagar Main",
    "Ring Road",
    "Market Yard",
    "Old Mill Compound",
    "Nehru Place",
]


def gstin_check_digit(body14: str) -> str:
    total = 0
    for i, ch in enumerate(body14):
        v = CHARSET.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return CHARSET[(36 - total % 36) % 36]


def make_gstin(rng: random.Random, state_code: str) -> str:
    pan = (
        "".join(rng.choices("ABCDEFGHJKLMNPQRSTUVWXYZ", k=3))
        + rng.choice("CFHPT")
        + rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ")
        + f"{rng.randint(0, 9999):04d}"
        + rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ")
    )
    body = f"{state_code}{pan}{rng.choice('123456789')}Z"
    return body + gstin_check_digit(body)


def indian(amount: Decimal) -> str:
    """1234567.5 -> '12,34,567.50'"""
    s = f"{amount:.2f}"
    whole, frac = s.split(".")
    neg = whole.startswith("-")
    whole = whole.lstrip("-")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + whole + "." + frac


def money(rng: random.Random, amount: Decimal, style: int) -> str:
    n = indian(amount)
    return [n, f"Rs. {n}", f"₹{n}", f"INR {n}"][style % 4]


def fmt_date(d: date, style: int) -> str:
    return [
        d.strftime("%d/%m/%Y"),
        d.strftime("%d-%b-%Y"),
        f"{d.day} {d.strftime('%B %Y')}",
        d.strftime("%d-%m-%Y"),
    ][style % 4]


def ocr_noise(rng: random.Random, text: str, p: float) -> str:
    """Swap look-alike characters in non-key free text (names, addresses, descriptions)."""
    swaps = {"O": "0", "o": "0", "l": "1", "I": "1", "S": "5", "B": "8"}
    out = []
    for ch in text:
        out.append(swaps[ch] if ch in swaps and rng.random() < p else ch)
    return "".join(out)


def q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def company(rng: random.Random, state_code: str) -> tuple[str, str]:
    name = f"{rng.choice(NAME_A)} {rng.choice(NAME_B)} {rng.choice(SUFFIX)}".strip()
    state, cities = STATES[state_code]
    addr = (
        f"{rng.randint(1, 240)}, {rng.choice(STREETS)}, {rng.choice(cities)}, {state} - "
        f"{rng.randint(1, 8)}{rng.randint(0, 99999):05d}"
    )
    return name, addr


def build_one(rng: random.Random, i: int) -> dict:
    seller_state = rng.choice(list(STATES))
    inter = rng.random() < 0.4
    buyer_state = rng.choice([s for s in STATES if s != seller_state]) if inter else seller_state
    seller_name, seller_addr = company(rng, seller_state)
    buyer_name, buyer_addr = company(rng, buyer_state)
    seller_gstin, buyer_gstin = make_gstin(rng, seller_state), make_gstin(rng, buyer_state)
    d = date(2025, 4, 1) + timedelta(days=rng.randint(0, 560))
    inv_no = rng.choice(
        [
            f"INV/{d.year}-{(d.year + 1) % 100:02d}/{rng.randint(1, 9999):05d}",
            f"GST-{rng.randint(100, 99999)}",
            f"{d.year}/INV/{rng.randint(1, 999):04d}",
            f"TI{rng.randint(10000, 999999)}",
            f"{rng.choice('ABCDE')}{rng.randint(1, 99)}/{d.strftime('%y%m')}/{rng.randint(1, 500):03d}",
        ]
    )

    lines = []
    for _ in range(rng.randint(1, 4)):
        desc, hsn, base, rate = rng.choice(ITEMS)
        qty = rng.choice([1, 2, 5, 10, 24, 50, 100, 250]) if base < 1000 else rng.randint(1, 6)
        price = q2(Decimal(str(base)) * Decimal(str(round(rng.uniform(0.8, 1.35), 3))))
        lines.append((desc, hsn, qty, price, q2(price * qty), rate))
    taxable = sum((ln[4] for ln in lines), Decimal(0))
    rate = rng.choice([5, 12, 18, 18, 18, 28])
    if len(lines) == 1:
        rate = lines[0][5]
    if inter:
        igst = q2(taxable * rate / 100)
        tax_parts = [("IGST", Decimal(rate), igst)]
        total_tax = igst
    else:
        half = q2(taxable * Decimal(rate) / 200)
        tax_parts = [("CGST", Decimal(rate) / 2, half), ("SGST", Decimal(rate) / 2, half)]
        total_tax = half * 2
    exact_total = taxable + total_tax
    rounded = rng.random() < 0.3
    grand = Decimal(round(exact_total)) if rounded else exact_total
    round_off = grand - exact_total

    layout = rng.randrange(4)
    ms = rng.randrange(4)  # money style
    ds = rng.randrange(4)  # date style
    noise = rng.choice([0.0, 0.0, 0.15, 0.3])
    nz = lambda s: ocr_noise(rng, s, noise)  # noqa: E731

    lab_no = rng.choice(["Invoice No", "Inv. No.", "Bill No", "Tax Invoice Number", "Invoice #"])
    lab_dt = rng.choice(["Date", "Invoice Date", "Dated", "Inv Date"])
    lab_tx = rng.choice(
        ["Taxable Value", "Taxable Amount", "Total Taxable", "Sub Total (before tax)"]
    )
    lab_gt = rng.choice(
        ["Grand Total", "Total Amount", "Amount Payable", "Net Payable", "Invoice Total"]
    )
    lab_gs = rng.choice(["GSTIN", "GSTIN/UIN", "GST No.", "GST Reg. No."])

    def tax_lines() -> list[str]:
        return [f"{n} @ {r.normalize():f}%: {money(rng, a, ms)}" for n, r, a in tax_parts]

    item_rows = [
        f"{k + 1}. {nz(desc)} | HSN {hsn} | {qty} x {indian(price)} = {indian(amt)}"
        for k, (desc, hsn, qty, price, amt, _r) in enumerate(lines)
    ]
    L: list[str] = []
    if layout == 0:
        L += [
            "TAX INVOICE",
            nz(seller_name),
            nz(seller_addr),
            f"{lab_gs}: {seller_gstin}",
            "",
            f"{lab_no}: {inv_no}",
            f"{lab_dt}: {fmt_date(d, ds)}",
            "",
            "Bill To:",
            nz(buyer_name),
            nz(buyer_addr),
            f"{lab_gs}: {buyer_gstin}",
            "",
            *item_rows,
            "",
            f"{lab_tx}: {money(rng, taxable, ms)}",
            *tax_lines(),
        ]
        if rounded:
            L.append(f"Round off: {indian(round_off)}")
        L += [f"{lab_gt}: {money(rng, grand, ms)}", "E. & O.E."]
    elif layout == 1:
        L += [
            nz(seller_name).upper(),
            nz(seller_addr),
            f"{lab_gs} {seller_gstin}",
            f"{lab_no} {inv_no}    {lab_dt} {fmt_date(d, ds)}",
            "-" * 40,
            f"Buyer: {nz(buyer_name)} ({lab_gs} {buyer_gstin})",
            nz(buyer_addr),
            "-" * 40,
            *item_rows,
            "-" * 40,
            f"{lab_tx}  {money(rng, taxable, ms)}",
            *[t.replace(": ", "  ") for t in tax_lines()],
        ]
        if rounded:
            L.append(f"Rounding  {indian(round_off)}")
        L += [f"{lab_gt}  {money(rng, grand, ms)}"]
    elif layout == 2:
        L += [
            f"Sold by: {nz(seller_name)}",
            f"Address: {nz(seller_addr)}",
            f"{lab_gs}: {seller_gstin}",
            "",
            f"Billed to: {nz(buyer_name)}",
            f"Address: {nz(buyer_addr)}",
            f"{lab_gs}: {buyer_gstin}",
            "",
            f"{lab_dt}: {fmt_date(d, ds)}",
            f"{lab_no}: {inv_no}",
            "",
            "Description of goods/services:",
            *item_rows,
            "",
            "Tax summary",
            f"  {lab_tx} = {money(rng, taxable, ms)}",
            *["  " + t for t in tax_lines()],
            f"  Total Tax = {money(rng, total_tax, ms)}",
        ]
        if rounded:
            L.append(f"  Round off = {indian(round_off)}")
        L += [f"  {lab_gt} = {money(rng, grand, ms)}", "Declaration: goods sold are as per order."]
    else:
        L += [
            f"*** {nz(seller_name)} ***",
            f"{lab_gs}: {seller_gstin} | {nz(seller_addr)}",
            f"INVOICE  {lab_no.lower()}: {inv_no}  /  {lab_dt.lower()}: {fmt_date(d, ds)}",
            f"Customer: {nz(buyer_name)}, {nz(buyer_addr)}, {lab_gs.lower()}: {buyer_gstin}",
            "",
            *item_rows,
            "",
            f"{lab_tx.lower()}: {money(rng, taxable, ms)}",
            *tax_lines(),
            f"total GST: {money(rng, total_tax, ms)}",
        ]
        if rounded:
            L.append(f"rounded off: {indian(round_off)}")
        L += [f"{lab_gt.lower()}: {money(rng, grand, ms)}", "Thank you for your business!"]

    return {
        "idx": i,
        "input": {"document": "\n".join(L)},
        "expected": {
            "fields": {
                "invoice_number": inv_no,
                "invoice_date": d.isoformat(),
                "seller_gstin": seller_gstin,
                "buyer_gstin": buyer_gstin,
                "taxable_value": float(taxable),
                "total_tax": float(total_tax),
                "grand_total": float(grand),
            }
        },
        "meta": {
            "synthetic": True,
            "layout": layout,
            "intra_state": not inter,
            "ocr_noise": noise,
            "seed": SEED,
        },
    }


def main() -> None:
    rng = random.Random(SEED)
    with OUT.open("w", encoding="utf-8", newline="\n") as f:
        for i in range(N):
            f.write(json.dumps(build_one(rng, i), ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({N} items)")


if __name__ == "__main__":
    main()
