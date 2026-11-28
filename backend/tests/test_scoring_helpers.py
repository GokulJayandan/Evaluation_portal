from decimal import Decimal

import pytest


def test_decimal_aggregate_is_exact():
    scores = [Decimal("19.10"), Decimal("20.20"), Decimal("0.70")]
    assert sum(scores, Decimal(0)) == Decimal("40.00")
    assert (sum(scores, Decimal(0)) / len(scores)).quantize(Decimal("0.0001")) == Decimal("13.3333")


@pytest.mark.parametrize("score,places,valid", [(Decimal("2.50"), 2, True), (Decimal("2.501"), 2, False), (Decimal("0"), 0, True)])
def test_precision_policy(score, places, valid):
    normalized = score.quantize(Decimal(1).scaleb(-places))
    assert (score == normalized) is valid
