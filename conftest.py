import pytest

from backend import db


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    """Give every test a freshly seeded database of its own."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    db.seed()
