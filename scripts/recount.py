"""Recount the published numbers from the workbook in plain Python.

It shares nothing with the package: no DuckDB, no SQL, another Excel reader. It follows the written
definitions in docs/measures.md, so a mistake in the model shows up here as a difference.
Amounts are whole thousandths of a pound. Takes about half a minute and prints JSON.

--hours changes the window for invoice corrections, to see how much the 24-hour rule matters.
"""

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

from openpyxl import load_workbook

WORKBOOK = Path("data/raw/uci-online-retail-ii/online_retail_II.xlsx")
PRODUCT_CODE = re.compile(r"[0-9]{5}[A-Z]{0,2}|DCGS.*|PADS|SP1002")
ONE_DAY = timedelta(hours=24)


class Line(NamedTuple):
    invoice: str
    code: str
    description: str | None
    quantity: int
    at: datetime
    price: int
    customer: int | None
    country: str

    @property
    def amount(self):
        return self.quantity * self.price

    @property
    def is_credit_note(self):
        return self.invoice.startswith("C")


def read_sheet(number):
    """One worksheet as typed lines. Refuses a value that does not fit whole units or thousandths of a pound."""
    lines = []
    sheet = load_workbook(WORKBOOK, read_only=True, data_only=True).worksheets[number]
    for invoice, code, description, quantity, at, price, customer, country in sheet.iter_rows(min_row=2, values_only=True):
        thousandths = round(price * 1000)
        if quantity != int(quantity) or abs(price * 1000 - thousandths) > 1e-6:
            raise ValueError(f"Unexpected number in {invoice} {code}")
        lines.append(
            Line(
                str(invoice).strip().upper(), str(code).strip().upper(), None if description is None else str(description),
                int(quantity), at, thousandths, None if customer is None else int(customer), country.strip(),
            )
        )
    return lines


def one_ledger(first, second):
    """Both sheets hold the same days in December 2010. Keep one copy, and only if the copies are identical."""
    start, end = min(line.at for line in second), max(line.at for line in first)
    shared = [line for line in first if line.at >= start]
    if Counter(shared) != Counter(line for line in second if line.at <= end):
        raise ValueError("The shared days differ between the sheets")
    return [line for line in first if line.at < start] + second, shared


def close_latest(numbered, opens):
    """Walk through one group in time order. An opening line goes on the pile, a closing line takes the top one."""
    pile, pairs = [], {}
    for key, line in numbered:
        if opens(line):
            pile.append(key)
        elif pile:
            pairs[key] = pile.pop()
    return pairs


def pair_by(lines, group, opens):
    """Pairs {closing key: opening key} inside every group. At the same minute, opening lines come first."""
    groups = defaultdict(list)
    for key, line in lines:
        groups[group(line)].append((key, line))
    pairs = {}
    for members in groups.values():
        members.sort(key=lambda item: (item[1].at, not opens(item[1]), int(re.sub(r"\D", "", item[1].invoice)), item[0]))
        pairs.update(close_latest(members, opens))
    return pairs


def recount(window=ONE_DAY):
    with ProcessPoolExecutor(2) as pool:
        first, second = pool.map(read_sheet, (0, 1))
    ledger, shared = one_ledger(first, second)

    sales, credits, manual_credits = {}, {}, {}
    for key, line in enumerate(ledger):
        if line.price == 0:
            continue
        if PRODUCT_CODE.fullmatch(line.code):
            if line.is_credit_note != (line.quantity < 0) or line.price < 0:
                raise ValueError(f"{line.invoice} is neither a sale nor a credit")
            (credits if line.is_credit_note else sales)[key] = line
        elif line.code == "M" and line.is_credit_note and line.amount <= -100_000:
            manual_credits[key] = line

    def known(*groups):
        return [(key, line) for lines in groups for key, line in lines.items() if line.customer is not None]

    # A credit reverses the latest open sale to the same customer with the same product, price and units.
    sale_of = pair_by(known(sales, credits), lambda x: (x.customer, x.code, x.price, abs(x.quantity)), lambda x: x.quantity > 0)

    # A manual credit that names no product counts when it equals a sale to that customer in the 24 hours before it.
    used = set(sale_of.values())
    by_amount = defaultdict(list)
    for key, line in known(sales):
        by_amount[line.customer, line.amount].append(key)
    for key, line in sorted(known(manual_credits), key=lambda item: (item[1].at, item[0])):
        open_sales = [
            sale for sale in by_amount[line.customer, -line.amount]
            if sale not in used and timedelta(0) <= line.at - sales[sale].at <= ONE_DAY
        ]
        if open_sales:
            sale_of[key] = max(open_sales, key=lambda sale: (sales[sale].at, sale))
            used.add(sale_of[key])
            credits[key] = line._replace(code=sales[sale_of[key]].code)

    # Invoice corrections, first kind: reversed in full within the window.
    waited = {credit: credits[credit].at - sales[sale].at for credit, sale in sale_of.items()}
    reversed_soon = {credit: sale_of[credit] for credit, wait in waited.items() if wait <= window}

    # Second kind: the same customer is invoiced for the same product and units within the window after the credit.
    taken = set(reversed_soon) | set(reversed_soon.values())
    rest = [(key, line) for key, line in known(sales, credits) if key not in taken and line.code != "M"]
    invoiced_again = {}
    for sale, credit in pair_by(rest, lambda x: (x.customer, x.code, abs(x.quantity)), lambda x: x.quantity < 0).items():
        if sales[sale].at - credits[credit].at <= window:
            if credit in sale_of:
                invoiced_again[credit] = sale_of[credit]
            elif sales[sale].amount == -credits[credit].amount and sale not in used:
                invoiced_again[credit] = sale
    corrected = {key for pair in (reversed_soon, invoiced_again) for both in pair.items() for key in both}

    months = defaultdict(lambda: [0, 0, 0, 0])
    for lines, column, sign in ((sales, 0, 1), (credits, 1, -1)):
        for key, line in lines.items():
            month = months[f"{line.at:%Y-%m}"]
            month[column] += sign * line.amount
            if key in corrected:
                month[column + 2] += sign * line.amount

    first_bought = {}
    for _, line in known(sales):
        bought = (line.customer, line.code)
        first_bought[bought] = min(line.at, first_bought.get(bought, line.at))
    timing = defaultdict(lambda: [0, 0])
    for key, line in credits.items():
        if key in invoiced_again:
            group = "Invoiced again within 24 hours"
        elif key in waited:
            limits = (("Within 1 hour", 1), ("1 to 24 hours", 24), ("1 to 7 days", 7 * 24), ("7 to 30 days", 30 * 24))
            group = next((name for name, hours in limits if waited[key] <= timedelta(hours=hours)), "Over 30 days")
        elif line.at >= first_bought.get((line.customer, line.code), datetime.max):
            group = "Bought before, no matching sale"
        else:
            group = "No identifiable earlier sale"
        timing[group][0] += 1
        timing[group][1] -= line.amount

    large = {key: line for key, line in sales.items() if line.amount >= 5_000_000}
    soon = [line.amount for key, line in large.items() if key in set(reversed_soon.values())]
    patterns = style_patterns(
        {key: line for key, line in sales.items() if key not in corrected},
        {key: line for key, line in credits.items() if key not in corrected},
    )
    gross, credited, corrected_gross, corrected_credit = map(sum, zip(*months.values()))
    return {
        "workbook": [len(first) + len(second), total(first) + total(second)],
        "shared_days": [len(shared), total(shared)],
        "ledger": [len(ledger), total(ledger)],
        "product_lines": [len(sales) + len(credits), total(sales.values()) + total(credits.values())],
        "orders": len({line.invoice for line in sales.values()}),
        "reversed_within_24h": [len(reversed_soon), sum(sales[sale].amount for sale in reversed_soon.values())],
        "invoiced_again": [len(invoiced_again), -sum(credits[credit].amount for credit in invoiced_again)],
        "rate_as_booked": round(credited / gross, 6),
        "rate_without_corrections": round((credited - corrected_credit) / (gross - corrected_gross), 6),
        "months": dict(sorted(months.items())),
        "timing": dict(sorted(timing.items())),
        "from_5000": [len(large), len(soon), sum(soon)],
        "persistent": patterns["persistent"],
        "late_burst": patterns["late_burst"],
    }


def style_patterns(sales, credits):
    """Styles whose credits stand out. A style is the five-digit code without its colour and size letters."""
    sold, credited = defaultdict(list), defaultdict(list)
    for lines, styles in ((sales, sold), (credits, credited)):
        for line in lines.values():
            styles[line.code[:5] if line.code[:5].isdigit() else line.code].append(line)
    average = len(credits) / len(sales)
    found = {"persistent": [], "late_burst": []}
    for style, notes in credited.items():
        invoiced = sold.get(style, [])
        if len(notes) < 20 or not invoiced:
            continue
        per_month = Counter(line.at.year * 12 + line.at.month - 1 for line in notes)
        peak, start = max((per_month[month] + per_month.get(month + 1, 0), month) for month in per_month)
        before = sum(line.at < datetime(start // 12, start % 12 + 1, 1) for line in invoiced)
        if peak >= 0.6 * len(notes) and before >= 0.95 * len(invoiced):
            found["late_burst"].append(style)
        elif (
            len(notes) >= 30
            and len(per_month) >= 6
            and len({line.customer for line in notes} - {None}) >= 20
            and total(invoiced) >= 5_000_000
            and wilson_low(min(len(notes), len(invoiced)), len(invoiced)) > 2 * average
        ):
            found["persistent"].append(style)
    return {name: sorted(styles) for name, styles in found.items()}


def wilson_low(hits, tries, z=1.96):
    """Lower end of the 95% Wilson interval for a share."""
    share = hits / tries
    middle = share + z * z / (2 * tries)
    margin = z * math.sqrt(share * (1 - share) / tries + z * z / (4 * tries * tries))
    return (middle - margin) / (1 + z * z / tries)


def total(lines):
    return sum(line.amount for line in lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--hours", type=float, default=24)
    print(json.dumps(recount(timedelta(hours=parser.parse_args().hours)), indent=1))
