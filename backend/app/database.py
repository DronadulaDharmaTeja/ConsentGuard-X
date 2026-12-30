from fastapi import Request
from redis import Redis
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from .config import Settings


def database(settings: Settings):
    # Bound each API process so bursts queue instead of exhausting local Postgres.
    return create_engine(settings.database_url.get_secret_value(), pool_pre_ping=True,
                         pool_size=5, max_overflow=1, pool_timeout=5,
                         connect_args={"timeout": 4}, hide_parameters=True)


def cache(settings: Settings):
    return Redis.from_url(settings.redis_url.get_secret_value(),
                          socket_timeout=2, socket_connect_timeout=2, retry_on_timeout=False)


def session_for(request: Request):
    with Session(request.app.state.engine, info={"settings": request.app.state.settings}) as session:
        yield session

