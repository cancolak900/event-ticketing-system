from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

Category = Literal["CONCERT", "THEATRE", "SPORT"]
Status = Literal["DRAFT", "PUBLISHED", "ARCHIVED"]
PosterType = Literal["image/jpeg", "image/png", "image/webp"]
Name = Annotated[str, Field(min_length=1, max_length=200)]
Place = Annotated[str, Field(min_length=1, max_length=120)]
Description = Annotated[str, Field(max_length=5000)]


class Schema(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, str_strip_whitespace=True)


class Input(Schema):
    model_config = ConfigDict(extra="forbid")


class EventIn(Input):
    name: Name = Field(examples=["Blue Hour Trio"])
    category: Category
    venue: Place = Field(examples=["Yeldeğirmeni Sahnesi"])
    city: Place = Field(examples=["Istanbul"])
    description: Description = ""


class EventPatch(Input):
    name: Name | None = None
    category: Category | None = None
    venue: Place | None = None
    city: Place | None = None
    description: Description | None = None
    status: Literal["PUBLISHED", "ARCHIVED"] | None = None


class EventOut(Schema):
    id: str
    name: str
    category: Category
    venue: str
    city: str
    description: str
    status: Status
    poster_url: str | None
    rating: float | None = Field(description="Average rating, or null before the first review")
    review_count: int
    updated_at: datetime


class EventPage(Schema):
    items: list[EventOut]
    next_cursor: str | None


class InternalEvent(Schema):
    id: str
    organizer_id: str
    name: str
    status: Status
    version: int


class PosterUploadIn(Input):
    content_type: PosterType


class PosterUploadOut(Schema):
    """Send a multipart POST to `url` with all `fields` first and the image as `file` last."""

    upload_id: str
    url: str
    fields: dict[str, str]
    max_bytes: int
    expires_in: int


class PosterConfirmIn(Input):
    upload_id: Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class EventSummary(Schema):
    """An event with its next matching date and the cheapest ticket of that date.

    With `sort=price` (`-price`) it is the cheapest (dearest) matching ticket of all dates.
    """

    id: str
    name: str
    category: Category
    venue: str
    city: str
    poster_url: str | None
    rating: float | None
    review_count: int
    starts_at: datetime
    ticket_name: str
    price: int
    member_price: int


class SearchPage(Schema):
    items: list[EventSummary]
    page: int
    page_size: int
    total_items: int
    total_pages: int


class ReviewIn(Input):
    author: Annotated[str, Field(min_length=1, max_length=40)] = Field(examples=["Mert T."])
    rating: Annotated[int, Field(ge=1, le=5)]
    comment: Annotated[str, Field(min_length=1, max_length=2000)]


class ReviewOut(Schema):
    id: str
    author: str
    rating: int
    comment: str
    created_at: datetime


class ReviewPage(Schema):
    items: list[ReviewOut]
    next_cursor: str | None
