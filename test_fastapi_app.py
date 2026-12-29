"""Tests for the /business/details area parameter (fastapi_app.py)."""
from unittest.mock import patch

from fastapi.testclient import TestClient

from fastapi_app import app
from scraper_errors import NotFound, Unavailable, UpstreamError

client = TestClient(app)


def _fake_search(name="Taj Mahal Palace"):
    return {"results": [{"id": name, "name": name}]}


@patch("fastapi_app.company_find")
def test_existing_request_without_area_still_works(mock_find):
    mock_find.return_value = _fake_search()
    resp = client.get("/business/details", params={"name": "Taj Mahal Palace", "city": "Mumbai"})
    assert resp.status_code == 200
    assert resp.json() == {"query": "Taj Mahal Palace", "city": "Mumbai", "results": mock_find.return_value["results"]}
    mock_find.assert_called_once()
    _, kwargs = mock_find.call_args
    assert kwargs["city"] == "Mumbai"
    assert kwargs["area"] is None


@patch("fastapi_app.company_find")
def test_pune_with_pimpri_chinchwad_area_is_forwarded(mock_find):
    mock_find.return_value = _fake_search()
    resp = client.get("/business/details", params={"name": "ICTPOS Solutions", "city": "Pune", "area": "Pimpri-Chinchwad"})
    assert resp.status_code == 200
    _, kwargs = mock_find.call_args
    assert kwargs["city"] == "Pune"
    assert kwargs["area"] == "Pimpri-Chinchwad"


@patch("fastapi_app.company_find")
def test_pune_with_pimpri_area_is_forwarded(mock_find):
    mock_find.return_value = _fake_search()
    resp = client.get("/business/details", params={"name": "ICTPOS Solutions", "city": "Pune", "area": "Pimpri"})
    assert resp.status_code == 200
    _, kwargs = mock_find.call_args
    assert kwargs["city"] == "Pune"
    assert kwargs["area"] == "Pimpri"


@patch("fastapi_app.company_find")
def test_mumbai_without_area_still_works(mock_find):
    mock_find.return_value = _fake_search()
    resp = client.get("/business/details", params={"name": "Taj Mahal Palace", "city": "Mumbai"})
    assert resp.status_code == 200
    _, kwargs = mock_find.call_args
    assert kwargs["area"] is None


@patch("fastapi_app.company_find")
def test_empty_area_behaves_like_no_area(mock_find):
    mock_find.return_value = _fake_search()
    resp = client.get("/business/details", params={"name": "Taj Mahal Palace", "city": "Mumbai", "area": ""})
    assert resp.status_code == 200
    _, kwargs = mock_find.call_args
    assert kwargs["area"] is None


@patch("fastapi_app.company_find")
def test_invalid_city_retains_existing_404(mock_find):
    mock_find.side_effect = NotFound("Justdial does not list a city called 'pcmc , pune'")
    resp = client.get("/business/details", params={"name": "MP Digital Solutions", "city": "pcmc , pune"})
    assert resp.status_code == 404
    assert "pcmc , pune" in resp.json()["error"]


@patch("fastapi_app.company_find")
def test_response_json_structure_unchanged(mock_find):
    mock_find.return_value = _fake_search()
    resp = client.get("/business/details", params={"name": "Taj Mahal Palace", "city": "Mumbai", "area": "Andheri"})
    assert set(resp.json().keys()) == {"query", "city", "results"}


@patch("fastapi_app.company_find")
def test_upstream_blocked_returns_503_with_retry_after(mock_find):
    mock_find.side_effect = Unavailable("no cached data available")
    resp = client.get("/business/details", params={"name": "Taj Mahal Palace", "city": "Mumbai"})
    assert resp.status_code == 503
    assert resp.json()["error_code"] == "UPSTREAM_BLOCKED"
    assert resp.headers["retry-after"] == "120"


@patch("fastapi_app.company_find")
def test_plain_upstream_error_still_returns_502(mock_find):
    mock_find.side_effect = UpstreamError("transport failure")
    resp = client.get("/business/details", params={"name": "Taj Mahal Palace", "city": "Mumbai"})
    assert resp.status_code == 502
    assert "error_code" not in resp.json()


@patch("fastapi_app.company_find")
def test_saved_answer_is_flagged_stale(mock_find):
    mock_find.return_value = {**_fake_search(), "data_source": "cached", "is_stale": True}
    body = client.get("/business/details", params={"name": "Taj Mahal Palace", "city": "Mumbai"}).json()
    assert body["is_stale"] is True
    assert body["data_source"] == "cached"
