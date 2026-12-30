from typing import Annotated

from fastapi import APIRouter, Header, Response

from app import bookings
from app.auth import Customer
from app.routers.common import Db, Page, PageSize, booking_out, booking_page, errors
from app.schemas import BookingIn, BookingOut, BookingPage, QuoteIn, QuoteOut

router = APIRouter(prefix="/api/v1", tags=["Bookings"])

IdempotencyKey = Annotated[str, Header(
    min_length=8, max_length=80,
    description="Unique per booking attempt (for example a UUID). Repeating a request with the same key returns "
                "the original booking.",
)]


@router.post("/quotes", responses=errors(401, 403, 404, 409, 422), summary="Price a selection")
def create_quote(data: QuoteIn, db: Db, user: Customer) -> QuoteOut:
    category, p = bookings.quote(db, data.category_id, data.quantity)
    return QuoteOut(category_id=category.id, quantity=p.quantity, unit_price=p.unit_price,
                    member_unit_price=p.member_unit_price, subtotal=p.subtotal, discount=p.discount, total=p.total,
                    available=category.available)


@router.post("/bookings", status_code=201, summary="Book tickets",
             responses=errors(401, 403, 404, 409, 422, 503)
             | {200: {"model": BookingOut, "description": "Repeated request: the original booking"}})
def create_booking(data: BookingIn, db: Db, user: Customer, response: Response,
                   idempotency_key: IdempotencyKey) -> BookingOut:
    booking, created = bookings.create_booking(
        db, user.id, idempotency_key, data.category_id, data.quantity, data.expected_total)
    if not created:
        response.status_code = 200
    response.headers["Location"] = f"/api/v1/bookings/{booking.reference}"
    return booking_out(booking)


@router.get("/bookings", responses=errors(401, 403, 422), summary="List my bookings")
def my_bookings(db: Db, user: Customer, page: Page = 1, page_size: PageSize = 20) -> BookingPage:
    items, total = bookings.list_bookings(db, page, page_size, user_id=user.id)
    return booking_page(items, total, page, page_size)


@router.get("/bookings/{reference}", responses=errors(401, 403, 404), summary="Get one of my bookings")
def get_booking(reference: str, db: Db, user: Customer) -> BookingOut:
    return booking_out(bookings.get_booking(db, user.id, reference))


@router.post("/bookings/{reference}/cancel", responses=errors(401, 403, 404, 409), summary="Cancel a booking",
             description="Allowed until 24 hours before the start. Cancelling twice has no further effect.")
def cancel_booking(reference: str, db: Db, user: Customer) -> BookingOut:
    return booking_out(bookings.cancel_booking(db, user.id, reference))
