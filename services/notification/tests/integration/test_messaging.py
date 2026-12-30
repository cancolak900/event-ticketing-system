"""Retry and dead-letter behaviour against a real RabbitMQ (use a separate vhost)."""
import time
import uuid

import pika
import pytest

from app import messaging
from app.config import get_settings
from app.messaging import MAX_ATTEMPTS, Message, Unavailable, Worker

QUEUE = "notification.bookings"


@pytest.fixture
def run():
    """Runs a worker with the given handler until `done()` or five seconds have passed."""
    url = get_settings().rabbitmq_url
    setup = Worker(url, {})
    setup.connect()
    for name in messaging.QUEUES:
        for queue in (name, f"{name}.retry", f"{name}.dead"):
            setup._out.queue_purge(queue)

    def _run(handler, done, **options):
        worker = Worker(url, {QUEUE: handler}, **options)
        worker.connect()
        deadline = time.monotonic() + 5
        while not done() and time.monotonic() < deadline:
            worker.step(0.05)
        worker.step(0.05)
        worker._connection.close()
        return done()

    _run.publish = lambda m: setup.publish(m)
    _run.count = lambda q: setup._out.queue_declare(q, passive=True).method.message_count
    _run.dead = lambda: setup._out.basic_get(f"{QUEUE}.dead", auto_ack=True)
    yield _run
    setup._connection.close()


def message():
    return Message(str(uuid.uuid4()), "BookingCreated", {"n": 1})


def test_failed_message_is_retried_and_then_succeeds(run):
    calls = []

    def flaky(m):
        calls.append(m)
        if len(calls) == 1:
            raise RuntimeError("first time fails")

    m = message()
    run.publish(m)
    assert run(flaky, lambda: len(calls) == 2)
    assert calls == [m, m] and run.count(f"{QUEUE}.dead") == 0


def test_message_that_always_fails_ends_in_the_dead_queue(run):
    calls = []

    def broken(m):
        calls.append(m.id)
        raise RuntimeError("cannot be processed")

    m = message()
    run.publish(m)
    assert run(broken, lambda: run.count(f"{QUEUE}.dead") == 1)
    assert calls == [m.id] * MAX_ATTEMPTS
    assert run.dead()[1].message_id == m.id


def test_outage_does_not_use_up_attempts(run):
    calls = []

    def outage(m):
        calls.append(m.id)
        if len(calls) <= MAX_ATTEMPTS + 2:
            raise Unavailable("DynamoDB")

    run.publish(message())
    assert run(outage, lambda: len(calls) == MAX_ATTEMPTS + 3)
    assert run.count(f"{QUEUE}.dead") == 0


def test_messages_wait_while_the_consumer_is_down(run):
    for _ in range(3):
        run.publish(message())
    seen = []
    assert run(lambda m: seen.append(m.id), lambda: len(seen) == 3)


def test_message_is_delivered_again_if_the_worker_dies_before_ack(run):
    run.publish(message())
    connection = pika.BlockingConnection(pika.URLParameters(get_settings().rabbitmq_url))
    while connection.channel().basic_get(QUEUE)[0] is None:
        time.sleep(0.05)
    connection.close()  # no ack
    seen = []
    assert run(seen.append, lambda: len(seen) == 1)


def test_failing_outbox_does_not_stop_consuming(run):
    def relay(_):
        raise RuntimeError("database down")

    run.publish(message())
    seen = []
    assert run(seen.append, lambda: len(seen) == 1, relay=relay)
