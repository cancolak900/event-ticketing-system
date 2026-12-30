"""Turns booking events into customer notifications. Delivery is simulated: they are stored and logged."""
import logging

from botocore.exceptions import BotoCoreError, ClientError

from app import store
from app.config import get_settings
from app.logs import configure_logging
from app.messaging import Message, Unavailable, Worker
from app.texts import notification_for

log = logging.getLogger("notification")
STATUS = {"BookingCreated": "CONFIRMED", "BookingRescheduled": "CONFIRMED", "BookingCancelled": "CANCELLED"}


def handle_booking_event(message: Message) -> None:
    booking = message.payload
    title, text = notification_for(message.type, booking)
    try:
        store.save_booking_state(booking, STATUS[message.type])
        added = store.add_notification(message.id, booking["userId"], message.type, title, text,
                                       store.utc(booking["occurredAt"]), booking["reference"])
    except (ClientError, BotoCoreError) as e:
        if isinstance(e, ClientError) and e.response["Error"]["Code"] == "ValidationException":
            raise  # the message is the problem, not DynamoDB
        raise Unavailable("DynamoDB") from e
    log.info("notification sent" if added else "duplicate message ignored",
             extra={"fields": {"messageId": message.id, "reference": booking["reference"], "kind": message.type}})


if __name__ == "__main__":
    configure_logging()
    Worker(get_settings().rabbitmq_url, {"notification.bookings": handle_booking_event}).run()
