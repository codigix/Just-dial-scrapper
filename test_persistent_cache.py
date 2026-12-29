"""Tests for persistent_cache.py: survives a reopened connection, never
mixes keys, last write wins."""
import os

import persistent_cache as pc


def test_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "DB_PATH", str(tmp_path / "fb.sqlite"))
    monkeypatch.setattr(pc, "_conn", None)
    pc.remember("a:1", {"name": "Taj Mahal Palace"})
    assert pc.get("a:1") == {"name": "Taj Mahal Palace"}


def test_missing_key_returns_none(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "DB_PATH", str(tmp_path / "fb.sqlite"))
    monkeypatch.setattr(pc, "_conn", None)
    assert pc.get("nope") is None


def test_survives_closing_and_reopening_the_connection(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "DB_PATH", str(tmp_path / "fb.sqlite"))
    monkeypatch.setattr(pc, "_conn", None)
    pc.remember("company:022P2000023", {"name": "Taj Mahal Palace"})
    pc.close()
    assert pc.get("company:022P2000023") == {"name": "Taj Mahal Palace"}


def test_different_keys_never_mix(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "DB_PATH", str(tmp_path / "fb.sqlite"))
    monkeypatch.setattr(pc, "_conn", None)
    pc.remember("search:pune:ictpos", {"city": "Pune", "results": [1]})
    pc.remember("search:mumbai:taj", {"city": "Mumbai", "results": [2]})
    assert pc.get("search:pune:ictpos") == {"city": "Pune", "results": [1]}
    assert pc.get("search:mumbai:taj") == {"city": "Mumbai", "results": [2]}


def test_overwrite_keeps_latest_only(tmp_path, monkeypatch):
    monkeypatch.setattr(pc, "DB_PATH", str(tmp_path / "fb.sqlite"))
    monkeypatch.setattr(pc, "_conn", None)
    pc.remember("company:x", {"rating": 4.0})
    pc.remember("company:x", {"rating": 4.5})
    assert pc.get("company:x") == {"rating": 4.5}
