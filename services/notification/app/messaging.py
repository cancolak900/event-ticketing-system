"""RabbitMQ plumbing shared by all workers. Every service has an identical copy; CI checks that.

Each queue has two companions:
  <queue>.retry   holds a failed message for RETRY_DELAY_MS, then RabbitMQ returns it to <queue>
  <queue>.dead    keeps messages that failed MAX_ATTEMPTS times, for inspection and replay

Delivery is at least once: handlers must accept repeated and out-of-order messages.
"""
import json
import logging
import os
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pika
from pika.exceptions import AMQPError

log = logging.getLogger("worker")

EXCHANGE = "gise.events"
MAX_ATTEMPTS = 3
RETRY_DELAY_MS = int(os.environ.get("RETRY_DELAY_MS", "5000"))
HEARTBEAT = Path("/tmp/worker-heartbeat")

# Every worker declares all queues, so nothing published before a consumer's first start is lost.
QUEUES = {
    "booking.event-refs": ["EventUpdated"],
    "catalog.search-index": ["EventUpdated", "TicketAvailabilityChanged"],
    "catalog.attendance": ["BookingCreated", "BookingRescheduled", "BookingCancelled"],
    "catalog.ratings": ["ReviewSubmitted"],
    "notification.bookings": ["BookingCreated", "BookingRescheduled", "BookingCancelled"],
}


class Unavailable(Exception):
    """A dependency is down. The message is fine, so it is retried until the dependency is back."""


@dataclass(frozen=True)
class Message:
    id: str
    type: str
    payload: dict


Handler = Callable[[Message], None]
Relay = Callable[[Callable[[Message], None]], int]


def _fields(message_id: str, kind: str, **more) -> dict:
    return {"fields": {"messageId": message_id, "type": kind, **more}}


class Worker:
    """Consumes queues and, optionally, relays an outbox. `relay(publish)` returns how many it published."""

    def __init__(self, url: str, handlers: dict[str, Handler], relay: Relay | None = None, relay_every: float = 0.5):
        self._url, self._handlers, self._relay, self._relay_every = url, handlers, relay, relay_every
        self._stopping = False
        self._next_relay = 0.0

    def stop(self, *_) -> None:
        self._stopping = True

    def run(self) -> None:
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        pause = 1
        while not self._stopping:
            try:
                self.connect()
                pause = 1
                log.info("worker connected", extra={"fields": {"queues": list(self._handlers)}})
                while not self._stopping:
                    self.step()
                self._connection.close()
            except (AMQPError, OSError) as e:
                log.warning("broker connection lost, reconnecting in %ss: %s", pause, type(e).__name__)
                time.sleep(pause)
                pause = min(pause * 2, 15)

    def connect(self) -> None:
        self._connection = pika.BlockingConnection(pika.URLParameters(self._url))
        self._out = self._connection.channel()
        self._out.confirm_delivery()
        self._declare()
        channel = self._connection.channel()
        channel.basic_qos(prefetch_count=20)
        for queue, handler in self._handlers.items():
            channel.basic_consume(queue, lambda ch, method, props, body, q=queue, h=handler:
                                  self._on_message(ch, method, props, body, q, h))

    def _declare(self) -> None:
        self._out.exchange_declare(EXCHANGE, "topic", durable=True)
        for queue, types in QUEUES.items():
            # One active consumer per queue keeps updates in order; extra workers are hot standbys.
            self._out.queue_declare(queue, durable=True, arguments={"x-single-active-consumer": True})
            self._out.queue_declare(f"{queue}.dead", durable=True)
            self._out.queue_declare(f"{queue}.retry", durable=True, arguments={
                "x-message-ttl": RETRY_DELAY_MS, "x-dead-letter-exchange": "", "x-dead-letter-routing-key": queue})
            for kind in types:
                self._out.queue_bind(queue, EXCHANGE, kind)

    def step(self, wait: float = 0.2) -> None:
        self._connection.process_data_events(time_limit=wait)
        HEARTBEAT.touch()
        if self._relay and time.monotonic() >= self._next_relay:
            try:
                published = self._relay(self.publish)
            except AMQPError:
                raise
            except Exception:
                log.exception("outbox relay failed, trying again")
                published = 0
                self._next_relay = time.monotonic() + 2
            else:
                self._next_relay = 0 if published else time.monotonic() + self._relay_every

    def publish(self, message: Message) -> None:
        """Returns only after RabbitMQ has confirmed the message."""
        self._out.basic_publish(
            EXCHANGE, message.type, json.dumps(message.payload).encode(),
            pika.BasicProperties(message_id=message.id, type=message.type, delivery_mode=2,
                                 content_type="application/json"), mandatory=True)
        log.info("message published", extra=_fields(message.id, message.type))

    def _on_message(self, channel, method, props, body: bytes, queue: str, handler: Handler) -> None:
        attempt = (props.headers or {}).get("x-attempt", 1)
        started = time.perf_counter()
        try:
            handler(Message(props.message_id, props.type, json.loads(body)))
        except Unavailable as e:
            self._move(queue, "retry", props, body, attempt)
            log.warning("dependency unavailable, message will be retried: %s", e,
                        extra=_fields(props.message_id, props.type, queue=queue))
        except Exception:
            target = "retry" if attempt < MAX_ATTEMPTS else "dead"
            self._move(queue, target, props, body, attempt + 1)
            log.exception("message failed", extra=_fields(props.message_id, props.type, queue=queue, attempt=attempt,
                                                          movedTo=target))
        else:
            log.info("message processed", extra=_fields(
                props.message_id, props.type, queue=queue, attempt=attempt,
                durationMs=round((time.perf_counter() - started) * 1000, 1)))
        # Acknowledged only now: if the worker dies earlier, RabbitMQ delivers the message again.
        channel.basic_ack(method.delivery_tag)

    def _move(self, queue: str, target: str, props, body: bytes, attempt: int) -> None:
        self._out.basic_publish("", f"{queue}.{target}", body, pika.BasicProperties(
            message_id=props.message_id, type=props.type, delivery_mode=2, content_type="application/json",
            headers={"x-attempt": attempt}), mandatory=True)
