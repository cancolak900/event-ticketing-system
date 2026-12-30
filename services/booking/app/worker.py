"""Publishes Booking's outbox and keeps the local copy of event data up to date."""
from collections.abc import Callable

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.logs import configure_logging
from app.messaging import Message, Unavailable, Worker
from app.models import OutboxEvent
from app.offers import save_event_ref

BATCH = 100


def relay_outbox(publish: Callable[[Message], None]) -> int:
    """A crash between publishing and commit sends messages again, which consumers accept."""
    with Session(get_engine()) as session:
        rows = session.scalars(
            select(OutboxEvent).where(OutboxEvent.published_at.is_(None))
            .order_by(OutboxEvent.sequence).limit(BATCH).with_for_update(skip_locked=True)
        ).all()
        for row in rows:
            publish(Message(str(row.event_id), row.type, row.payload))
            row.published_at = func.now()
        session.commit()
        return len(rows)


def handle_event_updated(message: Message) -> None:
    try:
        with Session(get_engine()) as session:
            save_event_ref(session, message.payload)
            session.commit()
    except OperationalError as e:
        raise Unavailable("PostgreSQL") from e


if __name__ == "__main__":
    configure_logging()
    Worker(get_settings().rabbitmq_url, {"booking.event-refs": handle_event_updated}, relay_outbox).run()
