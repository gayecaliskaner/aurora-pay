"""Transfer fee calculation. See docs/FEE-POLICY.md."""

from decimal import Decimal, ROUND_HALF_UP


def fee_for(amount: Decimal) -> Decimal:
    if amount >= 1000:
        rate = Decimal("0.0025")
    else:
        rate = Decimal("0.005")
    return (amount * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
