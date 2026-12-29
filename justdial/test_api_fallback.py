"""The last-known-good fallback wrapped around the 7 public endpoints in
justdial/api.py: live success is untouched, a block falls back to the
persisted last good answer (marked cached/stale), a failed request never
overwrites what's there, and different businesses/searches never mix."""
import json

import pytest

import cache
import persistent_cache
from justdial import api, fetch
from scraper_errors import Unavailable


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    """Each test gets its own fallback DB and a clean in-memory TTL cache,
    so one test's successful cached_call entry can't mask another test's
    simulated failure."""
    monkeypatch.setattr(persistent_cache, "DB_PATH", str(tmp_path / "fb.sqlite"))
    monkeypatch.setattr(persistent_cache, "_conn", None)
    monkeypatch.setattr(cache, "_store", {})
    yield


def _blocked(*_a, **_k):
    raise fetch.JustdialBlocked("HTTP 403 for test")


def test_live_success_passes_through_unchanged(monkeypatch):
    monkeypatch.setattr(api, "fetch_detail", lambda docid: {"docid": docid})
    monkeypatch.setattr(api.parsers, "parse_detail", lambda data: {"id": data["docid"], "name": "Taj"})
    result = api.company_details("022P2000023")
    assert result == {"id": "022P2000023", "name": "Taj"}


def test_403_with_cache_serves_stale_data(monkeypatch):
    monkeypatch.setattr(api, "fetch_detail", lambda docid: {"docid": docid})
    monkeypatch.setattr(api.parsers, "parse_detail", lambda data: {"id": data["docid"], "name": "Taj"})
    api.company_details("022P2000023")                 # live, gets persisted
    cache._store.clear()                                # force the live path on the next call
    monkeypatch.setattr(api, "fetch_detail", _blocked)
    result = api.company_details("022P2000023")
    assert result["name"] == "Taj"
    assert result["data_source"] == "cached"
    assert result["is_stale"] is True


def test_403_without_any_cache_raises_unavailable(monkeypatch):
    monkeypatch.setattr(api, "fetch_detail", _blocked)
    with pytest.raises(Unavailable):
        api.company_details("never-fetched-before")


def test_failed_request_never_overwrites_the_last_good_entry(monkeypatch):
    monkeypatch.setattr(api, "fetch_detail", lambda docid: {"docid": docid})
    monkeypatch.setattr(api.parsers, "parse_detail", lambda data: {"id": data["docid"], "name": "Original"})
    api.company_details("docX")
    cache._store.clear()
    monkeypatch.setattr(api, "fetch_detail", _blocked)
    assert api.company_details("docX")["name"] == "Original"
    assert api.company_details("docX")["name"] == "Original"        # a second failure still doesn't touch it

    key = "company_details:" + json.dumps({"company": "docX"}, sort_keys=True)
    assert persistent_cache.get(key)["name"] == "Original"


def test_different_businesses_never_mix_in_the_fallback(monkeypatch):
    monkeypatch.setattr(api, "fetch_detail", lambda docid: {"docid": docid})
    monkeypatch.setattr(api.parsers, "parse_detail", lambda data: {"id": data["docid"], "name": f"Biz-{data['docid']}"})
    api.company_details("docA")
    api.company_details("docB")
    cache._store.clear()
    monkeypatch.setattr(api, "fetch_detail", _blocked)
    assert api.company_details("docA")["name"] == "Biz-docA"
    assert api.company_details("docB")["name"] == "Biz-docB"


def test_different_search_params_never_mix(monkeypatch):
    def fake_results(city, search, ncatid=None):
        return {"props": {"pageProps": {}}}
    monkeypatch.setattr(api, "fetch_results", fake_results)
    monkeypatch.setattr(api.parsers, "parse_search", lambda props: {
        "query": "x", "city": "Pune", "area": None, "title": None, "category": None,
        "is_free_text": True, "results": [], "docids": [], "search_id": None,
    })
    pune = api.companies_search({"text": "ictpos"}, city="Pune")
    cache._store.clear()
    monkeypatch.setattr(api, "fetch_results", _blocked)
    # a different (city, text) pair was never cached -> no stale fallback for it
    with pytest.raises(Unavailable):
        api.companies_search({"text": "something else"}, city="Mumbai")
    # the one that *was* fetched falls back fine
    cached = api.companies_search({"text": "ictpos"}, city="Pune")
    assert cached["data_source"] == "cached"
    assert cached["city"] == pune["city"]


def test_response_metadata_does_not_break_dict_shape(monkeypatch):
    monkeypatch.setattr(api, "fetch_detail", lambda docid: {"docid": docid})
    monkeypatch.setattr(api.parsers, "parse_detail", lambda data: {"id": data["docid"], "name": "Taj",
                                                                    "contact": {"phone": "123"}})
    api.company_details("stale-doc")
    cache._store.clear()
    monkeypatch.setattr(api, "fetch_detail", _blocked)
    result = api.company_details("stale-doc")
    assert isinstance(result, dict)
    assert result["contact"] == {"phone": "123"}          # original keys all still present
    assert set(result) >= {"id", "name", "contact", "data_source", "is_stale"}
