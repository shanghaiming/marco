"""reset_cache must clear lru_cache'd fetchers of the connector's module (stale-worker bug)."""
from functools import lru_cache

from app.connectors import akshare as ak_module
from app.connectors.akshare import AKShareConnector


def test_reset_cache_clears_lru_fetchers(monkeypatch):
    calls = {"n": 0}

    @lru_cache(maxsize=1)
    def _fake_fetch():
        calls["n"] += 1
        return calls["n"]

    monkeypatch.setattr(ak_module, "_fake_fetch_for_test", _fake_fetch, raising=False)
    assert _fake_fetch() == 1
    assert _fake_fetch() == 1
    AKShareConnector().reset_cache()
    assert _fake_fetch() == 2
