from importlib import import_module

import pytest
from sqlalchemy import create_engine


@pytest.mark.parametrize("name", [
    "fastapi", "uvicorn", "pydantic_settings", "alembic", "redis", "httpx",
])
def test_dependency_import(name):
    assert import_module(name)


def test_postgres_driver_loads_without_connecting():
    engine = create_engine("postgresql+pg8000://")
    try:
        assert engine.dialect.name == "postgresql"
        assert engine.driver == "pg8000"
    finally:
        engine.dispose()

