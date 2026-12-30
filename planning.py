"""Illustrative scenarios only. Currency is entered in dollars, to whole cents."""

from decimal import Decimal, InvalidOperation


def scenario(budget, cost, attendance):
    try:
        funds, price, visits = (Decimal(str(v)) for v in (budget, cost, attendance))
    except InvalidOperation:
        raise ValueError("Enter all three inputs") from None
    if (
        any(
            not v.is_finite() or v < 0 or v > 10**12 or v != v.quantize(Decimal(".01"))
            for v in (funds, price, visits)
        )
        or price == 0
    ):
        raise ValueError(
            "Use nonnegative values up to 1 trillion, two decimals at most and positive cost."
        )
    events = int(funds // price)
    return events, events * visits, events * price, funds - events * price


def components(row):
    if not row["short_sleep_pct"]:
        return "Missing estimate"
    return "Wide" if float(row["ci_high"]) - float(row["ci_low"]) >= 10 else "Under 10 pp"
