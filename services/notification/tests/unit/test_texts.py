import pytest

from app.texts import notification_for

BOOKING = {"eventName": "Blue Hour Trio", "quantity": 2, "categoryName": "Balcony", "reference": "GS-23456789",
           "startsAt": "2027-02-19T17:30:00+00:00", "total": 102000}


def test_confirmation_shows_local_time_and_price():
    title, text = notification_for("BookingCreated", BOOKING)
    assert title == "You are booked for Blue Hour Trio"
    assert "2 tickets, Balcony, 19 Feb 2027, 20:30" in text and "₺1,020.00" in text and "GS-23456789" in text


def test_cancellation_and_new_date():
    assert "refunded" in notification_for("BookingCancelled", BOOKING)[1]
    assert "19 Feb 2027, 20:30" in notification_for("BookingRescheduled", BOOKING)[1]


def test_unknown_kind_is_an_error():
    with pytest.raises(ValueError):
        notification_for("SomethingElse", BOOKING)
