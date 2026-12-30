import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.rules import MAX_TICKETS_PER_BOOKING

Kurus = Annotated[int, Field(ge=0, le=100_000_000, description="Amount in kurus (45000 = 450.00 TRY)")]
Quantity = Annotated[int, Field(ge=1, le=MAX_TICKETS_PER_BOOKING)]
Capacity = Annotated[int, Field(ge=1, le=200_000)]
CategoryName = Annotated[str, Field(min_length=1, max_length=80)]


class Schema(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel, populate_by_name=True, from_attributes=True, str_strip_whitespace=True
    )


class Input(Schema):
    model_config = ConfigDict(extra="forbid")


class CategoryIn(Input):
    name: CategoryName = Field(examples=["General admission"])
    price: Kurus = Field(examples=[45000])
    capacity: Capacity = Field(examples=[120])


class CategoryPatch(Input):
    name: CategoryName | None = None
    price: Kurus | None = None
    capacity: Capacity | None = None


class OccurrenceIn(Input):
    starts_at: AwareDatetime = Field(examples=["2027-02-19T17:30:00Z"])
    sales_open_at: AwareDatetime = Field(examples=["2027-01-15T07:00:00Z"])
    sales_close_at: AwareDatetime = Field(examples=["2027-02-19T15:00:00Z"])
    categories: list[CategoryIn] = Field(default=[], max_length=20)


class OccurrencePatch(Input):
    starts_at: AwareDatetime | None = None
    sales_open_at: AwareDatetime | None = None
    sales_close_at: AwareDatetime | None = None


class CategoryOut(Schema):
    id: uuid.UUID
    name: str
    price: int
    member_price: int
    capacity: int
    available: int


class OccurrenceOut(Schema):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "id": "3f0a7c52-6d1e-4b8f-9a57-0c2f4e8b1d63", "eventId": "5a1c9e3b7d2f4860a1b2c3d4e5f60718",
        "startsAt": "2027-02-19T17:30:00Z", "salesOpenAt": "2027-01-15T07:00:00Z",
        "salesCloseAt": "2027-02-19T15:00:00Z", "onSale": True, "categories": [{
            "id": "b81d5f0e-2c47-4f7a-8e19-64a3d9c0f2ab", "name": "Standing", "price": 45000, "memberPrice": 38250,
            "capacity": 120, "available": 37}]}]})

    id: uuid.UUID
    event_id: str
    starts_at: datetime
    sales_open_at: datetime
    sales_close_at: datetime
    on_sale: bool
    categories: list[CategoryOut]


class QuoteIn(Input):
    category_id: uuid.UUID
    quantity: Quantity = Field(examples=[2])


class QuoteOut(Schema):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "categoryId": "b81d5f0e-2c47-4f7a-8e19-64a3d9c0f2ab", "quantity": 2, "currency": "TRY", "unitPrice": 45000,
        "memberUnitPrice": 38250, "subtotal": 90000, "discount": 13500, "total": 76500, "available": 37}]})

    category_id: uuid.UUID
    quantity: int
    currency: Literal["TRY"] = "TRY"
    unit_price: int
    member_unit_price: int
    subtotal: int
    discount: int
    total: int
    available: int


class BookingIn(QuoteIn):
    expected_total: Kurus | None = Field(
        default=None, description="Total shown to the customer. The booking is refused if the price has changed since."
    )


class BookingOut(Schema):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "reference": "GS-7K4M9QXA", "status": "CONFIRMED", "eventId": "5a1c9e3b7d2f4860a1b2c3d4e5f60718",
        "eventName": "Blue Hour Trio", "occurrenceId": "3f0a7c52-6d1e-4b8f-9a57-0c2f4e8b1d63",
        "startsAt": "2027-02-19T17:30:00Z", "categoryId": "b81d5f0e-2c47-4f7a-8e19-64a3d9c0f2ab",
        "categoryName": "Standing", "quantity": 2, "currency": "TRY", "unitPrice": 45000, "discount": 13500,
        "total": 76500, "createdAt": "2027-01-20T09:12:44Z", "cancelledAt": None, "cancellable": True}]})

    reference: str
    status: Literal["CONFIRMED", "CANCELLED"]
    event_id: str
    event_name: str
    occurrence_id: uuid.UUID
    starts_at: datetime
    category_id: uuid.UUID
    category_name: str
    quantity: int
    currency: Literal["TRY"] = "TRY"
    unit_price: int
    discount: int
    total: int
    created_at: datetime
    cancelled_at: datetime | None
    cancellable: bool


class BookingPage(Schema):
    items: list[BookingOut]
    page: int
    page_size: int
    total_items: int
    total_pages: int
