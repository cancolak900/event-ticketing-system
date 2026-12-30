"""Business rules without I/O. All money is an integer number of kurus (1 TRY = 100)."""
from dataclasses import dataclass
from datetime import datetime, timedelta

MEMBER_DISCOUNT_PERCENT = 15
MAX_TICKETS_PER_BOOKING = 10
CANCELLATION_CUTOFF = timedelta(hours=24)


@dataclass(frozen=True)
class Price:
    unit_price: int
    member_unit_price: int
    quantity: int

    @property
    def subtotal(self) -> int:
        return self.unit_price * self.quantity

    @property
    def total(self) -> int:
        return self.member_unit_price * self.quantity

    @property
    def discount(self) -> int:
        return self.subtotal - self.total


def member_unit_price(unit_price: int) -> int:
    """15% off, rounded half up per ticket, so the total is always quantity x the price shown."""
    return (unit_price * (100 - MEMBER_DISCOUNT_PERCENT) + 50) // 100


def price_for(unit_price: int, quantity: int) -> Price:
    if unit_price < 0:
        raise ValueError("price cannot be negative")
    if not 1 <= quantity <= MAX_TICKETS_PER_BOOKING:
        raise ValueError(f"quantity must be between 1 and {MAX_TICKETS_PER_BOOKING}")
    return Price(unit_price, member_unit_price(unit_price), quantity)


def sales_problem(now: datetime, opens: datetime, closes: datetime, starts: datetime) -> str | None:
    """Why tickets cannot be sold now, as an error code, or None when they can."""
    if now >= starts:
        return "EVENT_STARTED"
    if now < opens:
        return "SALES_NOT_OPEN"
    if now >= closes:
        return "SALES_CLOSED"
    return None


def can_cancel(now: datetime, starts: datetime) -> bool:
    return starts - now > CANCELLATION_CUTOFF


def schedule_problem(opens: datetime, closes: datetime, starts: datetime) -> str | None:
    if opens >= closes:
        return "Sales must open before they close."
    if closes > starts:
        return "Sales must close no later than the start of the event."
    return None
