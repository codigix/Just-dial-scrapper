"""The last known-good answer per cache key, kept on disk so a block that
starts after a restart can still be served something. Independent of
cache.py: it holds no TTL, is never consulted on the happy path, and a
failed request never overwrites what's here.

    JUSTDIAL_CACHE_DB  absolute path to the sqlite file (default:
                       fallback_cache.sqlite in the project directory)
"""
import json
import os
import sqlite3
import threading

DB_PATH = os.environ.get("JUSTDIAL_CACHE_DB") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "fallback_cache.sqlite")

_lock = threading.Lock()
_conn = None


def _connection():
    global _conn
    if _conn is None:
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
        _conn.execute("PRAGMA busy_timeout = 30000")
        _conn.execute("PRAGMA journal_mode = WAL")
        _conn.execute("CREATE TABLE IF NOT EXISTS fallback (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        _conn.commit()
    return _conn


def remember(key, value):
    """Persist `value` (JSON-serializable) as the latest good answer for `key`."""
    payload = json.dumps(value, ensure_ascii=False)
    with _lock:
        conn = _connection()
        conn.execute("INSERT INTO fallback (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, payload))
        conn.commit()


def get(key):
    """The last good value for `key`, or None if there isn't one."""
    with _lock:
        row = _connection().execute("SELECT value FROM fallback WHERE key = ?", (key,)).fetchone()
    return json.loads(row[0]) if row else None


def close():
    """Drop the cached connection (tests: force a reopen to prove persistence)."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None
