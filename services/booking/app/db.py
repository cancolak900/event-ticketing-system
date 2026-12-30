from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


@lru_cache
def get_engine() -> Engine:
    s = get_settings()
    return create_engine(
        s.database_url,
        pool_size=s.db_pool_size,
        max_overflow=s.db_max_overflow,
        pool_timeout=5,
        pool_pre_ping=True,
    )


def get_session() -> Iterator[Session]:
    """One session per request. Services commit; anything uncommitted is rolled back on close."""
    with sessionmaker(get_engine(), expire_on_commit=False)() as session:
        yield session
