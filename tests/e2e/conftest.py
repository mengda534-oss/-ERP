import pytest

from tests.conftest import database, migrated

__all__ = ["database", "migrated"]


@pytest.fixture
def isolated_api(migrated, monkeypatch):
    address, engine = migrated
    monkeypatch.setenv("DATABASE_URL", address.get_secret_value())
    monkeypatch.setenv("WEB_ORIGIN", "http://127.0.0.1:5173")
    return engine
