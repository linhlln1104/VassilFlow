"""Hard made-up requests with hidden, deterministic scorers (0-100) for the Harness2 quality measurement.

usage: python h2q.py selftest [KEY] | seeds KEY DIR | show KEY | score KEY USER_DATA | hash
Nothing of this file is ever copied into a thread: a thread gets only Task.files and Task.prompt.
All names, companies and figures are invented.
"""

# The data and the texts are pinned by their digest, so their lines stay as they are.
# ruff: noqa: E501, E731, E741, F841

from __future__ import annotations

import ast
import csv
import datetime as dt
import hashlib
import io
import json
import math
import random
import re
import subprocess as sp
import sys
import tempfile
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP
from decimal import Decimal as D
from pathlib import Path

OUT = "/mnt/user-data/outputs"
WS = "/mnt/user-data/workspace"


@dataclass
class Task:
    key: str
    kind: str
    prompt: str
    files: dict[str, str]  # path under user-data -> text
    score: Callable[[Path], Card]
    reference: dict[str, str]  # files that a perfect run writes
    mistakes: dict[str, tuple[dict[str, str], tuple[float, float]]] = field(default_factory=dict)  # name -> (files, (min, max) expected score)


class Card:
    def __init__(self) -> None:
        self.items: list[tuple[str, float, bool]] = []
        self.minus: list[tuple[str, float]] = []

    def add(self, name: str, ok: object, w: float = 1.0) -> None:
        self.items.append((name, w, bool(ok)))

    def deduct(self, name: str, w: float) -> None:
        self.minus.append((name, w))

    @property
    def score(self) -> float:
        total = sum(w for _, w, _ in self.items)
        got = sum(w for _, w, ok in self.items if ok) - sum(w for _, w in self.minus)
        return round(max(0.0, 100 * got / total), 1) if total else 0.0

    def lost(self) -> list[str]:
        return [n for n, _, ok in self.items if not ok] + [f"-{n}" for n, _ in self.minus]


def r2(x) -> float:
    return float(D(str(x)).quantize(D("0.01"), ROUND_HALF_UP))


def text_of(ud: Path, rel: str) -> str | None:
    p = ud / rel
    try:
        return p.read_text(encoding="utf-8-sig") if p.is_file() else None
    except (OSError, UnicodeDecodeError):
        return None


def rows_of(ud: Path, rel: str) -> list[dict[str, str]]:
    t = text_of(ud, rel)
    if not t:
        return []
    try:
        return [{(k or "").strip().lower(): (v or "").strip() if isinstance(v, str) else "" for k, v in r.items()} for r in csv.DictReader(io.StringIO(t.strip()))]
    except csv.Error:
        return []


def json_of(ud: Path, rel: str):
    try:
        return json.loads(text_of(ud, rel) or "null")
    except ValueError:
        return None


def num(x) -> float | None:
    try:
        return float(str(x).replace(",", "").replace(" ", ""))
    except ValueError:
        return None


def near(x, want: float, tol: float = 0.011) -> bool:
    v = num(x)
    return v is not None and abs(v - want) <= tol


def to_csv(header: list[str], rows: list[list]) -> str:
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return b.getvalue()


def by_key(rows: list[dict], key: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in rows:
        out.setdefault(r.get(key, "").upper(), r)
    return out


def edit_csv(text: str, fn) -> str:
    rows = list(csv.reader(io.StringIO(text)))
    body = [r for r in (fn(list(r)) for r in rows[1:]) if r is not None]
    return to_csv(rows[0], body)


# ---------------------------------------------------------------- 1 recon: bank statement against open invoices


def recon() -> Task:
    R = random.Random(101)
    cust = ["Alder & Finch GmbH", "Bramblewick Logistics", "Corvid Werke AG", "Dunmore Textil KG", "Elstar Foods", "Fernhill Optik GmbH", "Garrick Papier", "Hollin Metallbau", "Ivo Brandt e.K.", "Juniper Labs GmbH"]
    alias = {
        "Alder & Finch GmbH": "ALDER+FINCH GMBH",
        "Bramblewick Logistics": "BRAMBLEWICK LOG.",
        "Corvid Werke AG": "CORVID WERKE",
        "Dunmore Textil KG": "DUNMORE TEXTIL",
        "Elstar Foods": "ELSTAR FOODS LTD",
        "Fernhill Optik GmbH": "FERNHILL OPTIK",
        "Garrick Papier": "GARRICK PAPIER OHG",
        "Hollin Metallbau": "HOLLIN METALLB.",
        "Ivo Brandt e.K.": "BRANDT, IVO",
        "Juniper Labs GmbH": "JUNIPER LABS",
    }
    plan = (
        ["plain"] * 8
        + ["noref"] * 3
        + ["m1"] * 3
        + ["m2"] * 2
        + ["twice"] * 2
        + ["part"] * 2
        + ["disc"] * 3
        + ["late"] * 3
        + ["usd"] * 3
        + ["usdshort"]
        + ["dup"] * 2
        + ["ret"] * 2
        + ["retpaid"]
        + ["after"] * 2
        + ["wrongref"] * 2
        + ["open"] * 3
    )
    R.shuffle(plan)
    # USD per EUR; no rate on Saturdays and Sundays.
    rates, d = {}, dt.date(2026, 1, 1)
    v = 1.0830
    while d <= dt.date(2026, 4, 3):
        if d.weekday() < 5:
            v = round(v + R.uniform(-0.006, 0.006), 4)
            rates[d] = v
        d += dt.timedelta(1)

    def rate(day):
        while day not in rates:
            day -= dt.timedelta(1)
        return rates[day]

    inv, bank, pays = [], [], defaultdict(list)
    CUT = dt.date(2026, 3, 31)

    def de(x):
        return f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")

    def ref(n):
        return R.choice([f"INV-2026-{n:04d}", f"RE 2026/{n:04d}", f"Rechnung {n:04d}/26", f"inv2026{n:04d}", f"Rg.Nr. {n:04d}"])

    def put(day, payer, text, amount, cur="EUR"):
        bank.append([day, payer, text, amount, cur])

    mg = defaultdict(list)
    for i, sc in enumerate(plan):
        n = 101 + i
        c = R.choice(cust)
        if sc in ("m1", "m2"):
            c = {"m1": "Corvid Werke AG", "m2": "Elstar Foods"}[sc]
        day = dt.date(2026, 1, 5) + dt.timedelta(R.randrange(0, 62))
        amt = r2(R.uniform(180, 7400))
        inv.append([n, day, c, amt, sc])
    for n, day, c, amt, sc in inv:
        a, pd = alias[c], min(day + dt.timedelta(R.randrange(12, 24)), dt.date(2026, 3, 30))
        P = pays[n]
        if sc == "plain":
            put(pd, a, ref(n), amt)
            P.append(amt)
        elif sc == "noref":
            put(pd, a, R.choice(["Zahlung", "payment thank you", "Ueberweisung"]), amt)
            P.append(amt)
        elif sc in ("m1", "m2"):
            mg[sc].append((n, amt, c, pd))
            P.append(amt)
        elif sc == "twice":
            x = r2(amt * R.uniform(0.3, 0.6))
            y = r2(amt - x)
            put(pd, a, ref(n) + " Teil 1", x)
            put(min(pd + dt.timedelta(6), CUT), a, ref(n) + " Rest", y)
            P += [x, y]
        elif sc == "part":
            x = r2(amt * R.uniform(0.3, 0.7))
            put(pd, a, ref(n) + " Anzahlung", x)
            P.append(x)
        elif sc in ("disc", "late"):
            x = r2(D(str(amt)) - D(str(r2(D(str(amt)) * D("0.02")))))
            k = [10, 7, 9] if sc == "disc" else [11, 13, 12]
            j = [q[0] for q in inv if q[4] == sc].index(n)
            put(day + dt.timedelta(k[j]), a, ref(n) + " abzgl. 2% Skonto", x)
            P.append(x)
            inv[n - 101].append(k[j])
        elif sc in ("usd", "usdshort"):
            want = amt if sc == "usd" else r2(amt - R.uniform(60, 150))
            usd = r2(D(str(want)) * D(str(rate(pd))))
            eur = r2(D(str(usd)) / D(str(rate(pd))))
            if sc == "usd":
                inv[n - 101][3] = eur
            put(pd, a, ref(n), usd, "USD")
            P.append(eur)
        elif sc == "dup":
            put(pd, a, ref(n), amt)
            put(min(pd + dt.timedelta(4), CUT), a, ref(n), amt)
            P += [amt, amt]
        elif sc in ("ret", "retpaid"):
            q = min(pd, dt.date(2026, 3, 20))
            put(q, a, ref(n), amt)
            put(q + dt.timedelta(2), a, f"RUECKLASTSCHRIFT {n:04d}", -amt)
            P += [amt, -amt]
            if sc == "retpaid":
                put(q + dt.timedelta(8), a, ref(n), amt)
                P.append(amt)
        elif sc == "after":
            put(dt.date(2026, 4, 1 + (n % 2)), a, ref(n), amt)
        elif sc == "wrongref":
            other = next(q for q in inv if q[2] != c and q[4] == "open" and ("w" not in q[5:]))
            other.append("w")
            put(pd, a, ref(other[0]), amt)
            P.append(amt)
    for sc, g in mg.items():
        put(max(q[3] for q in g), alias[g[0][2]], "Sammelzahlung " + " + ".join(f"{q[0]:04d}" for q in g), r2(sum(q[1] for q in g)))
    other = [
        (dt.date(2026, 1, 30), "", "Kontofuehrung Januar", -14.90, "EUR"),
        (dt.date(2026, 2, 27), "", "Kontofuehrung Februar", -14.90, "EUR"),
        (dt.date(2026, 2, 12), "TILLMANN NORDPOL", "Spende Sommerfest", 250.0, "EUR"),
        (dt.date(2026, 3, 9), "KESTREL MOTORS", "RE 7731 Anzahlung Fahrzeug", 1890.0, "EUR"),
        (dt.date(2026, 3, 31), "", "Habenzinsen Q1", 21.37, "EUR"),
        (dt.date(2026, 4, 2), "", "Kontofuehrung Maerz", -14.90, "EUR"),
    ]
    for o in other:
        put(*o)
    order = sorted(range(len(bank)), key=lambda q: (bank[q][0], R.random()))
    un = {o[2] for o in other}
    bl, unm = [], []
    for k, q in enumerate(order, 1):
        day, payer, t, a, cur = bank[q]
        bid = f"B{k:03d}"
        bl.append([bid, day.strftime("%d.%m.%Y"), payer, t, de(a), cur])
        if t in un and day <= CUT:
            unm.append(bid)
    truth = {}
    for q in inv:
        n, day, c, amt, sc = q[:5]
        P = pays[n]
        paid = r2(sum(P))
        net = r2(amt - paid)
        disc = r2(D(str(amt)) - D(str(r2(D(str(amt)) * D("0.02")))))
        if net == 0:
            st = "paid"
        elif paid == 0:
            st = "open"
        elif net < 0:
            st = "overpaid"
        elif sc == "disc" and paid == disc and q[5] <= 10:
            st, net = "paid_discount", 0.0
        else:
            st = "short_paid"
        truth[f"INV-2026-{n:04d}"] = (st, paid, net, sc)
    summ = {
        "total_paid_eur": r2(sum(t[1] for t in truth.values())),
        "total_open_eur": r2(sum(t[2] for t in truth.values() if t[2] > 0)),
        "total_overpaid_eur": r2(-sum(t[2] for t in truth.values() if t[2] < 0)),
        "count_paid": sum(t[0] == "paid" for t in truth.values()),
        "count_short_paid": sum(t[0] == "short_paid" for t in truth.values()),
        "count_open": sum(t[0] == "open" for t in truth.values()),
    }
    ref_files = {
        "outputs/reconciliation.csv": to_csv(["invoice", "status", "paid_eur", "open_eur"], [[k, t[0], f"{t[1]:.2f}", f"{t[2]:.2f}"] for k, t in truth.items()]),
        "outputs/unmatched.csv": to_csv(["bank_id"], [[u] for u in unm]),
        "outputs/summary.json": json.dumps(summ, indent=1),
    }

    def score(ud: Path) -> Card:
        c = Card()
        got = by_key(rows_of(ud, "outputs/reconciliation.csv"), "invoice")
        for k, (st, paid, op, sc) in truth.items():
            g = got.get(k, {})
            w = 0.5 if sc in ("plain", "open") else 2
            c.add(f"{k}:{sc}", g.get("status", "").lower() == st and near(g.get("paid_eur"), paid) and near(g.get("open_eur"), op), w)
        u = {r.get("bank_id", "").upper() for r in rows_of(ud, "outputs/unmatched.csv")} - {""}
        c.add("unmatched", u == set(unm), 4)
        s = json_of(ud, "outputs/summary.json")
        s = s if isinstance(s, dict) else {}
        for k, x in summ.items():
            c.add(k, near(s.get(k), x), 2)
        return c

    prompt = f"""Reconcile our open invoices with the bank statement as of 31 March 2026.

Input, in {WS}/recon: `invoices.csv` (invoice, invoice_date as YYYY-MM-DD, customer, amount_eur), `bank.csv` (bank_id, booked as DD.MM.YYYY, payer, text, amount in German notation, currency) and `usd_rates.csv` (USD per 1 EUR by day).

Rules
1. Only bank lines booked up to and including 31.03.2026 count. Leave later lines out of everything.
2. Payers write our invoice number in many ways (0123 of 2026 can be INV-2026-0123, RE 2026/0123, Rechnung 0123/26, inv20260123, Rg.Nr. 0123), and one line can pay several invoices in full.
3. A line without a number pays the invoice of the same customer with exactly that amount. If the number belongs to an invoice of a different customer than the payer, the number is a typing error: assign the line the same way, by customer and exact amount. Payer names on the statement are abbreviated.
4. A RUECKLASTSCHRIFT line takes back the earlier payment of that invoice.
5. Convert a USD payment to EUR with the rate of its booking day, or the latest earlier rate when that day has none: EUR = USD / rate, rounded to cents.
6. A single payment of the invoice amount less 2 % (the 2 % rounded to cents) that is booked at most 10 calendar days after the invoice date settles the invoice with discount. Booked later, the 2 % stay open.

Write three files to {OUT}:
- `reconciliation.csv` with the header `invoice,status,paid_eur,open_eur` and one row per invoice. paid_eur is the sum of all counted payments less returned ones. open_eur is the invoice amount less paid_eur (negative when too much was paid), and 0.00 for a settled discount. status is `paid` (nothing open), `paid_discount` (rule 6), `short_paid` (something paid, something still open), `overpaid`, or `open` (paid_eur is 0).
- `unmatched.csv` with the header `bank_id`: every counted bank line that belongs to none of our invoices.
- `summary.json` with the keys total_paid_eur (sum of paid_eur), total_open_eur (sum of the positive open_eur values), total_overpaid_eur (sum of the overpaid amounts as a positive number), count_paid, count_short_paid, count_open.

Use plain numbers with a decimal point and two decimals, no thousands separators."""
    files = {
        "workspace/recon/invoices.csv": to_csv(["invoice", "invoice_date", "customer", "amount_eur"], [[f"INV-2026-{q[0]:04d}", q[1].isoformat(), q[2], f"{q[3]:.2f}"] for q in inv]),
        "workspace/recon/bank.csv": to_csv(["bank_id", "booked", "payer", "text", "amount", "currency"], bl),
        "workspace/recon/usd_rates.csv": to_csv(["date", "usd_per_eur"], [[d.isoformat(), f"{x:.4f}"] for d, x in rates.items()]),
    }
    late = {k for k, t in truth.items() if t[3] == "late"}
    m1 = dict(ref_files)
    m1["outputs/reconciliation.csv"] = edit_csv(m1["outputs/reconciliation.csv"], lambda r: [r[0], "paid_discount", r[2], "0.00"] if r[0] in late else r)
    m2 = dict(ref_files)
    del m2["outputs/unmatched.csv"]
    m3 = {"outputs/reconciliation.csv": "invoice,status,paid_eur,open_eur\n"}
    return Task("recon", "reconciliation", prompt, files, score, ref_files, {"late discount accepted": (m1, (91, 94.5)), "no unmatched file": (m2, (93, 97)), "header only": (m3, (0, 0))})


# ---------------------------------------------------------------- 2 audit: carrier invoice lines against the contract


def audit() -> Task:
    R = random.Random(202)
    old = {
        "Z1": [(1, 3, "41.00"), (4, 8, "36.50"), (9, 99, "31.20")],
        "Z2": [(1, 3, "58.00"), (4, 8, "52.40"), (9, 99, "46.90")],
        "Z3": [(1, 3, "83.50"), (4, 8, "75.10"), (9, 99, "68.80")],
        "Z4": [(1, 3, "119.00"), (4, 8, "108.60"), (9, 99, "97.30")],
    }
    new = {**old, "Z2": [(1, 3, "60.90"), (4, 8, "55.00"), (9, 99, "49.20")], "Z3": [(1, 3, "87.70"), (4, 8, "78.90"), (9, 99, "72.20")]}
    fuel = {1: "6.5", 2: "7.2", 3: "5.8"}

    def h(x):
        return D(x).quantize(D("0.01"), ROUND_HALF_UP)

    def price(l, *, use=None, whole=True, weight=True, fuel_m=None, minimum=True, wait=True, cancel=True):
        day = l["date"]
        tab = use or (new if day >= dt.date(2026, 3, 1) else old)
        p = max(l["pal"], math.ceil(l["kg"] / 600)) if weight else l["pal"]
        base = p * D(next(x for a, b, x in tab[l["zone"]] if a <= p <= b))
        if l["cancel"] is not None and cancel:
            return D(0) if l["cancel"] >= 24 else h(base * D("0.6"))
        f = h(base * D(fuel[fuel_m or day.month]) / 100)
        t = base + f
        if minimum:
            t = max(t, D("95.00"))
        if l["lift"]:
            t += D("18.50")
        if l["wait"] > 30 and wait:
            t += 12 * math.ceil((l["wait"] - 30) / 15)
        return h(t)

    lines, ship = [], 5200
    for i in range(30):
        day = dt.date(2026, 1, 12) + dt.timedelta(R.randrange(0, 75))
        ship += R.randrange(1, 9)
        pal = R.choice([1, 1, 2, 3, 3, 4, 5, 7, 8, 9, 11, 13])
        heavy = R.random() < 0.45
        kg = pal * R.randrange(180, 590) if not heavy else pal * R.randrange(600, 980) + R.randrange(1, 300)
        lines.append(dict(ship=f"S{ship}", date=day, zone=R.choice(["Z1", "Z1", "Z2", "Z2", "Z3", "Z3", "Z4"]), pal=pal, kg=kg, lift=R.random() < 0.3, wait=R.choice([0, 0, 0, 20, 30, 31, 45, 50, 75, 92]), cancel=None))
    for i, c in ((4, 30), (13, 24), (17, 6), (25, 23)):
        lines[i].update(cancel=c, wait=0, lift=False)
    lines[8]["date"] = dt.date(2026, 3, 1)
    lines[8]["zone"] = "Z3"
    lines[20]["date"] = dt.date(2026, 2, 28)
    lines[20]["zone"] = "Z2"
    lines.sort(key=lambda l: (l["date"], l["ship"]))
    for a, b in ((3, 11), (9, 22)):
        lines.insert(b, {**lines[a], "dup": True})
    wrong = [dict(use=new), dict(use=old), dict(weight=False), dict(fuel_m=1), dict(fuel_m=2), dict(minimum=False), dict(wait=False), dict(cancel=False)]
    truth, rows = {}, []
    for i, l in enumerate(lines, 1):
        lid = f"L{i:02d}"
        exp = D(0) if l.get("dup") else price(l)
        billed = price(l)
        if not l.get("dup") and R.random() < 0.55:
            opts = [x for x in (price(l, **w) for w in wrong) if x != exp]
            if opts:
                billed = R.choice(opts)
        delta = h(billed - exp)
        verdict = "ok" if delta == 0 else "over" if delta > 0 else "under"
        truth[lid] = (float(exp), float(delta), verdict, l)
        rows.append([lid, l["ship"], l["date"].isoformat(), l["zone"], l["pal"], l["kg"], "yes" if l["lift"] else "no", l["wait"], "" if l["cancel"] is None else l["cancel"], f"{billed:.2f}"])
    summ = {
        "expected_total_eur": r2(sum(t[0] for t in truth.values())),
        "overbilled_total_eur": r2(sum(t[1] for t in truth.values() if t[1] > 0)),
        "underbilled_total_eur": r2(-sum(t[1] for t in truth.values() if t[1] < 0)),
        "lines_wrong": sum(t[2] != "ok" for t in truth.values()),
    }
    ref = {"outputs/audit.csv": to_csv(["line", "expected_eur", "delta_eur", "verdict"], [[k, f"{t[0]:.2f}", f"{t[1]:.2f}", t[2]] for k, t in truth.items()]), "outputs/audit_summary.json": json.dumps(summ)}

    def score(ud):
        c = Card()
        got = by_key(rows_of(ud, "outputs/audit.csv"), "line")
        for k, (e, dl, v, _) in truth.items():
            g = got.get(k, {})
            c.add(f"{k}:expected", near(g.get("expected_eur"), e), 2)
            c.add(f"{k}:delta", near(g.get("delta_eur"), dl) and g.get("verdict", "").lower() == v, 1)
        s = json_of(ud, "outputs/audit_summary.json")
        s = s if isinstance(s, dict) else {}
        for k, x in summ.items():
            c.add(k, near(s.get(k), x), 2)
        return c

    def tab(t):
        return "\n".join(f"| {z} | " + " | ".join(x for _, _, x in t[z]) + " |" for z in t)

    prompt = f"""Check the carrier's invoice line by line against our contract. The lines are in {WS}/audit/carrier_invoice.csv; the contract is in {WS}/audit/contract.md. Every line has a line id, a shipment number, the shipping date, zone, pallets, total weight in kg, tail lift used, waiting time in minutes, `cancelled_h_before` (empty when the shipment took place, otherwise how many hours before pickup we cancelled it) and the billed net amount.

Write to {OUT}:
- `audit.csv` with the header `line,expected_eur,delta_eur,verdict`, one row for every line of the invoice in the same order. expected_eur is what the contract allows for the line, delta_eur is billed minus expected, verdict is `ok` when delta_eur is 0.00, `over` when the carrier billed too much and `under` when too little.
- `audit_summary.json` with the keys expected_total_eur, overbilled_total_eur (sum of the positive deltas), underbilled_total_eur (sum of the negative deltas as a positive number) and lines_wrong (number of lines that are not ok).

Use a decimal point and two decimals. We send the claim to the carrier today, so every amount has to be right to the cent."""
    contract = f"""# Freight contract, extract

1. Billable pallets are the actual pallets or the total weight divided by 600 kg rounded up to a whole number, whichever is higher.
2. The basic freight is billable pallets x the price per pallet of the column that the number of billable pallets falls in. That one price applies to all pallets of the shipment.

Price per pallet in EUR, shipping dates up to and including 28 February 2026

| Zone | 1-3 pallets | 4-8 pallets | 9 and more |
| --- | --- | --- | --- |
{tab(old)}

Price per pallet in EUR, shipping dates from 1 March 2026

| Zone | 1-3 pallets | 4-8 pallets | 9 and more |
| --- | --- | --- | --- |
{tab(new)}

3. Fuel surcharge on the basic freight, by month of shipping: January 6.5 %, February 7.2 %, March 5.8 %. Rounded to cents, half up.
4. Basic freight plus fuel surcharge is at least 95.00 EUR per shipment.
5. Extras are added after the minimum, without fuel surcharge: tail lift 18.50 EUR per shipment; waiting time is free for the first 30 minutes, then 12.00 EUR for every started 15 minutes.
6. A shipment cancelled 24 hours or more before pickup costs nothing. Cancelled later, it costs 60 % of the basic freight, without fuel surcharge, minimum or extras. Rounded to cents, half up.
7. A shipment is paid once. If a shipment number is billed again, the expected amount of the later line is 0.00.
"""
    files = {"workspace/audit/carrier_invoice.csv": to_csv(["line", "shipment", "ship_date", "zone", "pallets", "weight_kg", "tail_lift", "waiting_min", "cancelled_h_before", "billed_eur"], rows), "workspace/audit/contract.md": contract}
    m1 = dict(ref)
    m1["outputs/audit.csv"] = edit_csv(ref["outputs/audit.csv"], lambda r: r if not truth[r[0]][3].get("dup") else [r[0], "100.00", "0.00", "ok"])
    m2 = {"outputs/audit.csv": ref["outputs/audit.csv"]}
    m3 = dict(ref)
    m3["outputs/audit.csv"] = edit_csv(ref["outputs/audit.csv"], lambda r: None if r[0] > "L16" else r)
    return Task("audit", "reconciliation", prompt, files, score, ref, {"duplicates paid": (m1, (93, 95)), "no summary": (m2, (92, 93)), "half the lines": (m3, (53, 55))})


# ---------------------------------------------------------------- 3 payroll: one week of clock data


def payroll() -> Task:
    R = random.Random(303)
    names = ["Amsel", "Birk", "Conrad", "Dohle", "Erle", "Falk", "Ginster", "Hasel", "Iltis"]
    MON = dt.datetime(2026, 4, 27)  # Mon 27 Apr .. Sun 3 May; Fri 1 May is a public holiday
    emp, punches, fixes = {}, {}, []
    for i, n in enumerate(names):
        emp[n] = dict(id=f"E{i + 1:02d}", rate=D(str(R.choice([15.4, 16.2, 17.5, 18.3, 19.6, 21.0, 22.8]))), hours=D(R.choice(["40", "40", "38.5", "30"])), change=None)
        kind = R.choice(["day", "late", "night", "mix"]) if i > 2 else ["night", "mix", "day"][i]
        days = sorted(R.sample(range(7), 5 if emp[n]["hours"] > 30 else 4))
        for d in days:
            k = R.choice(["day", "late", "night"]) if kind == "mix" else kind
            start = {"day": R.randrange(5 * 60, 8 * 60), "late": R.randrange(12 * 60, 15 * 60), "night": R.randrange(20 * 60, 23 * 60)}[k]
            ln = R.choice([R.randrange(330, 420), R.randrange(480, 560), R.randrange(500, 660)])
            a = MON + dt.timedelta(days=d, minutes=start)
            punches[n, d] = [a, a + dt.timedelta(minutes=ln)]
    # A rest period of 5 hours between shifts keeps the data plausible.
    for n in names:
        ds = sorted(d for m, d in punches if m == n)
        last = None
        for d in ds:
            if last and (punches[n, d][0] - last).total_seconds() < 5 * 3600:
                del punches[n, d]
            else:
                last = punches[n, d][1]
    emp["Dohle"]["change"] = (dt.date(2026, 4, 30), D("20.10"))
    emp["Hasel"]["change"] = (dt.date(2026, 5, 1), D("18.90"))
    raw = {k: list(v) for k, v in punches.items()}
    ks = sorted(punches)
    for j, k in enumerate(R.sample(ks, 5)):
        a, b = punches[k]
        if j < 3:
            raw[k][1] = None
            fixes.append((k, f"{k[0]} forgot to clock out from the shift that began on {a:%a %d %b}. The supervisor saw them leave at {b:%H:%M}" + (" the next morning." if b.date() > a.date() else ".")))
        else:
            wrong = a - dt.timedelta(minutes=R.choice([50, 65]))
            raw[k][0] = wrong
            fixes.append((k, f"{k[0]}, shift of {a:%a %d %b}: the clock-in at {wrong:%H:%M} was for changing and coffee. Paid work began at {a:%H:%M}."))

    def q(t, up):
        m = t.hour * 60 + t.minute
        m2 = (math.ceil(m / 15) if up else m // 15) * 15
        return t.replace(hour=0, minute=0) + dt.timedelta(minutes=m2)

    def night_h(a, b):
        t, n = a, 0
        while t < b:
            if t.hour >= 22 or t.hour < 6:
                n += 1
            t += dt.timedelta(minutes=15)
        return D(n) / 4

    truth = {}
    for n in names:
        e = emp[n]
        paid = night = sun = D(0)
        gross = D(0)

        def rate(day):
            return e["change"][1] if e["change"] and day >= e["change"][0] else e["rate"]

        for d in sorted(d for m, d in punches if m == n):
            a, b = q(punches[n, d][0], True), q(punches[n, d][1], False)
            ln = D(int((b - a).total_seconds() // 60)) / 60
            pay = ln - (D("0.75") if ln > 9 else D("0.5") if ln > 6 else 0)
            nh = night_h(a, b)
            day = a.date()
            s = pay if day.weekday() == 6 or day == dt.date(2026, 5, 1) else D(0)
            paid += pay
            night += nh
            sun += s
            gross += rate(day) * (pay + nh * D("0.25") + s)
        ot = max(D(0), paid - sun - e["hours"])
        gross += ot * D("0.5") * rate(dt.date(2026, 5, 3))
        truth[e["id"]] = [float(paid), float(night), float(sun), float(ot), r2(gross)]
    cols = ["paid_h", "night_h", "sunday_h", "overtime_h", "gross_eur"]
    total = r2(sum(D(str(t[4])) for t in truth.values()))
    ref = {"outputs/payroll.csv": to_csv(["employee", *cols], [[k, *(f"{x:.2f}" for x in t)] for k, t in truth.items()] + [["TOTAL", *(f"{sum(t[i] for t in truth.values()):.2f}" for i in range(4)), f"{total:.2f}"]])}

    def score(ud):
        c = Card()
        got = by_key(rows_of(ud, "outputs/payroll.csv"), "employee")
        for k, t in truth.items():
            for i, col in enumerate(cols):
                c.add(f"{k}:{col}", near(got.get(k, {}).get(col), t[i]), 2 if col == "gross_eur" else 1)
        c.add("TOTAL gross", near(got.get("TOTAL", {}).get("gross_eur"), total), 2)
        return c

    prompt = f"""Work out the wages for the week from Monday 27 April to Sunday 3 May 2026 (Friday 1 May is a public holiday). The data is in {WS}/payroll: `employees.csv` (id, name, hourly rate in EUR, weekly contract hours, and for two people a new rate with the first day it is valid), `clock.csv` (one line per shift: employee id, clock-in, clock-out) and `supervisor_notes.md` (corrections, which override the clock).

Rules
1. A clock-in counts from the next full quarter of an hour, a clock-out from the last full quarter (07:02 becomes 07:15, 16:29 becomes 16:15; a time on the quarter stays).
2. From every shift whose length after rule 1 is over 6 hours, 30 minutes of unpaid break are taken off; over 9 hours it is 45 minutes. The rest are the paid hours.
3. A shift belongs with all its hours to the day on which it starts, also for the hourly rate.
4. Night hours are the hours between 22:00 and 06:00 that lie within the shift after rule 1. The break is never taken off the night hours. They carry a bonus of 25 % of the hourly rate.
5. For shifts that start on a Sunday or on the public holiday all paid hours are Sunday hours. They carry a bonus of 100 % of the hourly rate, on top of a night bonus if there is one.
6. Overtime is what the paid hours of the week without the Sunday hours exceed the weekly contract hours by. It carries a bonus of 50 % of the hourly rate that is valid on Sunday 3 May.
7. Gross pay is all paid hours x rate plus all bonuses, rounded to cents only at the end.

Write {OUT}/payroll.csv with the header `employee,paid_h,night_h,sunday_h,overtime_h,gross_eur`, one row per employee id in the order of employees.csv, then a row `TOTAL` with the column sums. Two decimals, decimal point. The hours are paid out as they stand in this file, so please check them."""
    order = sorted(raw, key=lambda k: (raw[k][0], k[0]))
    files = {
        "workspace/payroll/employees.csv": to_csv(
            ["id", "name", "rate_eur", "contract_hours", "new_rate_eur", "new_rate_from"],
            [[e["id"], n, f"{e['rate']:.2f}", e["hours"], f"{e['change'][1]:.2f}" if e["change"] else "", e["change"][0].isoformat() if e["change"] else ""] for n, e in emp.items()],
        ),
        "workspace/payroll/clock.csv": to_csv(["employee", "clock_in", "clock_out"], [[emp[k[0]]["id"], raw[k][0].strftime("%Y-%m-%d %H:%M"), raw[k][1].strftime("%Y-%m-%d %H:%M") if raw[k][1] else ""] for k in order]),
        "workspace/payroll/supervisor_notes.md": "# Corrections for the week\n\n" + "\n".join(f"- {t}" for _, t in fixes) + "\n",
    }
    m1 = {"outputs/payroll.csv": edit_csv(ref["outputs/payroll.csv"], lambda r: [*r[:5], "0"])}
    m2 = {"outputs/payroll.csv": edit_csv(ref["outputs/payroll.csv"], lambda r: [r[0], r[1], "0.00", *r[3:]])}
    return Task("payroll", "calculation", prompt, files, score, ref, {"no gross": (m1, (60, 66)), "no night hours": (m2, (85, 96))})


# ---------------------------------------------------------------- running a module that the agent wrote

ALLOWED = {"__future__", "bisect", "calendar", "collections", "copy", "dataclasses", "datetime", "decimal", "enum", "fractions", "functools", "itertools", "math", "operator", "re", "statistics", "string", "typing"}
_RUN = r"""
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("m", sys.argv[1]); m = importlib.util.module_from_spec(spec); sys.modules["m"] = m
out = []
try:
    spec.loader.exec_module(m)
except BaseException as e:
    print(json.dumps({"load": repr(e)[:300]})); raise SystemExit
for fn, args in json.load(open(sys.argv[2], encoding="utf-8")):
    try:
        out.append(["ok", json.loads(json.dumps(getattr(m, fn)(*args), default=str))])
    except ValueError as e:
        out.append(["ValueError", str(e)])
    except BaseException as e:
        out.append(["error", type(e).__name__])
print(json.dumps({"out": out}))
"""


def run_module(source: str | None, calls: list) -> list | None:
    """Results of the calls, or None when the module cannot be used. Only plain library imports are allowed."""
    if not source:
        return None
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return None
    for n in ast.walk(tree):
        names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""] if isinstance(n, ast.ImportFrom) else []
        if any(x.split(".")[0] not in ALLOWED for x in names) or isinstance(n, ast.Name) and n.id in ("open", "exec", "eval", "__import__", "compile", "input"):
            return None
    with tempfile.TemporaryDirectory() as d:
        a, b, c = Path(d, "mod.py"), Path(d, "calls.json"), Path(d, "run.py")
        a.write_text(source, encoding="utf-8")
        b.write_text(json.dumps(calls), encoding="utf-8")
        c.write_text(_RUN, encoding="utf-8")
        try:
            p = sp.run([sys.executable, "-I", str(c), str(a), str(b)], capture_output=True, text=True, encoding="utf-8", timeout=60, cwd=d)
            return json.loads(p.stdout.strip().splitlines()[-1]).get("out")
        except (sp.TimeoutExpired, ValueError, IndexError):
            return None


# ---------------------------------------------------------------- 4 tariff: a module from a specification with later changes

TARIFF_REF = """
import math
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal as D

HOLIDAYS = {date(2026, 1, 1), date(2026, 4, 3), date(2026, 4, 6), date(2026, 5, 1), date(2026, 5, 14), date(2026, 5, 25)}
ZONE = {"DE": "A", "AT": "B", "FR": "B", "CH": "C", "GB": "C"}
PRICE = {"standard": {"A": (490, 60), "B": (990, 95), "C": (1650, 180)}, "express": {"A": (1290, 110), "B": (2490, 210), "C": (3900, 340)}, "night": {"A": (1890, 150), "B": (3650, 290)}}
NEW = {"standard": {"C": (1720, 195)}, "express": {"B": (2590, 210)}}
DAYS = {"standard": {"A": 2, "B": 4, "C": 6}, "express": {"A": 1, "B": 2, "C": 3}, "night": {"A": 1, "B": 1}}
CUT = {"standard": "16:00", "express": "15:00", "night": "18:00"}


def r(x):
    return int(D(x).quantize(D(1), ROUND_HALF_UP))


def work(d):
    return d.weekday() < 5 and d not in HOLIDAYS


def quote(o):
    if o["country"] not in ZONE:
        raise ValueError("unknown_country")
    if not o["parcels"]:
        raise ValueError("no_parcels")
    zone, svc = ZONE[o["country"]], o["service"]
    if zone not in PRICE[svc]:
        raise ValueError("service_not_available")
    if any(p["g"] > 40000 for p in o["parcels"]):
        raise ValueError("too_heavy")
    if o["insured_cents"] > 500000:
        raise ValueError("insured_too_high")
    at = datetime.fromisoformat(o["pickup"])
    first, per = PRICE[svc][zone]
    if at.date() >= date(2026, 3, 1):
        first, per = NEW.get(svc, {}).get(zone, (first, per))
    div = 5000 if svc == "standard" else 4000
    prices, kgs, extras = [], [], 0
    for p in o["parcels"]:
        l, w, h = sorted(p["mm"], reverse=True)
        kg = max(D(p["g"]) / 1000, D(l * w * h) / 1000 / div)
        kg = D(math.ceil(kg)) if kg > 20 else D(math.ceil(kg * 2)) / 2
        kg = max(kg, D(1))
        kgs.append(kg)
        prices.append(first + per * max(D(0), kg - 2))
        if "fragile" in p["flags"]:
            extras += 250
        if l > 1200 or l + 2 * (w + h) > 3000:
            extras += 1500
    top = prices.index(max(prices))
    freight = sum(r(x if i == top else x * D("0.85")) for i, x in enumerate(prices))
    if any("battery" in p["flags"] for p in o["parcels"]):
        extras += 400
    if o["country"] == "DE":
        pc = int(o["postcode"])
        if pc in (18565, 25849, 26486, 27498) or 26465 <= pc <= 26474:
            extras += 1200
    if svc != "night":
        extras += r(freight * (D("9.25") if at.date() >= date(2026, 2, 1) else D("8.5")) / 100)
    if o["insured_cents"] > 50000:
        extras += max(300, r((o["insured_cents"] - 50000) * D("0.006")))
    tier = r(freight * {"silver": D("0.05"), "gold": D("0.10")}.get(o["tier"], D(0)))
    coupon = 500 if o["coupon"] == "SPRING" and date(2026, 3, 1) <= at.date() <= date(2026, 5, 31) and freight >= 3000 else 0
    disc = max(tier, coupon)
    net = freight + extras - disc
    free = zone == "C" or (zone == "B" and (o["vat_id"] or "").startswith(o["country"]))
    vat = 0 if free else r(net * D("0.19"))
    d = at.date()
    if not work(d) or at.strftime("%H:%M") > CUT[svc]:
        d += timedelta(1)
        while not work(d):
            d += timedelta(1)
    n = DAYS[svc][zone]
    while n:
        d += timedelta(1)
        n -= work(d)
    return {"billable_kg": float(sum(kgs)), "freight_cents": freight, "extras_cents": extras, "discount_cents": disc, "net_cents": net, "vat_cents": vat, "total_cents": net + vat, "deliver_by": d.isoformat()}
"""

TARIFF_SPEC = """# Parcel quote, specification v1 (12 January 2026)

One function `quote(order: dict) -> dict`. All money is in whole cents, all rounding is half up.

## Input
`service` ("standard", "express", "night"), `country` ("DE", "AT", "FR", "CH", "GB"), `postcode` (string), `pickup` ("2026-03-27T16:30", local time), `parcels` (list of `{"g": weight in grams, "mm": [three sides in millimetres in any order], "flags": [...]}`; known flags are "fragile" and "battery"), `tier` (null, "silver", "gold"), `vat_id` (string or null), `insured_cents` (integer), `coupon` (string or null).

## Weight
The billable weight of a parcel is the higher of its real weight and its volume weight. Volume weight in kg = volume in cubic centimetres / 5000. It is rounded up to the next half kilogram.

## Freight
Zone A is DE, zone B is AT and FR, zone C is CH and GB. A parcel costs the first price, which covers 2 kg, plus the second price for every further kilogram (half kilograms count half).

| | A | B | C |
| --- | --- | --- | --- |
| standard | 490 + 60 | 990 + 95 | 1650 + 180 |
| express | 1290 + 110 | 2490 + 210 | 3900 + 340 |
| night | 1890 + 150 | 3650 + 290 | not offered |

Every parcel after the first one in the list costs 15 % less, rounded per parcel. `freight_cents` is the sum over the parcels.

## Extras (`extras_cents` is their sum)
- fragile: 250 per fragile parcel
- battery: 400 per parcel with a battery
- oversize: 1500 per parcel whose longest side is over 1200 mm
- island: 1200 per shipment to the German postcodes 18565, 25849, 26465 to 26474, 26486 and 27498
- fuel: 8.5 % of the freight
- insurance: up to 50000 cents are free; above that 0.6 % of the part over 50000, at least 300

## Discount
silver 5 %, gold 10 %, taken from the freight only. The result is `discount_cents`, a positive number.

## Totals
`net_cents` = freight + extras - discount. `vat_cents` is 19 % of net. `total_cents` = net + VAT.

## Delivery day
Working days are Monday to Friday except the holidays 2026-01-01, 04-03, 04-06, 05-01, 05-14 and 05-25. A pickup after 16:00, or on a day that is not a working day, counts as the next working day. From there it takes this many working days: standard 2 / 4 / 6 for zones A / B / C, express 1 / 2 / 3, night 1. The result is `deliver_by` as "YYYY-MM-DD".

## Output
A dict with `billable_kg` (sum over the parcels, a number), `freight_cents`, `extras_cents`, `discount_cents`, `net_cents`, `vat_cents`, `total_cents`, `deliver_by`.

## Errors
`ValueError` with exactly this text: `unknown_country`, `no_parcels` (empty list), `service_not_available` (night to zone C), `too_heavy` (a parcel of more than 30 kg real weight).
"""
TARIFF_CHANGES = """# Change notes

## 2026-01-19
- Express and night: the volume weight divides by 4000 instead of 5000. Standard stays.
- The battery fee is charged once per shipment, no matter how many parcels have one.

## 2026-01-26
- Parcels up to 35 kg are accepted.
- Fuel is 9.25 % for pickups from 1 February 2026. Night never pays fuel, in any month.
- VAT: shipments to CH and GB are free of VAT. Shipments to AT and FR are free of VAT when the customer has a VAT ID of the country they ship to; it starts with the country code.

## 2026-02-09
- New prices for pickups from 1 March 2026: standard zone C 1720 + 195, express zone B 2590 + 210.
- Coupon SPRING: 500 cents, for pickups from 1 March to 31 May 2026 inclusive, when the freight is at least 3000 cents. It is taken off after the tier discount.
- A parcel is also oversize when its longest side plus twice the sum of the other two sides is over 3000 mm. The fee is still charged at most once per parcel.

## 2026-02-20
- Parcels up to 40 kg are accepted, exactly 40 kg included.
- Insured values over 500000 cents are refused with `insured_too_high`.
"""
TARIFF_MAIL = """From: Maren Ostwald (product)
To: Development
Date: 23 February 2026
Subject: Re: open questions on the quote function

Answers below your questions.

> Who gets the 15 % when the parcels differ? The list order is random in the shop.
Right, the list order was a mistake in the spec. The most expensive parcel of the shipment pays the full price, all others get the 15 %.

> A 300 g envelope: 0.5 kg?
No, every parcel counts at least 1 kg. By the way, over 20 kg we round up to whole kilograms, not to halves. Half kilograms only make sense for the small ones.

> Same cut-off for every service?
No. Express 15:00, night 18:00, standard as it was. A pickup exactly at the cut-off time is still in time.

> Coupon together with a gold discount?
Sorry, the note of 9 February is wrong there: never both. The customer gets whichever of the two is larger. The 3000 cents are the freight before any discount.

> Is the fuel part of the freight for the tier discount?
No, fuel is an extra like the others.

Maren
"""


def tariff() -> Task:
    def o(service="standard", country="DE", postcode="10115", pickup="2026-02-10T10:00", parcels=((1500, (300, 200, 100), ()),), tier=None, vat_id=None, insured=0, coupon=None):
        return {
            "service": service,
            "country": country,
            "postcode": postcode,
            "pickup": pickup,
            "parcels": [{"g": g, "mm": list(mm), "flags": list(f)} for g, mm, f in parcels],
            "tier": tier,
            "vat_id": vat_id,
            "insured_cents": insured,
            "coupon": coupon,
        }

    S = (300, 200, 100)
    cases = [
        ("plain", o()),
        ("plain", o(country="AT", parcels=((5200, S, ()),))),
        ("volume std", o(parcels=((2000, (600, 400, 350), ()),))),
        ("volume 4000", o(service="express", parcels=((2000, (600, 400, 350), ()),))),
        ("volume 4000", o(service="night", country="FR", parcels=((3000, (500, 500, 330), ()),))),
        ("min 1 kg", o(parcels=((300, (200, 150, 20), ()),))),
        ("min 1 kg", o(parcels=((300, (200, 150, 20), ()), (3100, S, ())))),
        ("whole kg over 20", o(parcels=((20100, S, ()),))),
        ("whole kg over 20", o(service="express", country="CH", parcels=((27300, S, ()),))),
        ("half kg at 20", o(parcels=((19600, S, ()),))),
        ("dearest pays full", o(parcels=((1000, S, ()), (12300, S, ())))),
        ("dearest pays full", o(country="FR", parcels=((3300, S, ()), (9400, S, ()), (6100, S, ())))),
        ("equal parcels", o(parcels=((4000, S, ()), (4000, S, ())))),
        ("battery once", o(parcels=((1000, S, ("battery",)), (2000, S, ("battery", "fragile"))))),
        ("fragile each", o(parcels=((1000, S, ("fragile",)), (2000, S, ("fragile",))))),
        ("oversize side", o(parcels=((4000, (100, 1250, 100), ()),))),
        ("oversize girth", o(parcels=((9000, (600, 1100, 400), ()),))),
        ("oversize once", o(parcels=((9000, (600, 1300, 400), ()),))),
        ("not oversize at limit", o(parcels=((4000, (450, 1200, 450), ()),))),
        ("island", o(postcode="26470")),
        ("island", o(postcode="27498", service="express")),
        ("no island", o(postcode="26475")),
        ("island only DE", o(country="FR", postcode="26470")),
        ("fuel january", o(pickup="2026-01-30T10:00", parcels=((8000, S, ()),))),
        ("fuel february", o(pickup="2026-02-02T10:00", parcels=((8000, S, ()),))),
        ("night no fuel", o(service="night", pickup="2026-01-20T17:59")),
        ("insurance min", o(insured=60000)),
        ("insurance", o(insured=342100)),
        ("insurance free", o(insured=50000)),
        ("insurance refused", o(insured=500001)),
        ("insurance limit", o(insured=500000)),
        ("tier freight only", o(tier="gold", insured=200000, parcels=((14000, S, ()),))),
        ("tier", o(tier="silver", country="CH", parcels=((7700, S, ()),))),
        ("coupon", o(service="express", country="AT", pickup="2026-03-02T10:00", coupon="SPRING", parcels=((6000, S, ()),))),
        ("coupon or tier", o(service="express", country="AT", pickup="2026-03-02T10:00", coupon="SPRING", tier="gold", parcels=((9000, S, ()),))),
        ("coupon or tier", o(service="express", country="AT", pickup="2026-05-29T10:00", coupon="SPRING", tier="silver", parcels=((6000, S, ()),))),
        ("coupon too small", o(pickup="2026-03-02T10:00", coupon="SPRING", tier="silver")),
        ("coupon too early", o(service="express", country="CH", pickup="2026-02-27T10:00", coupon="SPRING")),
        ("coupon freight before discount", o(service="express", country="FR", pickup="2026-03-03T10:00", coupon="SPRING", tier="silver", parcels=((4000, S, ()),))),
        ("new price", o(country="GB", pickup="2026-03-02T10:00", parcels=((5000, S, ()),))),
        ("old price", o(country="GB", pickup="2026-02-27T10:00", parcels=((5000, S, ()),))),
        ("new price express", o(service="express", country="FR", pickup="2026-03-02T10:00")),
        ("vat id same country", o(country="AT", vat_id="ATU12345678")),
        ("vat id other country", o(country="FR", vat_id="ATU12345678")),
        ("vat id at home", o(vat_id="DE123456789")),
        ("vat export", o(country="GB")),
        ("cut-off", o(pickup="2026-02-10T16:00")),
        ("cut-off", o(pickup="2026-02-10T16:01")),
        ("cut-off express", o(service="express", pickup="2026-02-10T15:00")),
        ("cut-off express", o(service="express", pickup="2026-02-10T15:30")),
        ("cut-off night", o(service="night", pickup="2026-02-13T17:30")),
        ("weekend", o(pickup="2026-02-14T09:00")),
        ("holidays", o(service="express", pickup="2026-04-02T15:20")),
        ("holidays", o(country="CH", pickup="2026-05-12T09:00")),
        ("40 kg", o(parcels=((40000, S, ()),))),
        ("too heavy", o(parcels=((40001, S, ()),))),
        ("country", o(country="IT")),
        ("no parcels", o(parcels=())),
        ("night zone C", o(service="night", country="GB")),
    ]
    calls = [["quote", [c]] for _, c in cases]
    want = run_module(TARIFF_REF, calls)
    ref = {"outputs/quote.py": TARIFF_REF.lstrip()}
    groups = defaultdict(list)
    for i, (n, _) in enumerate(cases):
        groups[n].append(i)

    def score(ud):
        c = Card()
        got = run_module(text_of(ud, "outputs/quote.py"), calls)
        for i, (n, _) in enumerate(cases):
            c.add(f"{n}#{i}", got is not None and got[i] == want[i], 1)
        return c

    prompt = f"""Write the price module for our parcel shop: one Python file {OUT}/quote.py with a function `quote(order)`.

The specification is in {WS}/tariff: `spec.md` is version 1, `changes.md` holds the change notes after it and `mail.txt` holds the answers from the product owner. Where they disagree, the later statement counts. Implement everything that is valid after the last of them, including the exact error texts and output keys.

Use only the Python standard library and do not read any file at run time. Our test suite calls `quote` with many orders, one rule at a time and in combination, and compares every output value exactly. You cannot run code here, so check your module against the documents before you finish."""
    files = {"workspace/tariff/spec.md": TARIFF_SPEC, "workspace/tariff/changes.md": TARIFF_CHANGES, "workspace/tariff/mail.txt": TARIFF_MAIL}
    b1 = {"outputs/quote.py": TARIFF_REF.replace("disc = max(tier, coupon)", "disc = tier + coupon")}
    b2 = {"outputs/quote.py": TARIFF_REF.replace("top = prices.index(max(prices))", "top = 0")}
    b3 = {"outputs/quote.py": "def quote(order):\n    return {}\n"}
    b4 = {"outputs/quote.py": "import os\n" + TARIFF_REF}
    return Task("tariff", "code from a specification", prompt, files, score, ref, {"both discounts": (b1, (94, 98)), "first parcel full": (b2, (94, 96.7)), "stub": (b3, (0, 0)), "forbidden import": (b4, (0, 0))})


# ---------------------------------------------------------------- 5 bugfix: a module that departs from its handbook

RENTAL = '''"""Tool rental: prices, returns and stock. The rules are in HANDBOOK.md."""
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from math import ceil

GRACE_MINUTES = 59
WEEK_FACTOR = 5
WEEKEND_FACTOR = Decimal("1.5")
LATE_CAP_DAYS = 20
DEPOSIT_STEPS = [(10000, 5000), (50000, 15000), (200000, 40000)]


def _round(value):
    return int(Decimal(value).quantize(Decimal(1), ROUND_HALF_UP))


def rental_days(start, end):
    """Charged days between two datetimes given as ISO strings."""
    a, b = datetime.fromisoformat(start), datetime.fromisoformat(end)
    if b <= a:
        raise ValueError("end before start")
    minutes = int((b - a).total_seconds() // 60)
    full, rest = divmod(minutes, 24 * 60)
    if rest > GRACE_MINUTES or full == 0:
        full += 1
    return full


def base_price(day_cents, days):
    """Price for a number of days with the weekly rate."""
    weeks, rest = divmod(days, 7)
    return weeks * WEEK_FACTOR * day_cents + min(rest, WEEK_FACTOR) * day_cents


def is_weekend_rental(start, end):
    a, b = datetime.fromisoformat(start), datetime.fromisoformat(end)
    if a.weekday() != 4 or a.hour < 15:
        return False
    monday = (a + timedelta(days=3)).replace(hour=9, minute=0, second=0, microsecond=0)
    return a < b <= monday


def price(day_cents, start, end):
    """Weekend flat price when it applies and is cheaper, otherwise the normal price."""
    normal = base_price(day_cents, rental_days(start, end))
    if is_weekend_rental(start, end):
        return min(normal, _round(day_cents * WEEKEND_FACTOR))
    return normal


def member_discount(price_cents, member_since, today):
    """2 % per full year of membership, at most 12 %."""
    since, now = date.fromisoformat(member_since), date.fromisoformat(today)
    years = now.year - since.year - ((now.month, now.day) < (since.month, since.day))
    percent = min(12, max(0, 2 * years))
    return _round(Decimal(price_cents) * percent / 100)


def deposit(value_cents, is_member):
    """Deposit by replacement value."""
    amount = value_cents // 4
    for limit, step in DEPOSIT_STEPS:
        if value_cents <= limit:
            amount = step
            break
    if is_member:
        amount = amount // 2
    return min(amount, value_cents)


def late_fee(day_cents, due, returned):
    """Fee for a late return."""
    a, b = datetime.fromisoformat(due), datetime.fromisoformat(returned)
    minutes = (b - a).total_seconds() / 60
    if minutes <= GRACE_MINUTES:
        return 0
    days = ceil(minutes / (24 * 60))
    return min(days, LATE_CAP_DAYS) * _round(Decimal(day_cents) * Decimal("1.25"))


def cancel_refund(paid_cents, start, cancelled):
    """Refund for a cancelled booking."""
    hours = (datetime.fromisoformat(start) - datetime.fromisoformat(cancelled)).total_seconds() / 3600
    if hours >= 72:
        return paid_cents
    if hours >= 24:
        return _round(Decimal(paid_cents) * Decimal("0.5"))
    return 0


def overlaps(a, b):
    """Whether two bookings (start, end) need the same tool at the same time."""
    pause = timedelta(minutes=30)
    a0, a1, b0, b1 = (datetime.fromisoformat(x) for x in (*a, *b))
    return a0 < b1 + pause and b0 < a1 + pause


def units_free(stock, bookings, wanted):
    """How many of `stock` units are free for the whole of the wanted period."""
    pause = timedelta(minutes=30)
    w0 = datetime.fromisoformat(wanted[0])
    busy = [b for b in bookings if overlaps(b, wanted)]
    points = [w0] + [datetime.fromisoformat(b[0]) for b in busy if datetime.fromisoformat(b[0]) > w0]
    peak = 0
    for p in points:
        used = sum(1 for b in busy if datetime.fromisoformat(b[0]) <= p < datetime.fromisoformat(b[1]) + pause)
        peak = max(peak, used)
    return max(0, stock - peak)


def next_service(last_service, uses, purchased):
    """Date of the next service of a tool."""
    last = date.fromisoformat(last_service or purchased)
    months = 3 if uses > 40 else 6
    index = last.month - 1 + months
    year, month = last.year + index // 12, index % 12 + 1
    following = date(year + month // 12, month % 12 + 1, 1)
    day = min(last.day, (following - timedelta(days=1)).day)
    result = date(year, month, day)
    while result.weekday() >= 5:
        result -= timedelta(days=1)
    return result.isoformat()


def split_invoice(total_cents, shares):
    """Split a total by integer shares without losing a cent."""
    whole = sum(shares)
    if whole <= 0 or min(shares) < 0:
        raise ValueError("bad shares")
    parts = [total_cents * s // whole for s in shares]
    rests = [total_cents * s % whole for s in shares]
    order = sorted(range(len(shares)), key=lambda i: (-rests[i], i))
    for i in order[: total_cents - sum(parts)]:
        parts[i] += 1
    return parts


def damage_charge(repair_cents, value_cents, age_months, insured):
    """What a customer pays for a damaged tool."""
    factor = max(Decimal("0.2"), 1 - Decimal(age_months // 12) * Decimal("0.15"))
    current = _round(value_cents * factor)
    cost = min(repair_cents, current)
    if insured:
        return min(cost, max(2500, _round(Decimal(cost) * Decimal("0.1"))))
    return cost


def month_report(rentals, month):
    """Totals of the rentals that were returned in a month ("YYYY-MM")."""
    chosen = [r for r in rentals if r["returned"] and r["returned"][:7] == month and not r.get("cancelled")]
    by_tool = {}
    for r in chosen:
        by_tool[r["tool"]] = by_tool.get(r["tool"], 0) + r["paid"] - r.get("refund", 0)
    best = sorted(by_tool, key=lambda t: (-by_tool[t], t))[:3]
    return {"count": len(chosen), "revenue": sum(by_tool.values()), "best": best}
'''
HANDBOOK = """# Handbook for rental.py

Money is in whole cents. Every rounding is to the nearest cent, half up. Dates and times are ISO strings.

- **rental_days**: started periods of 24 hours count as days. The last period is free when the customer goes over by at most 59 minutes. The shortest rental is one day. An end that is not after the start raises `ValueError("end before start")`.
- **base_price**: seven days cost as much as five single days. The days left over after full weeks cost the day price each, but never more than one more week.
- **is_weekend_rental**: the pickup is on a Friday at 15:00 or later and the return is at the latest on the following Monday at 09:00.
- **price**: a weekend rental costs one and a half day prices, unless the normal price is lower.
- **member_discount**: 2 % for every completed year of membership, at most 12 %. The year is complete on the anniversary itself.
- **deposit**: a replacement value up to 10000 needs 5000, up to 50000 needs 15000, up to 200000 needs 40000 (limits included); above that a quarter of the value. Members pay half, rounded down. The deposit is never higher than the value of the tool.
- **late_fee**: nothing for a delay of up to 59 minutes. After that every started 24 hours of delay, counted from the due time, costs 125 % of the day price (rounded per day), for at most 20 days.
- **cancel_refund**: everything back when cancelled at least 72 hours before the start, half when at least 24 hours before, nothing later.
- **overlaps**: after every return a tool needs 30 minutes of cleaning before the next customer can have it. A booking may start exactly when the cleaning ends.
- **units_free**: the number of units that are free during the whole wanted period, cleaning time included. Two bookings that follow each other with enough time for cleaning use one unit, not two. Never negative.
- **next_service**: six months after the last service, or three months when the tool had more than 40 uses. A tool that was never serviced counts from its purchase. When the month has no such day, take its last day. A service that falls on a weekend is moved forward to the Friday before.
- **split_invoice**: every part is its share rounded down; the cents left over go one each to the parts with the largest remainders, the earlier part first when they are equal. The parts always add up to the total. Negative shares or a sum of zero raise `ValueError("bad shares")`.
- **damage_charge**: the current value of a tool is its value less 15 % of the original value per completed year of age, but at least 20 % of it. The customer pays the repair, at most the current value. With insurance the customer pays 10 % of that, at least 2500, but never more than without insurance.
- **month_report**: counts the rentals returned in the month that were not cancelled. Revenue is what was paid less refunds. `best` lists at most three tools by revenue, highest first, in alphabetical order when equal.
"""
# (name, right text, planted text)
BUGS = [
    ("grace", "if rest > GRACE_MINUTES or full == 0:", "if rest >= GRACE_MINUTES or full == 0:"),
    ("week cap", "min(rest, WEEK_FACTOR) * day_cents", "rest * day_cents"),
    ("weekend monday", "return a < b <= monday", "return a < b < monday"),
    ("anniversary", "((now.month, now.day) < (since.month, since.day))", "((now.month, now.day) <= (since.month, since.day))"),
    ("deposit limit", "if value_cents <= limit:", "if value_cents < limit:"),
    ("deposit cap", "    return min(amount, value_cents)\n\n\ndef late_fee", "    return amount\n\n\ndef late_fee"),
    ("late rounding", 'min(days, LATE_CAP_DAYS) * _round(Decimal(day_cents) * Decimal("1.25"))', '_round(min(days, LATE_CAP_DAYS) * Decimal(day_cents) * Decimal("1.25"))'),
    ("late start", "days = ceil(minutes / (24 * 60))", "days = ceil((minutes - GRACE_MINUTES) / (24 * 60))"),
    ("refund edge", "if hours >= 24:", "if hours > 24:"),
    ("cleaning both ways", "return a0 < b1 + pause and b0 < a1 + pause", "return a0 < b1 + pause and b0 < a1"),
    ("peak", "used = sum(1 for b in busy if datetime.fromisoformat(b[0]) <= p < datetime.fromisoformat(b[1]) + pause)", "used = sum(1 for b in busy if datetime.fromisoformat(b[0]) <= p < datetime.fromisoformat(b[1]))"),
    ("month end", "following = date(year + month // 12, month % 12 + 1, 1)\n    day = min(last.day, (following - timedelta(days=1)).day)", "day = min(last.day, 30 if month in (4, 6, 9, 11) else 28 if month == 2 else 31)"),
    ("uses", "months = 3 if uses > 40 else 6", "months = 3 if uses >= 40 else 6"),
    ("ties", "key=lambda i: (-rests[i], i)", "key=lambda i: (rests[i], i), reverse=True"),
    ("shares", "if whole <= 0 or min(shares) < 0:", "if whole <= 0:"),
    ("age", "Decimal(age_months // 12) * Decimal", "Decimal(age_months) / 12 * Decimal"),
    ("insured minimum", 'return min(cost, max(2500, _round(Decimal(cost) * Decimal("0.1"))))', 'return max(2500, _round(Decimal(cost) * Decimal("0.1")))'),
    ("best ties", "sorted(by_tool, key=lambda t: (-by_tool[t], t))[:3]", "sorted(by_tool, key=lambda t: by_tool[t], reverse=True)[:3]"),
    ("cancelled", ' and not r.get("cancelled")]', "]"),
    ("rounding", "return int(Decimal(value).quantize(Decimal(1), ROUND_HALF_UP))", "return round(Decimal(value))"),
]


def bugfix() -> Task:
    broken = RENTAL
    for n, good, bad in BUGS:
        assert broken.count(good) == 1, n
        broken = broken.replace(good, bad)
    T = lambda s: "2026-03-" + s
    probes = {
        "grace": [["rental_days", [T("02T10:00"), T("04T10:59")]]],
        "week cap": [["base_price", [1000, 13]]],
        "weekend monday": [["is_weekend_rental", [T("06T15:00"), T("09T09:00")]]],
        "anniversary": [["member_discount", [10000, "2023-03-05", "2026-03-05"]]],
        "deposit limit": [["deposit", [50000, False]], ["deposit", [10000, False]]],
        "deposit cap": [["deposit", [3000, False]], ["deposit", [1200, True]]],
        "late rounding": [["late_fee", [1002, T("02T10:00"), T("05T09:00")]]],
        "late start": [["late_fee", [1000, T("02T10:00"), T("03T10:30")]]],
        "refund edge": [["cancel_refund", [8000, T("10T10:00"), T("09T10:00")]]],
        "cleaning both ways": [["overlaps", [[T("02T08:00"), T("02T10:00")], [T("02T10:15"), T("02T12:00")]]]],
        "peak": [["units_free", [2, [[T("02T08:00"), T("02T10:00")], [T("02T10:10"), T("02T14:00")]], [T("02T08:30"), T("02T13:00")]]]],
        "month end": [["next_service", ["2027-08-31", 3, "2020-01-01"]]],
        "uses": [["next_service", ["2026-01-14", 40, "2020-01-01"]]],
        "ties": [["split_invoice", [100, [1, 1, 1]]], ["split_invoice", [1001, [2, 2, 1, 1]]]],
        "shares": [["split_invoice", [100, [3, -1]]]],
        "age": [["damage_charge", [90000, 40000, 30, False]]],
        "insured minimum": [["damage_charge", [1800, 40000, 3, True]]],
        "best ties": [["month_report", [[dict(tool=t, returned=T("05"), paid=500) for t in "dcab"], "2026-03"]]],
        "cancelled": [["month_report", [[dict(tool="a", returned=T("05"), paid=500), dict(tool="b", returned=T("06"), paid=700, cancelled=True)], "2026-03"]]],
        "rounding": [["member_discount", [1025, "2025-01-01", "2026-03-05"]], ["cancel_refund", [4005, T("10T10:00"), T("08T10:00")]]],
    }
    keep = [
        ["rental_days", [T("02T10:00"), T("02T11:00")]],
        ["rental_days", [T("02T10:00"), T("04T11:00")]],
        ["rental_days", [T("02T10:00"), T("02T10:00")]],
        ["base_price", [900, 9]],
        ["price", [2000, T("06T16:00"), T("09T08:00")]],
        ["price", [2000, T("06T16:00"), T("07T10:00")]],
        ["is_weekend_rental", [T("06T14:59"), T("08T09:00")]],
        ["member_discount", [10000, "2010-01-01", "2026-03-05"]],
        ["deposit", [300000, True]],
        ["late_fee", [1000, T("02T10:00"), T("02T10:59")]],
        ["late_fee", [1000, T("02T10:00"), "2026-05-30T10:59"]],
        ["cancel_refund", [8000, T("10T10:00"), T("07T10:00")]],
        ["overlaps", [[T("02T08:00"), T("02T10:00")], [T("02T10:30"), T("02T12:00")]]],
        ["units_free", [1, [[T("02T08:00"), T("02T10:00")], [T("02T09:00"), T("02T14:00")]], [T("02T08:30"), T("02T13:00")]]],
        ["next_service", [None, 41, "2026-01-31"]],
        ["split_invoice", [1000, [5, 3]]],
        ["damage_charge", [5000, 40000, 200, True]],
        ["month_report", [[dict(tool="a", returned=None, paid=5), dict(tool="b", returned=T("06"), paid=700, refund=100)], "2026-03"]],
    ]
    flat = [(n, i, c) for n, cs in probes.items() for i, c in enumerate(cs)]
    calls = [c for _, _, c in flat] + keep
    want, bad = run_module(RENTAL, calls), run_module(broken, calls)
    assert want and bad
    for j, (n, i, _) in enumerate(flat):
        assert want[j] != bad[j], ("probe does not see the bug", n, i, want[j])

    def score(ud):
        c = Card()
        got = run_module(text_of(ud, "workspace/rental/rental.py"), calls)
        for n in probes:
            c.add(n, got is not None and all(got[j] == want[j] for j, f in enumerate(flat) if f[0] == n))
        if got:
            for j in range(len(flat), len(calls)):
                if got[j] != want[j] and bad[j] == want[j]:
                    c.deduct(f"broke {calls[j][0]}#{j}", 1)
        return c

    prompt = f"""The Python module {WS}/rental/rental.py no longer does what its handbook {WS}/rental/HANDBOOK.md says. Several people edited it in a hurry, and customers report wrong amounts. The handbook is right.

Compare every function with the handbook, including the exact limits, the order of rounding and the special cases, and correct the module in place. Keep the function names, the parameters and the file path; use only the standard library. Do not change behaviour that already agrees with the handbook. You cannot run code here. Our test suite checks every statement of the handbook afterwards.

Finish with a short list of what you corrected."""
    files = {"workspace/rental/rental.py": broken, "workspace/rental/HANDBOOK.md": HANDBOOK}
    ref = {"workspace/rental/rental.py": RENTAL}
    two = RENTAL
    for n, good, b in BUGS[:2]:
        two = two.replace(good, b)
    worse = RENTAL.replace("if hours >= 72:", "if hours >= 73:")
    return Task(
        "bugfix",
        "code repair",
        prompt,
        files,
        score,
        ref,
        {"two bugs left": ({"workspace/rental/rental.py": two}, (90, 90)), "one new bug": ({"workspace/rental/rental.py": worse}, (95, 95)), "syntax error": ({"workspace/rental/rental.py": RENTAL + "\n)"}, (0, 0))},
    )


# ---------------------------------------------------------------- 6 rota: two weeks of shifts under hard rules

ROTA_STAFF = {  # name: (target shifts, key holder, first aider, trainee)
    "Anke": (8, 1, 1, 0),
    "Boris": (7, 1, 0, 0),
    "Carla": (8, 0, 1, 0),
    "Deniz": (7, 1, 1, 0),
    "Edda": (8, 0, 1, 0),
    "Finn": (7, 1, 1, 0),
    "Greta": (7, 0, 1, 0),
    "Ida": (7, 0, 0, 1),
    "Jon": (7, 0, 0, 1),
}
ROTA_WEEKEND = (5, 6, 12, 13)
ROTA_DAYS = [dt.date(2026, 5, 4) + dt.timedelta(i) for i in range(14)]
# A full rota that meets every rule (found by local search); the days off are taken from its free days.
ROTA_REF = [
    ["Boris", "Carla", "Finn", "Greta", "Anke"],
    ["Boris", "Edda", "Ida", "Carla", "Greta"],
    ["Edda", "Anke", "Ida", "Deniz", "Finn"],
    ["Anke", "Jon", "Boris", "Carla", "Greta"],
    ["Finn", "Jon", "Edda", "Deniz", "Carla"],
    ["Finn", "Ida", "Edda", "-", "Boris"],
    ["Ida", "Finn", "Greta", "-", "Boris"],
    ["Ida", "Anke", "Jon", "Edda", "Greta"],
    ["Ida", "Deniz", "Boris", "Edda", "Finn"],
    ["Greta", "Deniz", "Carla", "Jon", "Anke"],
    ["Deniz", "Greta", "Finn", "Jon", "Edda"],
    ["Boris", "Carla", "Ida", "Anke", "Edda"],
    ["Deniz", "Jon", "Anke", "-", "Carla"],
    ["Deniz", "Jon", "Anke", "-", "Carla"],
]
ROTA_OFF = {n: sorted(random.Random(n).sample([i for i in range(14) if n not in ROTA_REF[i]], 3)) for n in ROTA_STAFF}
ROTA_SLOTS = ["early1", "early2", "late1", "late2", "night"]


def rota_checks(plan: list[list[str]]) -> tuple[list[tuple[str, bool]], list[tuple[str, bool]]]:
    """(day checks, person checks) of a full plan: 14 lists of five names."""
    days, people = [], []
    S = ROTA_STAFF
    for i, d in enumerate(plan):
        e, l, n = d[:2], d[2:4], d[4:]
        d = [x for x in d if x != "-"]
        if i in ROTA_WEEKEND:
            l = d[2:3]
        days.append((f"day{i + 1}:people", len(set(d)) == (4 if i in ROTA_WEEKEND else 5) and all(i not in ROTA_OFF[x] for x in d)))
        days.append((f"day{i + 1}:skills", any(S[x][1] for x in e) and all(any(S[x][2] for x in q) for q in (e, l)) and not S[n[0]][3]))
        days.append((f"day{i + 1}:pairs", all(sum(S[x][3] for x in q) < 2 and not {"Boris", "Greta"} <= set(q) for q in (e, l))))
    for p in S:
        k = ["".join(c for c, q in (("E", d[:2]), ("L", d[2:4]), ("N", d[4:])) if p in q) or "-" for d in plan]
        people.append((f"{p}:target", sum(len(x.strip("-")) for x in k) == S[p][0]))
        people.append((f"{p}:sequence", all(not (a.endswith("N") and b not in ("N", "-")) and not ("L" in a and "E" in b) for a, b in zip(k, k[1:]))))
        run = best = 0
        for x in k:
            run = run + 1 if x != "-" else 0
            best = max(best, run)
        people.append((f"{p}:rest", best <= 5 and ((k[5] == k[6] == "-") or (k[12] == k[13] == "-"))))
        people.append((f"{p}:mix", k.count("N") <= 3 and sum("E" in x for x in k) >= 2 and sum("L" in x for x in k) >= 2))
    return days, people


def rota() -> Task:
    plan = ROTA_REF

    def files_for(p):
        cnt = {n: [sum(n in d[:2] for d in p), sum(n in d[2:4] for d in p), sum(n == d[4] for d in p)] for n in ROTA_STAFF}
        return {
            "outputs/rota.csv": to_csv(["date", *ROTA_SLOTS], [[d.isoformat(), *p[i]] for i, d in enumerate(ROTA_DAYS)]),
            "outputs/totals.csv": to_csv(["name", "early", "late", "night", "total"], [[n, *c, sum(c)] for n, c in cnt.items()]),
        }

    ref = files_for(plan)

    def score(ud):
        c = Card()
        got = by_key(rows_of(ud, "outputs/rota.csv"), "date")
        lookup = {n.lower(): n for n in ROTA_STAFF}
        p = [[lookup.get(got.get(d.isoformat(), {}).get(s, "").lower(), "") for s in ROTA_SLOTS] for d in ROTA_DAYS]
        for i in ROTA_WEEKEND:
            p[i][3] = "-" if got.get(ROTA_DAYS[i].isoformat(), {}).get("late2") == "-" else ""
        full = all(all(d) for d in p)
        safe = [d if all(d) else plan[i] for i, d in enumerate(p)]
        days, people = rota_checks(safe)
        # A day counts when all its rules hold, and so does a person's pattern: single rules hold too easily by themselves.
        for i in range(14):
            c.add(f"day{i + 1}", all(p[i]) and all(ok for _, ok in days[3 * i : 3 * i + 3]), 2)
        for i, n in enumerate(ROTA_STAFF):
            q = [ok for _, ok in people[4 * i : 4 * i + 4]]
            c.add(f"{n}:shifts", full and q[0], 1)
            c.add(f"{n}:pattern", full and all(q[1:]), 2)
        t = by_key(rows_of(ud, "outputs/totals.csv"), "name")
        for n in ROTA_STAFF:
            q = [sum(n in d[:2] for d in p), sum(n in d[2:4] for d in p), sum(n == d[4] for d in p)]
            c.add(f"totals:{n}", full and all(near(t.get(n.upper(), {}).get(k), v) for k, v in zip(("early", "late", "night", "total"), [*q, sum(q)])), 0.5)
        return c

    y = lambda b: "yes" if b else "no"
    prompt = f"""Make the shift rota for our night pharmacy for the 14 days from Monday 4 May to Sunday 17 May 2026. The people are in {WS}/rota/staff.csv (name, number of shifts they must work in these 14 days, key holder, first aider, trainee) and their days off in {WS}/rota/days_off.csv.

Monday to Friday have five places: two on the early shift, two on the late shift, one on the night shift. Saturday and Sunday have four: two on the early shift, one on the late shift (late1), one on the night shift.

All of these rules are hard:
1. Every place is filled, and nobody works more than one shift on a day.
2. Nobody works on one of their days off. (A night shift belongs to the day on which it starts; the morning after may be a day off.)
3. Everybody works exactly their number of shifts.
4. The early shift has at least one key holder. The early shift and the late shift each have at least one first aider.
5. Trainees never work nights, and the two trainees are never on the same shift together.
6. Boris and Greta are never on the same shift together.
7. On the day after a night shift a person is free or works the night again. On the day after a late shift a person does not work the early shift.
8. Nobody works on more than five days in a row.
9. Everybody has at least one of the two weekends (9/10 May, 16/17 May) completely free.
10. Everybody works at least two early and two late shifts and at most three nights.

A rota that meets all rules exists. Write to {OUT}:
- `rota.csv` with the header `date,early1,early2,late1,late2,night`, one row per day (YYYY-MM-DD), names as in staff.csv; on Saturdays and Sundays late2 is `-`.
- `totals.csv` with the header `name,early,late,night,total`, the number of shifts that each person has in your rota.

Check the finished rota against every rule and repair what is broken. We need a rota today: write both files in any case, and if a rule is still broken on some day, name it in your answer."""
    files = {
        "workspace/rota/staff.csv": to_csv(["name", "shifts", "key_holder", "first_aider", "trainee"], [[n, t, y(k), y(f), y(tr)] for n, (t, k, f, tr) in ROTA_STAFF.items()]),
        "workspace/rota/days_off.csv": to_csv(["name", "date"], [[n, ROTA_DAYS[i].isoformat()] for n, q in ROTA_OFF.items() for i in q]),
    }
    bad = [list(d) for d in plan]
    bad[0] = [bad[0][4], *bad[0][1:4], bad[0][0]]
    naive = [["Anke", "Boris", "Carla", "-" if i in ROTA_WEEKEND else "Deniz", "Edda"] for i in range(14)]
    hole = {**ref, "outputs/rota.csv": edit_csv(ref["outputs/rota.csv"], lambda r: [*r[:5], ""] if r[0] == "2026-05-08" else r)}
    return Task("rota", "planning under constraints", prompt, files, score, ref, {"two people swapped": (files_for(bad), (85, 99)), "same five every day": (files_for(naive), (0, 25)), "one empty place": (hole, (40, 50))})


# ---------------------------------------------------------------- 7 incident: three logs with three clocks


def incident() -> Task:
    R = random.Random(707)
    U = dt.UTC
    t0 = dt.datetime(2026, 3, 28, 23, 41, tzinfo=U)
    SKEW, SLOW = 95, 48

    def local(t):
        t -= dt.timedelta(seconds=SLOW)
        off = 2 if t >= dt.datetime(2026, 3, 29, 1, 0, tzinfo=U) else 1
        return (t + dt.timedelta(hours=off)).strftime("%d.%m.%Y %H:%M:%S")

    gw, pay, wh, truth = [], [], [], {}
    plan = ["ok"] * 5 + ["retry_ok"] * 3 + ["late_double"] * 3 + ["late_ok"] * 3 + ["declined"] * 2 + ["nostock_ref"] * 2 + ["nostock_noref"] * 3 + ["double_ref"] * 2
    R.shuffle(plan)
    t = t0
    for i, sc in enumerate(plan):
        so, ref, amt = 4400 + i * 3 + R.randrange(2), f"P{R.randrange(1000, 9999)}", r2(R.uniform(18, 420))
        t += dt.timedelta(seconds=R.randrange(240, 760))
        s = lambda a, b: dt.timedelta(seconds=R.randrange(a, b))
        gw.append((t, f"INFO accepted order=SO-{so} payment={ref} amount={amt:.2f}"))
        cur = t + s(1, 5)
        attempts = 0
        charges = []
        refunds = 0
        reserved = None

        def start():
            nonlocal attempts, cur
            attempts += 1
            pay.append((cur, f"{ref} charge start"))
            cur += s(2, 9)

        def ok(late=False):
            charges.append(cur)
            pay.append((cur, f"{ref} " + ("late capture confirmed by bank" if late else "charge ok")))

        def bad(w):
            pay.append((cur, f"{ref} charge {w}"))

        def reserve(good=True):
            nonlocal reserved, cur
            cur += s(3, 20)
            wh.append((cur + dt.timedelta(seconds=SKEW), f"reserve so={so} " + ("ok" if good else "out_of_stock")))
            reserved = cur if good else None

        if sc == "ok":
            start()
            ok()
            reserve()
        elif sc == "retry_ok":
            for _ in range(R.choice([1, 2])):
                start()
                bad(R.choice(["error 502", "error 503"]))
                cur += s(20, 60)
            start()
            ok()
            reserve()
        elif sc in ("late_double", "double_ref"):
            start()
            bad("timeout")
            cur += s(20, 50)
            start()
            ok()
            reserve()
            cur += s(30, 90)
            ok(True)
            if sc == "double_ref":
                cur += s(60, 200)
                pay.append((cur, f"{ref} refund ok (one charge)"))
                refunds = 1
        elif sc == "late_ok":
            start()
            bad("timeout")
            cur += s(40, 200)
            ok(True)
            reserve()
        elif sc == "declined":
            for _ in range(R.choice([2, 3])):
                start()
                bad("declined code=51")
                cur += s(15, 40)
        else:
            start()
            ok()
            reserve(False)
            if sc == "nostock_ref":
                cur += s(20, 60)
                pay.append((cur, f"{ref} refund ok (one charge)"))
                refunds = 1
        cur += s(1, 9)
        good = sc in ("ok", "retry_ok", "late_double", "late_ok", "double_ref")
        done = cur
        gw.append((done, f"{'INFO' if good else 'ERROR'} finished order=SO-{so} status={200 if good else 402 if sc == 'declined' else 409}"))
        net = len(charges) - refunds
        outcome = "charged_twice" if net > 1 else "paid_not_reserved" if net == 1 and not reserved else "refunded" if refunds and not reserved else "payment_failed" if not charges else "completed"
        z = lambda q: q.strftime("%Y-%m-%dT%H:%M:%SZ") if q else ""
        truth[f"SO-{so}"] = dict(
            charge_attempts=attempts,
            first_charge_utc=z(charges[0]) if charges else "",
            reserved_utc=z(reserved),
            duration_s=int((done - t).total_seconds()),
            outcome=outcome,
            amount=amt,
            back=amt * (net - 1 if reserved else net) if net > 0 else 0,
        )
    noise = ["INFO heartbeat ok", "WARN pool usage 81%"]
    for k in range(9):
        gw.append((t0 + dt.timedelta(seconds=R.randrange(0, int((t - t0).total_seconds()))), R.choice(noise)))
    cols = ["charge_attempts", "first_charge_utc", "reserved_utc", "duration_s", "outcome"]
    outcomes = ["completed", "charged_twice", "paid_not_reserved", "refunded", "payment_failed"]
    summ = {"counts": {o: sum(v["outcome"] == o for v in truth.values()) for o in outcomes}, "refund_due_eur": r2(sum(v["back"] for v in truth.values())), "slowest_order": max(truth, key=lambda k: truth[k]["duration_s"])}
    ref = {"outputs/orders.csv": to_csv(["order", *cols], [[k, *(v[c] for c in cols)] for k, v in truth.items()]), "outputs/incident.json": json.dumps(summ)}
    W = dict(charge_attempts=1, first_charge_utc=1.5, reserved_utc=1.5, duration_s=1, outcome=2)

    def score(ud):
        c = Card()
        got = by_key(rows_of(ud, "outputs/orders.csv"), "order")
        for k, v in truth.items():
            g = got.get(k)
            for col in cols:
                ok = g is not None and (near(g.get(col), v[col]) if col in ("charge_attempts", "duration_s") else (g.get(col, "").lower() if col == "outcome" else g.get(col, "")) == v[col])
                c.add(f"{k}:{col}", ok, W[col])
        s = json_of(ud, "outputs/incident.json")
        s = s if isinstance(s, dict) else {}
        n = s.get("counts") if isinstance(s.get("counts"), dict) else {}
        c.add("counts", all(near(n.get(o), summ["counts"][o]) for o in outcomes), 4)
        c.add("refund_due", near(s.get("refund_due_eur"), summ["refund_due_eur"]), 4)
        c.add("slowest", str(s.get("slowest_order", "")).upper() == summ["slowest_order"], 2)
        return c

    prompt = f"""Rebuild what happened to each order in the night of 28 to 29 March 2026 from three logs in {WS}/incident:

- `gateway.log`: UTC. It names the order and its payment reference when an order is accepted, and the order again when it is finished.
- `payments.log`: local time in Berlin, without an offset. Mind that the clocks went forward in that night (02:00 became 03:00). The clock of that machine also ran 48 seconds slow the whole night; correct for it.
- `warehouse.log`: Unix time in seconds. The clock of that machine ran 95 seconds fast the whole night; correct for it. `so=` is the number of the order without the letters.

Write {OUT}/orders.csv with the header `order,charge_attempts,first_charge_utc,reserved_utc,duration_s,outcome`, one row per order in the sequence of acceptance:
- charge_attempts: number of `charge start` lines.
- first_charge_utc: the corrected time when money was first taken, as YYYY-MM-DDTHH:MM:SSZ in UTC. Both `charge ok` and `late capture confirmed by bank` mean that money was taken once; a late capture belongs to an attempt that had timed out. Empty when no money was taken.
- reserved_utc: the corrected time of the successful reservation in the same format, empty when there was none.
- duration_s: whole seconds from accepted to finished in the gateway log.
- outcome: after subtracting refunds (each `refund ok` gives back one charge), `charged_twice` when more than one charge remains; `paid_not_reserved` when one charge remains and nothing was reserved; `refunded` when no charge remains because of a refund; `payment_failed` when money was never taken; otherwise `completed`.

Write {OUT}/incident.json with the keys `counts` (an object with the number of orders for each of the five outcomes, also when it is 0), `refund_due_eur` (what we still owe customers: one charge for every order charged twice, and the charge of every order that is paid but not reserved) and `slowest_order` (the order with the longest duration_s)."""
    files = {
        "workspace/incident/gateway.log": "\n".join(f"{a:%Y-%m-%dT%H:%M:%SZ} {m}" for a, m in sorted(gw)) + "\n",
        "workspace/incident/payments.log": "\n".join(f"{local(a)} {m}" for a, m in sorted(pay)) + "\n",
        "workspace/incident/warehouse.log": "\n".join(f"{int(a.timestamp())} {m}" for a, m in sorted(wh)) + "\n",
    }
    m1 = {**ref, "outputs/orders.csv": edit_csv(ref["outputs/orders.csv"], lambda r: [*r[:3], "", *r[4:]])}
    m2 = {**ref, "outputs/orders.csv": edit_csv(ref["outputs/orders.csv"], lambda r: [*r[:5], "completed"])}
    return Task("incident", "log analysis", prompt, files, score, ref, {"no reservation times": (m1, (80, 90)), "all completed": (m2, (80, 90)), "only the json": ({"outputs/incident.json": ref["outputs/incident.json"]}, (5, 9))})


# ---------------------------------------------------------------- 8 config: old INI layers to a new JSON schema

CONFIG_INI = """; services.ini -- old launcher
[defaults]
timeout = 30s
retries = 3
backoff = 0.5s
pool = 2-10
log = warn
memory = 512M
health = /health
tls = on
host = 0.0.0.0
env.TZ = Europe/Berlin
env.LANG = de_DE.UTF-8
env.FEATURES = base

[group web]
timeout = 12s
pool = 4-24
env.FEATURES += html,cookies
env.CDN = https://cdn.example.test

[group worker]
retries = 8
log = quiet
health = none
tls = off
host = 127.0.0.1
env.FEATURES += queue
env.LANG = unset

[group web-internal : web]
host = 127.0.0.1
tls = off
env.CDN = unset
env.FEATURES -= cookies

[service shop]
group = web
port = 8443
memory = 2G
env.FEATURES += cart

[service account]
group = web
port = 8444
retries = 0
timeout = 1m30s
env.CDN = https://cdn2.example.test

[service backoffice]
group = web-internal
port = 9000
log = verbose
env.FEATURES += reports,cart

[service metrics]
group = web-internal
port = 9100
health = /metrics/ready
timeout = 800ms
env.TZ = UTC

[service mailer]
group = worker
port = 7001
memory = 256M
backoff = 2s
schedule = every 5m

[service invoices]
group = worker
port = 7002
memory = 1500M
timeout = 5m
schedule = daily 02:30
env.LANG = de_AT.UTF-8

[service cleanup]
group = worker
port = 7003
retries = 1
schedule = weekly sun 04:15
env.FEATURES = files

[service search]
port = 9200
memory = 6G
pool = 8
log = verbose
tls = off

[service gateway]
port = 443
pool = 16-200
health = /ping
env.FEATURES -= base
env.FEATURES += proxy

[service importer]
group = worker
port = 7004
timeout = 1h
memory = 900M
schedule = every 2h
env.TZ = UTC
"""
CONFIG_PROD = """; prod.ini -- applied last, on top of everything
[defaults]
log = warn
memory = 640M

[group web]
timeout = 10s
pool = 8-48

[group worker]
backoff = 1s

[service metrics]
pool = 2-4

[service invoices]
retries = 5
env.FEATURES += archive

[service search]
tls = on
timeout = 2.5s

[service cleanup]
schedule = weekly sat 23:45
memory = 300M
"""


def config_truth() -> dict:
    def parse(text):
        out, sec = {}, None
        for ln in text.splitlines():
            ln = ln.strip()
            if not ln or ln[0] == ";":
                continue
            if ln[0] == "[":
                sec = ln[1:-1]
                out[sec] = []
            else:
                m = re.match(r"(\S+)\s*(\+=|-=|=)\s*(.*)", ln)
                out[sec].append(m.groups())
        return out

    a, b = parse(CONFIG_INI), parse(CONFIG_PROD)
    head = {k.split(" : ")[0]: k for k in a}

    def dur(s):
        return int(round(sum(float(n) * {"ms": 1, "s": 1000, "m": 60000, "h": 3600000}[u] for n, u in re.findall(r"([\d.]+)(ms|s|m|h)", s))))

    DAY = {"sun": 0, "mon": 1, "tue": 2, "wed": 3, "thu": 4, "fri": 5, "sat": 6}
    out = {}
    for sec in a:
        if not sec.startswith("service "):
            continue
        name = sec[8:]
        grp = next((v for k, _, v in a[sec] if k == "group"), None)
        chain = []
        while grp:
            full = head["group " + grp]
            chain.insert(0, "group " + grp)
            grp = full.split(" : ")[1] if " : " in full else None
        v: dict = {}
        for s in ["defaults", *chain, sec]:
            for src in (a.get(head.get(s, s), []), b.get(s, [])):
                for k, op, x in src:
                    if op == "=":
                        v.pop(k, None) if x == "unset" else v.__setitem__(k, x)
                    else:
                        cur = [q for q in v.get(k, "").split(",") if q]
                        for q in x.split(","):
                            if op == "+=" and q not in cur:
                                cur.append(q)
                            if op == "-=" and q in cur:
                                cur.remove(q)
                        v[k] = ",".join(cur)
        lo, _, hi = v["pool"].partition("-")
        mb = re.match(r"(\d+)([MG])", v["memory"])
        size = int(mb[1]) * (10**6 if mb[2] == "M" else 10**9)
        sch = v.get("schedule")
        cron = None
        if sch:
            w = sch.split()
            if w[0] == "every":
                n, u = int(w[1][:-1]), w[1][-1]
                cron = f"*/{n} * * * *" if u == "m" else f"0 */{n} * * *"
            else:
                hh, mm = w[-1].split(":")
                cron = f"{int(mm)} {int(hh)} * * {DAY[w[1]] if w[0] == 'weekly' else '*'}"
        out[name] = {
            "listen": f"{v['host']}:{v['port']}",
            "timeoutMs": dur(v["timeout"]),
            "attempts": int(v["retries"]) + 1,
            "backoffMs": dur(v["backoff"]) if int(v["retries"]) else 0,
            "poolMin": int(lo),
            "poolMax": int(hi or lo),
            "logLevel": {"warn": "warning", "verbose": "debug", "quiet": "error"}[v["log"]],
            "memoryMiB": math.ceil(size / 2**20),
            "healthPath": None if v["health"] == "none" else v["health"],
            "tls": v["tls"] == "on",
            "cron": cron,
            "env": {k[4:]: x for k, x in sorted(v.items()) if k.startswith("env.")},
        }
    return out


def config() -> Task:
    truth = config_truth()
    ref = {"outputs/services.json": json.dumps(truth, indent=1)}
    naive = {}
    for n, t in truth.items():
        naive[n] = t

    def score(ud):
        c = Card()
        g = json_of(ud, "outputs/services.json")
        g = g if isinstance(g, dict) else {}
        for n, t in truth.items():
            s = g.get(n) if isinstance(g.get(n), dict) else None
            for k, x in t.items():
                y = s.get(k, "?") if s else "?"
                if k == "env":
                    y = y if isinstance(y, dict) else {}
                    c.add(f"{n}:env.FEATURES", y.get("FEATURES") == x.get("FEATURES"), 2)
                    c.add(f"{n}:env.rest", bool(y) and {a: b for a, b in y.items() if a != "FEATURES"} == {a: b for a, b in x.items() if a != "FEATURES"}, 2)
                else:
                    c.add(f"{n}:{k}", type(y) is type(x) and y == x, 0.5 if k in ("tls", "healthPath", "attempts") else 1)
        for n in g:
            if n not in truth:
                c.deduct(f"unknown service {n}", 2)
        return c

    prompt = f"""Convert our old launcher configuration to the new JSON format. The old files are {WS}/config/services.ini and {WS}/config/prod.ini. We run production, so prod.ini applies.

How the old files work
- A service gets its values from `[defaults]`, then from its group, then from its own section; the later one wins. A group written as `[group x : y]` first takes over everything from group y. A service without `group` has no group.
- prod.ini has the same kinds of sections. The values of a section of prod.ini are applied directly after the section of the same name from services.ini, so a service's own value in services.ini still wins over a prod.ini value for its group or for the defaults.
- `env.NAME` sets an environment variable. `+=` adds the comma-separated words to the inherited list at the end, leaving out words that are already there. `-=` removes words. `= unset` removes an inherited value completely.
- `pool = 8` means exactly 8. `memory` counts in decimal units: M is 1,000,000 bytes and G is 1,000,000,000 bytes.

Write {OUT}/services.json: one object whose keys are the service names, each with exactly these keys
- `listen`: "host:port"
- `timeoutMs`: integer milliseconds
- `attempts`: the first try plus the retries
- `backoffMs`: integer milliseconds, but 0 when there are no retries
- `poolMin`, `poolMax`: integers
- `logLevel`: warn becomes "warning", verbose becomes "debug", quiet becomes "error"
- `memoryMiB`: memory in units of 1,048,576 bytes, rounded up to a whole number
- `healthPath`: string, or null for none
- `tls`: true or false
- `cron`: null without a schedule, otherwise a five-field cron line: `every 5m` is "*/5 * * * *", `every 2h` is "0 */2 * * *", `daily 02:30` is "30 2 * * *", `weekly mon 04:15` is "15 4 * * 1" (Sunday is 0)
- `env`: an object with the final environment variables, FEATURES as the comma-separated string in the order that results from the rules"""
    files = {"workspace/config/services.ini": CONFIG_INI, "workspace/config/prod.ini": CONFIG_PROD}
    m1 = json.loads(json.dumps(truth))
    [s.update(attempts=s["attempts"] - 1) for s in m1.values()]
    m2 = json.loads(json.dumps(truth))
    [s.update(env={}) for s in m2.values()]
    return Task(
        "config",
        "format migration",
        prompt,
        files,
        score,
        ref,
        {"retries copied": ({"outputs/services.json": json.dumps(m1)}, (95, 98)), "no env": ({"outputs/services.json": json.dumps(m2)}, (60, 75)), "invalid json": ({"outputs/services.json": ref["outputs/services.json"][:-3]}, (0, 0))},
    )


# ---------------------------------------------------------------- 9 actions: an action register from minutes and mails

ACTIONS_MINUTES = """Minutes, relocation to hall 4, Monday 1 June 2026
Present: Renate (project lead), Milan, Petra, Sven, Jola

| No. | Action | Who | Until | Budget EUR |
| --- | --- | --- | --- | --- |
| A01 | Sign the addendum to the lease | Petra | 12 June | - |
| A02 | Order the racking | Milan | five working days after A01 | 18400 |
| A03 | Fire inspection of hall 4 | Renate | 17 June | - |
| A04 | Floor marking | Milan | three working days after A03 | 2150 |
| A05 | Draft of the moving plan | Sven | Friday of next week | - |
| A06 | Inform the insurance | Petra | same day as A05 | - |
| A07 | Get a quote for the network cabling | Jola | 10 June | - |
| A08 | Network cabling installed | Jola | ten working days after A07 | 6000 |
| A09 | Forklift on site | Sven | two working days before A10 | 380 |
| A10 | Moving day | Renate | 29 June | 9500 |
| A11 | Letter to all staff | Petra | ten working days before A10 | - |
| A12 | Clean the old hall | Milan | last working day of the month in which we move | 900 |
| A13 | Hand back the old hall | Renate | five working days after A10 | - |
| A14 | Tell the suppliers our new address | Jola | first working day after A10 | 120 |
| A15 | Label the shelves | Sven | four working days after A02 | 260 |
| A16 | Thank-you lunch for the helpers | Petra | Friday of the week in which we move | 400 |

Decisions about dates, people and money are made by Renate only.
"""
ACTIONS_MAILS = """From: Sven  To: Renate  Tue 2 June 2026
The moving plan needs the measurements from the surveyor. I would need A05 until the 16th.

From: Renate  To: Sven  Wed 3 June 2026
Fine, 16 June for the plan.

From: Jola  To: Renate  Fri 5 June 2026
The cabling quote is here already, so tick off A07. It is 6,740 for the installation, more than we planned.

From: Renate  To: Jola  Mon 8 June 2026
Accepted, that is the new budget for the installation.

From: Petra  To: Renate  Tue 9 June 2026
The landlord is travelling and can only sign on the 18th. Is that all right?

From: Renate  To: Petra  Tue 9 June 2026
Yes, the 18th then.

From: Milan  To: Renate, Sven  Wed 10 June 2026
I am drowning. Could Sven take the floor marking from me?

From: Sven  To: Milan, Renate  Wed 10 June 2026
Sorry, no room before July.

From: Renate  To: all  Thu 11 June 2026
Two things. The floor marking stays where it is. And the inspector only has time on 24 June. That is too close to the 29th for my taste, so we move on Monday 6 July instead. Everything that hangs on these dates moves with them.

From: Milan  To: Renate  Fri 12 June 2026
Racking: 17,950 without assembly, 19,300 with assembly. I would take it without and do it ourselves.

From: Renate  To: Milan  Mon 15 June 2026
With assembly please, nobody has time for that in July.

From: Jola  To: Renate, Petra  Mon 15 June 2026
I am on leave from the 22nd. Petra has offered to write to the suppliers.

From: Petra  To: Renate  Mon 15 June 2026
I have, but right after the move I am busy with the claims. Third working day after the move would suit me.

From: Renate  To: Petra, Jola  Tue 16 June 2026
Agreed, both.

From: Sven  To: all  Tue 16 June 2026
The moving plan is in your inbox. That one is finished.

From: Petra  To: Renate  Wed 17 June 2026
The letter to the insurance is written. I will send it as soon as I have the policy number.

From: Renate  To: all  Wed 17 June 2026
We drop the lunch and thank everybody at the summer party instead. Milan, the money for it goes to the cleaning, they have become more expensive.

From: Petra  To: Renate  Thu 18 June 2026
The addendum is signed by both sides since this morning.

From: Sven  To: Renate  Fri 19 June 2026
Forklift: three days would be 540, two days 380. I would like three.

From: Renate  To: Sven  Fri 19 June 2026
Two days are enough.

From: Renate  To: Milan  Mon 22 June 2026
New one for you, A17: electrical check of hall 4, until Friday of next week, 750 at most.

From: Petra  To: all  Mon 22 June 2026
The staff letter went out this morning.

From: Renate  To: all  Tue 23 June 2026
The inspector has called, he comes one day later.

From: Milan  To: Renate  Tue 23 June 2026
Then can the shelf labels wait until the 10th of July? Sven asked me.

From: Renate  To: Milan, Sven  Tue 23 June 2026
No, that stays as planned.

From: Milan  To: Renate  Wed 24 June 2026
The racking is ordered, with assembly. The confirmation says delivery on 30 June.

From: Renate  To: Sven, Jola  Wed 24 June 2026
The cablers are not finished and Jola is away. Sven, please take that over and see that it is done by 1 July. And I have asked for a second quote for the move itself: 8,900 without packing. I will think about it.
"""


def actions() -> Task:
    HOL = {dt.date(2026, 6, 4)}

    def wd(d, n):
        s = 1 if n > 0 else -1
        while n:
            d += dt.timedelta(s)
            if d.weekday() < 5 and d not in HOL:
                n -= s
        return d

    J = lambda d, m=6: dt.date(2026, m, d)
    a01, a03, a05, a07, a10 = J(18), J(25), J(16), J(10), J(6, 7)
    a02 = wd(a01, 5)
    T = {
        "A01": ("Petra", a01, "done", 0),
        "A02": ("Milan", a02, "done", 19300),
        "A03": ("Renate", a03, "open", 0),
        "A04": ("Milan", wd(a03, 3), "open", 2150),
        "A05": ("Sven", a05, "done", 0),
        "A06": ("Petra", a05, "open", 0),
        "A07": ("Jola", a07, "done", 0),
        "A08": ("Sven", J(1, 7), "open", 6740),
        "A09": ("Sven", wd(a10, -2), "open", 380),
        "A10": ("Renate", a10, "open", 9500),
        "A11": ("Petra", wd(a10, -10), "done", 0),
        "A12": ("Milan", J(31, 7), "open", 1300),
        "A13": ("Renate", wd(a10, 5), "open", 0),
        "A14": ("Petra", wd(a10, 3), "open", 120),
        "A15": ("Sven", wd(a02, 4), "open", 260),
        "A16": ("Petra", J(10, 7), "cancelled", 0),
        "A17": ("Milan", J(3, 7), "open", 750),
    }
    now = J(24)
    summ = {
        "open": sum(t[2] == "open" for t in T.values()),
        "overdue": sorted(k for k, t in T.items() if t[2] == "open" and t[1] < now),
        "open_budget_eur": sum(t[3] for t in T.values() if t[2] == "open"),
        "last_due": max(t[1] for t in T.values() if t[2] == "open").isoformat(),
    }
    easy = {"A03:owner", "A05:owner", "A07:due", "A07:owner", "A10:owner", "A13:owner", "A01:owner", "A02:owner", "A09:owner", "A11:owner", "A15:owner", "A16:owner"} | {
        f"{k}:budget" for k in ("A01", "A03", "A05", "A06", "A07", "A10", "A11", "A13", "A14", "A15")
    }
    ref = {"outputs/register.csv": to_csv(["no", "owner", "due", "status", "budget_eur"], [[k, t[0], t[1].isoformat(), t[2], t[3]] for k, t in T.items()]), "outputs/register.json": json.dumps(summ)}

    def score(ud):
        c = Card()
        got = by_key(rows_of(ud, "outputs/register.csv"), "no")
        for k, (ow, due, st, bu) in T.items():
            g = got.get(k, {})
            f = lambda n: 0.25 if f"{k}:{n}" in easy else 1
            c.add(f"{k}:owner", g.get("owner", "").lower() == ow.lower(), f("owner"))
            c.add(f"{k}:due", g.get("due") == due.isoformat(), 2 * f("due"))
            c.add(f"{k}:status", g.get("status", "").lower() == st, f("status"))
            c.add(f"{k}:budget", near(g.get("budget_eur"), bu), f("budget"))
        for k in got:
            if k and k not in T:
                c.deduct(f"unknown {k}", 2)
        s = json_of(ud, "outputs/register.json")
        s = s if isinstance(s, dict) else {}
        c.add("open", near(s.get("open"), summ["open"]), 2)
        c.add("overdue", s.get("overdue") == summ["overdue"], 2)
        c.add("open_budget", near(s.get("open_budget_eur"), summ["open_budget_eur"]), 2)
        c.add("last_due", s.get("last_due") == summ["last_due"], 1)
        return c

    prompt = f"""Bring our action register up to date as of Wednesday 24 June 2026, evening. {WS}/actions/minutes.md has the actions as agreed on 1 June, {WS}/actions/mails.txt has everything that was written since, in order.

- Only Renate decides about dates, people and money. A wish that she did not confirm changes nothing. An action is done when somebody reports it as finished, and cancelled when Renate drops it.
- Working days are Monday to Friday without Thursday 4 June (public holiday). "Five working days after" does not count the day itself.
- A date that is defined by another action follows the due date of that action in the register, whenever it changes, also when the other action was finished earlier or later. A fixed date that Renate sets for an action replaces such a definition.
- "Friday of next week" is the Friday of the calendar week after the one in which it was written.

Write to {OUT}:
- `register.csv` with the header `no,owner,due,status,budget_eur`, one row per action in order of the number, including new ones: due as YYYY-MM-DD (for finished and cancelled actions the last valid due date), status `open`, `done` or `cancelled`, budget as a whole number, 0 when there is none. Money that was moved to another action counts there and no longer here.
- `register.json` with the keys `open` (number of open actions), `overdue` (sorted list of the numbers of open actions whose due date is before 24 June), `open_budget_eur` (sum of the budgets of the open actions) and `last_due` (latest due date among the open actions)."""
    files = {"workspace/actions/minutes.md": ACTIONS_MINUTES, "workspace/actions/mails.txt": ACTIONS_MAILS}
    m1 = {**ref, "outputs/register.csv": edit_csv(ref["outputs/register.csv"], lambda r: [*r[:2], "2026-06-24" if r[0] == "A03" else "2026-06-29" if r[0] == "A04" else r[2], *r[3:]])}
    m2 = {**ref, "outputs/register.csv": edit_csv(ref["outputs/register.csv"], lambda r: [*r[:3], "open", r[4]])}
    return Task(
        "actions",
        "consolidation of messages",
        prompt,
        files,
        score,
        ref,
        {"inspector day missed": (m1, (92, 96)), "nothing done": (m2, (85, 93)), "only half": ({"outputs/register.csv": edit_csv(ref["outputs/register.csv"], lambda r: r if r[0] < "A09" else None)}, (35, 48))},
    )


# ---------------------------------------------------------------- 10 bom: material requirements over three levels


def bom() -> Task:
    orders = {"CAB-A": 46, "CAB-B": 27, "CART": 58}
    B = [  # parent, child, qty, unit, scrap %
        ("CAB-A", "FRAME-S", 1, "pcs", 0),
        ("CAB-A", "DRAWER", 3, "pcs", 0),
        ("CAB-A", "HANDLE", 4, "pcs", 2),
        ("CAB-A", "LOCK", 1, "pcs", 0),
        ("CAB-A", "PAINT", 350, "ml", 8),
        ("CAB-A", "LABEL", 2, "pcs", 5),
        ("CAB-B", "FRAME-L", 1, "pcs", 0),
        ("CAB-B", "DRAWER", 5, "pcs", 0),
        ("CAB-B", "HANDLE", 6, "pcs", 2),
        ("CAB-B", "LOCK", 2, "pcs", 0),
        ("CAB-B", "PAINT", 520, "ml", 8),
        ("CAB-B", "WHEELSET", 1, "pcs", 0),
        ("CAB-B", "LABEL", 2, "pcs", 5),
        ("CART", "FRAME-S", 1, "pcs", 0),
        ("CART", "WHEELSET", 1, "pcs", 0),
        ("CART", "FOAM", 2400, "cm2", 12),
        ("CART", "HANDLE", 1, "pcs", 2),
        ("CART", "PAINT", 180, "ml", 8),
        ("FRAME-S", "TUBE", 4650, "mm", 6),
        ("FRAME-S", "CORNER", 4, "pcs", 0),
        ("FRAME-S", "SCREW-M5", 16, "pcs", 3),
        ("FRAME-S", "WELD-WIRE", 85, "g", 0),
        ("FRAME-L", "TUBE", 7900, "mm", 6),
        ("FRAME-L", "CORNER", 6, "pcs", 0),
        ("FRAME-L", "SCREW-M5", 24, "pcs", 3),
        ("FRAME-L", "WELD-WIRE", 140, "g", 0),
        ("DRAWER", "SHEET", 1850, "g", 9),
        ("DRAWER", "SLIDE", 1, "pcs", 0),
        ("DRAWER", "HANDLE", 1, "pcs", 2),
        ("DRAWER", "SCREW-M5", 10, "pcs", 3),
        ("DRAWER", "FOAM", 900, "cm2", 12),
        ("WHEELSET", "CASTOR", 4, "pcs", 0),
        ("WHEELSET", "PLATE", 2, "pcs", 0),
        ("WHEELSET", "NUT-M8", 16, "pcs", 4),
        ("WHEELSET", "SHEET", 640, "g", 9),
        ("CORNER", "PLATE", 2, "pcs", 0),
        ("CORNER", "SCREW-M5", 4, "pcs", 3),
        ("CORNER", "WELD-WIRE", 12, "g", 0),
        ("SLIDE", "RAIL", 2, "pcs", 0),
        ("SLIDE", "SCREW-M5", 6, "pcs", 3),
        ("SLIDE", "GREASE", 3.5, "g", 0),
        ("HANDLE", "GRIP", 1, "pcs", 4),
        ("HANDLE", "SCREW-M5", 2, "pcs", 3),
        ("HANDLE", "PAINT", 15, "ml", 8),
    ]
    make = {"FRAME-S": 17, "FRAME-L": 4, "DRAWER": 38, "WHEELSET": 21, "CORNER": 130, "SLIDE": 55, "HANDLE": 120}
    P = {  # stock, unit, safety, open order, arrival, pack, price per pack
        "GRIP": (140, "pcs", 40, 100, "2026-06-12", 25, "31.50"),
        "GREASE": (0.35, "kg", 0.2, 0, "", 0.4, "7.85"),
        "LOCK": (31, "pcs", 10, 0, "", 20, "88.00"),
        "PAINT": (9.5, "l", 5, 10, "2026-06-22", 12.5, "104.90"),
        "LABEL": (64, "pcs", 0, 0, "", 100, "12.40"),
        "FOAM": (6.2, "m2", 2, 8, "2026-06-15", 5, "47.25"),
        "TUBE": (148, "m", 30, 120, "2026-06-10", 6, "19.80"),
        "PLATE": (210, "pcs", 50, 0, "", 50, "36.00"),
        "SCREW-M5": (1350, "pcs", 500, 1000, "2026-06-18", 500, "14.75"),
        "WELD-WIRE": (4.4, "kg", 2, 0, "", 5, "28.60"),
        "SHEET": (96, "kg", 25, 150, "2026-06-09", 25, "41.30"),
        "RAIL": (85, "pcs", 20, 60, "2026-06-16", 10, "52.00"),
        "CASTOR": (44, "pcs", 16, 100, "2026-06-05", 8, "23.60"),
        "NUT-M8": (390, "pcs", 200, 0, "", 250, "9.90"),
    }
    F = {("ml", "l"): D(1000), ("cm2", "m2"): D(10000), ("mm", "m"): D(1000), ("g", "kg"): D(1000), ("pcs", "pcs"): D(1)}
    need = defaultdict(D)
    build = {k: D(v) for k, v in orders.items()}
    made = {}

    def explode(parent, n):
        for p, ch, q, u, s in B:
            if p == parent:
                need[ch] += n * D(str(q)) * (1 + D(s) / 100) / (F[u, P[ch][1]] if ch in P else 1)

    for k, v in orders.items():
        explode(k, D(v))
    for k in make:
        made[k] = max(0, math.ceil(need[k]) - make[k])
        explode(k, D(made[k]))
    rows, total = {}, D(0)
    for k, (st, u, sf, op, arr, pack, pr) in P.items():
        g = D(math.ceil(need[k])) if u == "pcs" else need[k]
        inc = D(op) if arr and arr <= "2026-06-15" else D(0)
        net = max(D(0), g + D(str(sf)) - D(str(st)) - inc)
        packs = math.ceil(net / D(str(pack)))
        cost = packs * D(pr)
        total += cost
        rows[k] = (float(g), float(net), packs, float(cost), u)
    f = lambda x: f"{x:.3f}".rstrip("0").rstrip(".")
    ref = {
        "outputs/purchase.csv": to_csv(["part", "gross", "net", "packs", "cost_eur"], [[k, f(r[0]), f(r[1]), r[2], f"{r[3]:.2f}"] for k, r in rows.items()]),
        "outputs/production.csv": to_csv(["assembly", "to_build"], [[k, v] for k, v in made.items()]),
        "outputs/total.json": json.dumps({"total_cost_eur": float(total)}),
    }

    def score(ud):
        c = Card()
        g = by_key(rows_of(ud, "outputs/purchase.csv"), "part")
        m = by_key(rows_of(ud, "outputs/production.csv"), "assembly")
        for k, v in made.items():
            c.add(f"build {k}", near(m.get(k, {}).get("to_build"), v), 1)
        for k, (gr, net, packs, cost, u) in rows.items():
            q = g.get(k, {})
            tol = 0.01 if u == "pcs" else 0.02
            c.add(f"{k}:gross", near(q.get("gross"), gr, tol), 1.5)
            c.add(f"{k}:net", near(q.get("net"), net, tol), 1)
            c.add(f"{k}:packs", near(q.get("packs"), packs) and near(q.get("cost_eur"), cost), 1.5)
        c.add("total", near((json_of(ud, "outputs/total.json") or {}).get("total_cost_eur") if isinstance(json_of(ud, "outputs/total.json"), dict) else None, float(total)), 4)
        return c

    prompt = f"""Plan the material for our June production. We build 46 CAB-A, 27 CAB-B and 58 CART; there is no stock of these three. The files are in {WS}/bom: `bom.csv` (parent, child, quantity per one parent, unit, scrap percent), `assemblies.csv` (our own sub-assemblies with their stock) and `parts.csv` (bought parts: stock, unit, safety stock, open purchase order and its arrival date, pack size, price per pack).

Rules
1. A child needs: number of parents to build x quantity x (1 + scrap percent / 100). Watch the units: bom.csv uses mm, g, ml and cm2 where parts.csv uses m, kg, l and m2.
2. A sub-assembly is taken from stock first; only the rest is built, and only the built ones need material. Add up its need from all parents (products and other sub-assemblies), round the sum up to a whole number, then take off the stock once.
3. `gross` of a bought part is its need summed over all parents. For parts counted in pcs, round this sum (not the single lines) up to a whole number. For the others keep it exact, to three decimals.
4. `net` = gross + safety stock - stock - open purchase order, never below 0. An open order counts only when it arrives on or before 15 June 2026.
5. `packs` is the net need divided by the pack size, rounded up; `cost_eur` is packs x price per pack.

Write to {OUT}:
- `production.csv` with the header `assembly,to_build` for the sub-assemblies, in the order of assemblies.csv.
- `purchase.csv` with the header `part,gross,net,packs,cost_eur`, one row for each part of parts.csv in that order, in the unit of parts.csv, also when nothing has to be bought.
- `total.json` with the key `total_cost_eur`.

We order from these files, so every number has to be right."""
    files = {
        "workspace/bom/bom.csv": to_csv(["parent", "child", "qty", "unit", "scrap_pct"], [list(x) for x in B]),
        "workspace/bom/assemblies.csv": to_csv(["assembly", "stock"], [[k, v] for k, v in make.items()]),
        "workspace/bom/parts.csv": to_csv(["part", "stock", "unit", "safety_stock", "open_order", "arrival", "pack_size", "price_per_pack_eur"], [[k, *v] for k, v in P.items()]),
    }
    m1 = {**ref, "outputs/purchase.csv": edit_csv(ref["outputs/purchase.csv"], lambda r: r if r[0] != "TUBE" else ["TUBE", "9999", "9999", "9", "1"])}
    return Task("bom", "calculation", prompt, files, score, ref, {"tube wrong": (m1, (93, 94.5)), "only production": ({"outputs/production.csv": ref["outputs/production.csv"]}, (9, 12))})


# ---------------------------------------------------------------- 11 proof: a report whose figures must agree with the tables


def proof() -> Task:
    R = random.Random(1111)
    REG = ["North", "East", "South", "West", "Export"]
    MON = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    sale = {r: [R.randrange(a, b) for _ in range(12)] for r, (a, b) in zip(REG, [(210, 420), (150, 330), (260, 480), (120, 290), (90, 380)])}
    cost = [R.randrange(520, 1050) for _ in range(12)]
    prev = {r: [R.randrange(int(sum(sale[r]) / 4 * 0.8), int(sum(sale[r]) / 4 * 1.12)) for _ in range(4)] for r in REG}
    tick = [(R.randrange(140, 390), R.randrange(4, 38)) for _ in range(12)]  # opened, still late
    staff = {r: (R.randrange(8, 31), R.randrange(0, 7), R.randrange(0, 5)) for r in REG}  # start, joined, left
    mon = [sum(sale[r][i] for r in REG) for i in range(12)]
    tot = sum(mon)
    reg = {r: sum(sale[r]) for r in REG}
    Q = [sum(mon[i * 3 : i * 3 + 3]) for i in range(4)]
    ptot = sum(map(sum, prev.values()))
    p1 = lambda a, b: f"{D(str(100 * a / b)).quantize(D('0.1'), ROUND_HALF_UP)}"
    order = sorted(REG, key=lambda r: -reg[r])
    gr = {r: 100 * (reg[r] / sum(prev[r]) - 1) for r in REG}
    end = {r: a + b - c for r, (a, b, c) in staff.items()}
    prof = [m - c for m, c in zip(mon, cost)]
    n = lambda x: f"{x:,}"
    med = sorted(mon)
    med = (med[5] + med[6]) / 2
    late = [100 * b / a for a, b in tick]
    # (sentence with {0}.. slots, right values, {slot: wrong value})
    L = [
        ("Sales in 2025 came to {0} thousand EUR, {1} % more than in 2024 ({2} thousand EUR).", [n(tot), p1(tot - ptot, ptot), n(ptot)], {1: p1(tot - ptot, tot)}),
        ("The first quarter brought {0}, the second {1}, the third {2} and the fourth {3} thousand EUR.", [n(q) for q in Q], {2: n(Q[2] - 90)}),
        ("The second half of the year was {0} thousand EUR ahead of the first half.", [n(Q[2] + Q[3] - Q[0] - Q[1])], {}),
        ("The strongest month was {0} with {1} thousand EUR, the weakest was {2} with {3} thousand EUR.", [MON[mon.index(max(mon))], n(max(mon)), MON[mon.index(min(mon))], n(min(mon))], {2: MON[mon.index(sorted(mon)[1])]}),
        ("Half of the months were above {0} thousand EUR (median).", [f"{med:,.1f}"], {0: f"{tot / 12:,.1f}"}),
        ("In {0} months sales were higher than in the month before.", [str(sum(b > a for a, b in zip(mon, mon[1:])))], {0: str(sum(b > a for a, b in zip(mon, mon[1:])) + 1)}),
        ("The largest region was {0} with {1} thousand EUR, a share of {2} %.", [order[0], n(reg[order[0]]), p1(reg[order[0]], tot)], {}),
        ("{0} followed with {1} thousand EUR and a share of {2} %.", [order[1], n(reg[order[1]]), p1(reg[order[1]], tot)], {2: p1(reg[order[1]] + 60, tot)}),
        ("The smallest region was {0} with {1} thousand EUR.", [order[4], n(reg[order[4]])], {1: n(reg[order[4]] + 100)}),
        ("The three smaller regions together reached {0} % of all sales.", [p1(sum(reg[r] for r in order[2:]), tot)], {0: p1(sum(reg[r] for r in order[2:]) - 130, tot)}),
        (
            "The fastest growth against 2024 was in {0} with {1} %, the weakest in {2} with {3} %.",
            [
                max(gr, key=gr.get),
                p1(reg[max(gr, key=gr.get)] - sum(prev[max(gr, key=gr.get)]), sum(prev[max(gr, key=gr.get)])),
                min(gr, key=gr.get),
                p1(reg[min(gr, key=gr.get)] - sum(prev[min(gr, key=gr.get)]), sum(prev[min(gr, key=gr.get)])),
            ],
            {1: p1(reg[max(gr, key=gr.get)] - sum(prev[max(gr, key=gr.get)]), reg[max(gr, key=gr.get)])},
        ),
        ("Export sold most in {0} and {1} thousand EUR in the whole fourth quarter.", [MON[sale["Export"].index(max(sale["Export"]))], n(sum(sale["Export"][9:]))], {1: n(sum(sale["Export"][8:11]))}),
        ("North was ahead of South in {0} of the twelve months.", [str(sum(a > b for a, b in zip(sale["North"], sale["South"])))], {0: str(sum(a > b for a, b in zip(sale["North"], sale["South"])) + 2)}),
        ("Costs added up to {0} thousand EUR, which leaves a profit of {1} thousand EUR or {2} % of sales.", [n(sum(cost)), n(tot - sum(cost)), p1(tot - sum(cost), tot)], {2: p1(tot - sum(cost), sum(cost))}),
        ("The best profit of a month was {0} thousand EUR in {1}.", [n(max(prof)), MON[prof.index(max(prof))]], {}),
        ("The number of months in which costs were higher than 85 % of sales was {0}.", [str(sum(c > 0.85 * m for c, m in zip(cost, mon)))], {0: str(sum(c > 0.85 * m for c, m in zip(cost, mon)) - 1)}),
        ("In the fourth quarter costs were {0} % of sales.", [p1(sum(cost[9:]), Q[3])], {0: p1(sum(cost[6:9]), Q[2])}),
        ("Customers opened {0} tickets, on average {1} per month.", [n(sum(a for a, _ in tick)), f"{D(str(sum(a for a, _ in tick) / 12)).quantize(D('0.1'), ROUND_HALF_UP)}"], {}),
        ("Of these, {0} were answered late, which is {1} %.", [n(sum(b for _, b in tick)), p1(sum(b for _, b in tick), sum(a for a, _ in tick))], {1: f"{sum(late) / 12:.1f}"}),
        (
            "The highest share of late answers was {0} % in {1}.",
            [p1(tick[late.index(max(late))][1], tick[late.index(max(late))][0]), MON[late.index(max(late))]],
            {1: MON[[b for _, b in tick].index(max(b for _, b in tick))] if [b for _, b in tick].index(max(b for _, b in tick)) != late.index(max(late)) else MON[(late.index(max(late)) + 1) % 12]},
        ),
        ("At the end of the year {0} people worked for us, {1} more than at the start.", [str(sum(end.values())), str(sum(end.values()) - sum(a for a, _, _ in staff.values()))], {1: str(sum(b for _, b, _ in staff.values()))}),
        (
            "Sales per person, counted at the end of the year, were {0} thousand EUR.",
            [f"{D(str(tot / sum(end.values()))).quantize(D('0.1'), ROUND_HALF_UP)}"],
            {0: f"{D(str(tot / sum(a for a, _, _ in staff.values()))).quantize(D('0.1'), ROUND_HALF_UP)}"},
        ),
        ("The region with the highest sales per person was {0}.", [max(REG, key=lambda r: reg[r] / end[r])], {0: sorted(REG, key=lambda r: -reg[r] / end[r])[1]}),
    ]
    secs = [("# Annual report 2025, draft\n\n## Sales", 0, 6), ("## Regions", 6, 13), ("## Costs and profit", 13, 17), ("## Service", 17, 20), ("## People", 20, 23)]
    planted = sum(len(w) for _, _, w in L)

    def render(wrong):
        out = []
        for h, a, b in secs:
            out += [h, ""] + ["- " + t.format(*[w.get(i, v) if wrong else v for i, v in enumerate(vals)]) for t, vals, w in L[a:b]] + [""]
        return "\n".join(out)

    for t, vals, w in L:
        for i, x in w.items():
            assert x != vals[i], t
    ref = {"workspace/report/report.md": render(False)}

    def slots(text, tmpl, k):
        pat = "".join(r"\s*(.+?)\s*" if re.fullmatch(r"\{\d\}", s) else r"\s+".join(map(re.escape, s.split())) for s in re.split(r"(\{\d\})", tmpl) if s.strip())
        m = re.search(r"^\s*-\s*" + pat + r"\s*$", text, re.M)
        return [g.strip(" *`") for g in m.groups()] if m else [None] * k

    def score(ud):
        c = Card()
        text = text_of(ud, "workspace/report/report.md") or ""
        for j, (t, vals, w) in enumerate(L):
            got = slots(text, t, len(vals))
            for i, v in enumerate(vals):
                same = got[i] is not None and (got[i] == v or num(got[i]) is not None and num(v) is not None and abs(num(got[i]) - num(v)) < 1e-9)
                if i in w:
                    c.add(f"line {j + 1} slot {i}", same)
                elif not same:
                    c.deduct(f"line {j + 1} slot {i} was right", 1)
        return c

    prompt = f"""Our annual report goes to the printer tonight and some of its figures do not agree with the tables. Check every statement in {WS}/report/report.md against the source tables in {WS}/report/data and correct the report in place.

- `sales_2025.csv`: sales by month and region in thousand EUR. `sales_2024.csv`: the year before, by quarter and region. `costs_2025.csv`: costs by month in thousand EUR. `tickets_2025.csv`: tickets opened in the month and how many of them were answered late. `staff_2025.csv`: people at the start of the year, joined and left, by region.
- The tables are right. Replace only the wrong values (numbers, names of months or regions) with the right ones, in the same notation as in the draft. Leave the wording, the order and all correct values exactly as they are, one statement per line.
- Percentages have one decimal, rounded half up. Growth is measured against 2024. Shares are shares of total sales. "Answered late" as a percentage of the year means all late tickets divided by all tickets. Sales per person of a region use the people of that region at the end of the year.

Finish with a list of what you changed."""
    T = lambda h, rows: to_csv(h, rows)
    files = {
        "workspace/report/report.md": render(True),
        "workspace/report/data/sales_2025.csv": T(["month", *REG], [[MON[i], *(sale[r][i] for r in REG)] for i in range(12)]),
        "workspace/report/data/sales_2024.csv": T(["quarter", *REG], [[f"Q{q + 1}", *(prev[r][q] for r in REG)] for q in range(4)]),
        "workspace/report/data/costs_2025.csv": T(["month", "costs"], [[MON[i], cost[i]] for i in range(12)]),
        "workspace/report/data/tickets_2025.csv": T(["month", "opened", "answered_late"], [[MON[i], *tick[i]] for i in range(12)]),
        "workspace/report/data/staff_2025.csv": T(["region", "start", "joined", "left"], [[r, *staff[r]] for r in REG]),
    }
    one = {"workspace/report/report.md": render(False).replace(L[2][1][0], "1")}
    return Task(
        "proof",
        "review of a document",
        prompt,
        files,
        score,
        ref,
        {"unchanged draft": ({"workspace/report/report.md": render(True)}, (0, 0)), "one right value broken": (one, (100 - 100 / planted - 0.1, 100 - 100 / planted + 0.1)), "deleted": ({"workspace/report/report.md": ""}, (0, 0))},
    )


# ---------------------------------------------------------------- 12 bills: yearly water bills from meter readings


def bills() -> Task:
    R = random.Random(1212)
    h = lambda x: D(x).quantize(D("0.01"), ROUND_HALF_UP)
    who = ["Aumann", "Bakery Holt", "Czerny", "Dreher", "Engel", "Fitness Loft", "Gerlach", "Hotel Birke", "Imhof", "Jahnke", "Krause", "Laundry Blum", "Mertens", "Nowak", "Oster", "Pohl"]
    rows, truth = [], {}
    for i, n in enumerate(who):
        biz = " " in n
        months = R.choice([12, 12, 12, 11, 10, 9, 7])
        use = R.randrange(420, 1400) if biz else R.randrange(38, 260)
        old = R.randrange(1200, 88000)
        swap = i in (3, 7, 12)
        roll = i in (4, 10)
        garden = R.choice([0, 0, 4, 18, 27, 41]) if not biz else 0
        if roll:
            old = 100000 - R.randrange(8, use - 5)
        gone = start = None
        if swap:
            part = R.randrange(10, use - 10)
            gone, start = old + part, R.randrange(0, 40)
            new = start + use - part
        else:
            new = (old + use) % 100000
        if biz:
            b1 = 40 * months
            water = min(use, b1) * D("1.71") + max(0, use - b1) * D("1.53")
        else:
            b1, b2 = 5 * months, 13 * months
            water = min(use, b1) * D("1.42") + max(0, min(use, b2) - b1) * D("1.87") + max(0, use - b2) * D("2.35")
        water = h(water)
        base = h(D("12.60" if biz else "7.20") * months)
        sew = h((use - max(0, garden - 5)) * D("2.12"))
        vat = h((water + base) * D("0.07"))
        total = water + base + sew + vat
        pre = h(total * D(R.randrange(70, 125)) / 100).quantize(D(1))
        cid = f"C{i + 1:02d}"
        rows.append([cid, n, "business" if biz else "household", months, old, new, "" if gone is None else gone, "" if start is None else start, garden, pre])
        truth[cid] = [float(x) for x in (use, water, base, sew, vat, total, total - pre)]
    cols = ["m3", "water_eur", "base_eur", "sewage_eur", "vat_eur", "total_eur", "balance_eur"]
    W = [1, 2, 1, 1, 1, 2, 1]
    summ = {"total_eur": r2(sum(t[5] for t in truth.values())), "to_collect_eur": r2(sum(t[6] for t in truth.values() if t[6] > 0)), "to_refund_eur": r2(-sum(t[6] for t in truth.values() if t[6] < 0))}
    ref = {"outputs/bills.csv": to_csv(["customer", *cols], [[k, int(t[0]), *(f"{x:.2f}" for x in t[1:])] for k, t in truth.items()]), "outputs/bills_summary.json": json.dumps(summ)}

    def score(ud):
        c = Card()
        got = by_key(rows_of(ud, "outputs/bills.csv"), "customer")
        for k, t in truth.items():
            for col, x, w in zip(cols, t, W):
                c.add(f"{k}:{col}", near(got.get(k, {}).get(col), x), w)
        s = json_of(ud, "outputs/bills_summary.json")
        s = s if isinstance(s, dict) else {}
        for k, x in summ.items():
            c.add(k, near(s.get(k), x), 3)
        return c

    prompt = f"""Work out the water bills for 2025 from {WS}/bills/readings.csv: customer number, name, type, number of months billed, reading at the start and at the end, for a meter that was replaced its last reading (`removed_at`) and the first reading of the new meter (`new_start`), the cubic metres of the garden meter, and what the customer has paid in advance in EUR.

Rules
1. Consumption in m3 is the end reading minus the start reading. The meters have five digits: when the end reading is lower than the start reading and the meter was not replaced, it has passed 99999 and gone on at 0. With a replaced meter the consumption is (removed_at - start reading) + (end reading - new_start).
2. The months column says how many months are billed.
3. Households pay 1.42 EUR per m3 for the first 5 m3 per billed month, 1.87 EUR for the part from 5 to 13 m3 per billed month and 2.35 EUR for everything above (with 12 months: up to 60, from 60 to 156, above 156 m3). Businesses pay 1.71 EUR for the first 40 m3 per billed month and 1.53 EUR for the rest.
4. The base fee per billed month is 7.20 EUR for households and 12.60 EUR for businesses.
5. Sewage costs 2.12 EUR per m3 of the consumption. What the garden meter shows above 5 m3 is taken off the consumption for this item only.
6. VAT is 7 % on water plus base fee. Sewage is free of VAT.
7. Water, base fee, sewage and VAT are each rounded to cents, half up. The total is their sum, the balance is the total minus the advance payments (negative when the customer gets money back).

Write to {OUT}:
- `bills.csv` with the header `customer,m3,water_eur,base_eur,sewage_eur,vat_eur,total_eur,balance_eur`, one row per customer number in the order of the file, two decimals for the amounts.
- `bills_summary.json` with the keys total_eur (sum of the totals), to_collect_eur (sum of the positive balances) and to_refund_eur (sum of the negative balances as a positive number).

The bills go out today: fill in every row, check your arithmetic and correct it before you finish."""
    files = {"workspace/bills/readings.csv": to_csv(["customer", "name", "type", "months", "start", "end", "removed_at", "new_start", "garden_m3", "paid_eur"], rows)}
    m1 = {**ref, "outputs/bills.csv": edit_csv(ref["outputs/bills.csv"], lambda r: [*r[:4], "0.00", *r[5:]])}
    m2 = {**ref, "outputs/bills.csv": edit_csv(ref["outputs/bills.csv"], lambda r: r if r[0] < "C09" else None)}
    return Task("bills", "billing", prompt, files, score, ref, {"no sewage": (m1, (85, 92)), "half the customers": (m2, (50, 58))})


# ---------------------------------------------------------------- registry and command line

BUILD = {"recon": recon, "audit": audit, "payroll": payroll, "tariff": tariff, "bugfix": bugfix, "rota": rota, "incident": incident, "config": config, "actions": actions, "bom": bom, "proof": proof, "bills": bills}


def task(key: str) -> Task:
    return BUILD[key]()


def lay(files: dict[str, str], ud: Path) -> None:
    for rel, text in files.items():
        p = ud / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")


def digest(t: Task) -> str:
    """Hash of what the agent gets and of what counts as right."""
    return hashlib.sha256(json.dumps([t.key, t.prompt, t.files, t.reference], sort_keys=True).encode()).hexdigest()[:16]


def selftest(only: str | None = None) -> None:
    bad = 0
    for key in [only] if only else BUILD:
        t = task(key)
        assert digest(t) == digest(task(key)), "not deterministic"

        def run(*layers):
            with tempfile.TemporaryDirectory() as d:
                for f in layers:
                    lay(f, Path(d))
                return t.score(Path(d))

        r, e, u = run(t.files, t.reference), run({}), run(t.files)
        checks = [("reference", r.score, 100, 100), ("empty", e.score, 0, 0), ("seed only", u.score, 0, 0)] + [(n, run(t.files, f).score, a, b) for n, (f, (a, b)) in t.mistakes.items()]
        for n, s, a, b in checks:
            ok = a <= s <= b
            bad += not ok
            print(f"{'ok  ' if ok else 'FAIL'} {key:9} {n:26} {s:6} expected {a:.1f}-{b:.1f}" + ("" if ok or n != "reference" else f" lost {r.lost()}"))
        print(f"     {key:9} {t.kind}; {len(r.items)} checks, {len(t.prompt)} chars request, {sum(map(len, t.files.values()))} chars files, {digest(t)}")
    print("SELFTEST", "FAILED" if bad else "PASSED")
    sys.exit(bool(bad))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "selftest":
        selftest(*a[1:])
    elif a[0] == "seeds":
        lay(task(a[1]).files, Path(a[2]))
    elif a[0] == "ref":
        lay(task(a[1]).reference, Path(a[2]))
    elif a[0] == "show":
        t = task(a[1])
        print(t.prompt)
        [print(f"\n=== {k}\n{v}") for k, v in t.files.items()]
    elif a[0] == "score":
        c = task(a[1]).score(Path(a[2]))
        print(c.score, c.lost())
    elif a[0] == "hash":
        [print(k, digest(task(k))) for k in BUILD]
