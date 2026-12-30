from datetime import datetime
from zoneinfo import ZoneInfo

ISTANBUL = ZoneInfo("Europe/Istanbul")


def money(kurus: int) -> str:
    return f"₺{kurus // 100:,}.{kurus % 100:02d}"


def when(starts_at: str) -> str:
    return f"{datetime.fromisoformat(starts_at).astimezone(ISTANBUL):%d %b %Y, %H:%M}"


def tickets(n: int) -> str:
    return "1 ticket" if n == 1 else f"{n} tickets"


def notification_for(kind: str, b: dict) -> tuple[str, str]:
    """Title and text of the message a customer sees."""
    if kind == "BookingCreated":
        return (f"You are booked for {b['eventName']}",
                f"{tickets(b['quantity'])}, {b['categoryName']}, {when(b['startsAt'])}. "
                f"Paid {money(b['total'])}. Your reference is {b['reference']}.")
    if kind == "BookingRescheduled":
        return (f"{b['eventName']} has a new date",
                f"It now starts on {when(b['startsAt'])}. Your booking {b['reference']} is still valid.")
    if kind == "BookingCancelled":
        return (f"Your booking for {b['eventName']} is cancelled",
                f"{money(b['total'])} was refunded for booking {b['reference']}.")
    raise ValueError(f"no text for {kind}")
