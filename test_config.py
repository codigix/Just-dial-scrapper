import os

import config


def test_load_env(tmp_path, monkeypatch):
    monkeypatch.setattr(os, "environ", {"PORT": "7000"})
    env = tmp_path / ".env"
    env.write_text('# A=1\n\nPORT=9000\nJUSTDIAL_PROXY="http://u:p=x@h:1"\n', encoding="utf-8-sig")
    config.load_env(str(env))
    config.load_env(str(tmp_path / "missing"))
    assert os.environ == {"PORT": "7000", "JUSTDIAL_PROXY": "http://u:p=x@h:1"}
