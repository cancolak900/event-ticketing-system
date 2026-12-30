"""Publishes Catalog's outbox."""
from app import store
from app.config import get_settings
from app.logs import configure_logging
from app.messaging import Worker


def main() -> None:
    configure_logging()
    Worker(get_settings().rabbitmq_url, {}, store.relay_outbox, relay_every=1).run()


if __name__ == "__main__":
    main()
