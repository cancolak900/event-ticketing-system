from datetime import datetime
from typing import Annotated

from fastapi import FastAPI, Query
from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

from app import store
from app.auth import CurrentUser
from app.errors import ErrorResponse, install_error_handlers
from app.logs import install_logging
from app.metrics import install_metrics

app = FastAPI(
    title="Gişe Notification API",
    version="1.0.0",
    description="Booking confirmations, date changes, cancellations and reminders. Times are UTC.",
    docs_url="/api/v1/notification/docs",
    openapi_url="/api/v1/notification/openapi.json",
    redoc_url=None,
)
install_logging(app)
install_metrics(app)
install_error_handlers(app)


class Schema(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class NotificationOut(Schema):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "id": "0d6f2b1c-8a35-4e79-b1f4-7c2e9a5d3b60", "kind": "BookingCreated",
        "title": "You are booked for Blue Hour Trio", "reference": "GS-7K4M9QXA",
        "text": "2 tickets, Standing, 19 Feb 2027, 20:30. Paid ₺765.00. Your reference is GS-7K4M9QXA.",
        "createdAt": "2027-01-20T09:12:44Z"}]})

    id: str
    kind: str
    title: str
    text: str
    reference: str
    created_at: datetime


class NotificationPage(Schema):
    items: list[NotificationOut]
    next_cursor: str | None


@app.get("/api/v1/notifications", tags=["Notifications"], summary="List my notifications, newest first",
         responses={s: {"model": ErrorResponse} for s in (401, 422, 503)})
def my_notifications(user: CurrentUser, limit: Annotated[int, Query(ge=1, le=100)] = 20,
                     cursor: Annotated[str | None, Query(max_length=300)] = None) -> NotificationPage:
    items, next_cursor = store.list_notifications(user.id, limit, cursor)
    return NotificationPage(items=[NotificationOut(**{k: i[k] for k in
                            ("id", "kind", "title", "text", "reference", "createdAt")}) for i in items],
                            next_cursor=next_cursor)


@app.get("/health", include_in_schema=False)
def health() -> dict[str, str]:
    return {"service": "notification", "status": "ok"}
