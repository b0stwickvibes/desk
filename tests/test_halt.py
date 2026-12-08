from __future__ import annotations

import json
import urllib.error

import pytest

from desk import halt


class _Resp:
    def __init__(self, rows): self._b = json.dumps(rows).encode()
    def read(self): return self._b
    def __enter__(self): return self
    def __exit__(self, *a): return False


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "http://x")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "k")
    monkeypatch.setattr(halt, "_LOCAL_HALTED", False)


def _serve(monkeypatch, rows=None, exc=None, seen=None):
    def fake(req, timeout=0):
        if seen is not None:
            seen.append(req)
        if exc:
            raise exc
        return _Resp(rows)
    monkeypatch.setattr(halt.urllib.request, "urlopen", fake)


def test_not_halted_allows_entries(monkeypatch) -> None:
    _serve(monkeypatch, [{"halted": False}])
    halt.assert_entries_allowed()
    assert halt.halt_status()["entries_allowed"] is True


def test_halted_blocks_entries(monkeypatch) -> None:
    _serve(monkeypatch, [{"halted": True}])
    with pytest.raises(halt.OperatorHaltActive):
        halt.assert_entries_allowed()


def test_missing_table_is_unavailable_not_halted(monkeypatch) -> None:
    _serve(monkeypatch, exc=urllib.error.HTTPError("u", 404, "nf", {}, None))
    with pytest.raises(halt.OperatorHaltUnavailable, match="does not exist"):
        halt.assert_entries_allowed()
    s = halt.halt_status()
    assert s["entries_allowed"] is False and s["halted"] is None and s["readable"] is False


def test_unreadable_row_fails_closed(monkeypatch) -> None:
    for rows in ([], [{"halted": "no"}], [{"halted": True}, {"halted": True}]):
        _serve(monkeypatch, rows)
        with pytest.raises(halt.OperatorHaltUnavailable):
            halt.assert_entries_allowed()


def test_missing_settings_fails_closed(monkeypatch) -> None:
    monkeypatch.delenv("SUPABASE_URL")
    with pytest.raises(halt.OperatorHaltUnavailable):
        halt.assert_entries_allowed()


def test_reads_the_desk_schema(monkeypatch) -> None:
    seen: list = []
    _serve(monkeypatch, [{"halted": False}], seen=seen)
    halt.assert_entries_allowed()
    assert "desk_config" in seen[0].full_url
    assert seen[0].get_header("Accept-profile") == "desk"


def test_latch_persists_and_clear_confirms(monkeypatch) -> None:
    _serve(monkeypatch, [{"halted": True}])
    halt.latch_halt()
    assert halt._LOCAL_HALTED is True
    _serve(monkeypatch, [{"halted": False}])
    halt.clear_halt()
    assert halt._LOCAL_HALTED is False


def test_http_exceptions_are_unavailable_not_raw(monkeypatch) -> None:
    import http.client
    _serve(monkeypatch, exc=http.client.IncompleteRead(b""))
    assert halt.halt_status()["readable"] is False
