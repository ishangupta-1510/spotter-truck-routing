import pytest
from django.core.cache import cache

from trips import routing


@pytest.fixture(autouse=True)
def clean_state(monkeypatch):
    cache.clear()
    monkeypatch.setattr(routing._throttle, "min_interval", 0.0)
    yield
    cache.clear()
