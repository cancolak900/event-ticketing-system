from datetime import UTC, datetime, timedelta

import pytest

from app import rules

NOW = datetime(2027, 1, 10, 12, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)


def test_member_discount_is_15_percent():
    price = rules.price_for(45000, 2)
    assert (price.subtotal, price.discount, price.total) == (90000, 13500, 76500)


@pytest.mark.parametrize("unit, member", [(1, 1), (3, 3), (10, 9), (333, 283), (0, 0)])
def test_discounted_price_rounds_half_up_to_a_whole_kurus(unit, member):
    assert rules.member_unit_price(unit) == member


def test_total_is_always_quantity_times_the_displayed_member_price():
    price = rules.price_for(333, 7)
    assert price.total == 7 * 283
    assert price.subtotal - price.discount == price.total


@pytest.mark.parametrize("quantity", [0, -1, 11])
def test_quantity_outside_1_to_10_is_refused(quantity):
    with pytest.raises(ValueError):
        rules.price_for(45000, quantity)


def test_negative_price_is_refused():
    with pytest.raises(ValueError):
        rules.price_for(-1, 1)


@pytest.mark.parametrize("opens, closes, starts, expected", [
    (-1, 1, 2, None),
    (1, 2, 3, "SALES_NOT_OPEN"),
    (-2, -1, 1, "SALES_CLOSED"),
    (-2, 0, 1, "SALES_CLOSED"),
    (0, 1, 2, None),
    (-3, -2, -1, "EVENT_STARTED"),
])
def test_tickets_are_sold_only_inside_the_sale_period(opens, closes, starts, expected):
    assert rules.sales_problem(NOW, NOW + opens * HOUR, NOW + closes * HOUR, NOW + starts * HOUR) == expected


def test_cancellation_closes_exactly_24_hours_before_the_start():
    assert rules.can_cancel(NOW, NOW + 24 * HOUR + timedelta(seconds=1))
    assert not rules.can_cancel(NOW, NOW + 24 * HOUR)
    assert not rules.can_cancel(NOW, NOW - HOUR)


def test_sale_period_must_be_ordered_and_end_before_the_event():
    assert rules.schedule_problem(NOW, NOW + HOUR, NOW + HOUR) is None
    assert "open before" in rules.schedule_problem(NOW, NOW, NOW + HOUR)
    assert "no later" in rules.schedule_problem(NOW, NOW + 2 * HOUR, NOW + HOUR)
