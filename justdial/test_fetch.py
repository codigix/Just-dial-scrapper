from justdial import fetch


def test_learn_build_id_when_another_thread_already_did(monkeypatch):
    monkeypatch.setitem(fetch._build, "id", "old-id")
    html = '<script id="__NEXT_DATA__" type="application/json">{"buildId": "new-id"}</script>'
    assert fetch._learn_build_id(html, "old-id")
    assert fetch._learn_build_id(html, "old-id")      # second request sent with the old id
    assert not fetch._learn_build_id(html, "new-id")  # a genuine 404
