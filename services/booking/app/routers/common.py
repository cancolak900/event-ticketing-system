from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app import rules
from app.db import get_session
from app.errors import ErrorResponse
from app.models import Booking, Occurrence, TicketCategory
from app.schemas import BookingOut, BookingPage, CategoryOut, OccurrenceOut

Db = Annotated[Session, Depends(get_session)]
Page = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(alias="pageSize", ge=1, le=100)]


def errors(*statuses: int) -> dict:
    return {s: {"model": ErrorResponse} for s in statuses}


def category_out(c: TicketCategory) -> CategoryOut:
    return CategoryOut(id=c.id, name=c.name, price=c.price, member_price=rules.member_unit_price(c.price),
                       capacity=c.capacity, available=c.available)


def occurrence_out(o: Occurrence) -> OccurrenceOut:
    problem = rules.sales_problem(datetime.now(UTC), o.sales_open_at, o.sales_close_at, o.starts_at)
    return OccurrenceOut(id=o.id, event_id=o.event_id, starts_at=o.starts_at, sales_open_at=o.sales_open_at,
                         sales_close_at=o.sales_close_at, on_sale=problem is None,
                         categories=[category_out(c) for c in o.categories])


def booking_out(b: Booking) -> BookingOut:
    starts = b.occurrence.starts_at
    return BookingOut(
        reference=b.reference, status=b.status, event_id=b.event_id, event_name=b.event_name,
        occurrence_id=b.occurrence_id, starts_at=starts, category_id=b.category_id, category_name=b.category_name,
        quantity=b.quantity, unit_price=b.unit_price, discount=b.discount, total=b.total, created_at=b.created_at,
        cancelled_at=b.cancelled_at,
        cancellable=b.status == "CONFIRMED" and rules.can_cancel(datetime.now(UTC), starts),
    )


def booking_page(items: list[Booking], total: int, page: int, page_size: int) -> BookingPage:
    return BookingPage(items=[booking_out(b) for b in items], page=page, page_size=page_size, total_items=total,
                       total_pages=-(-total // page_size))
