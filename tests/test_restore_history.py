import sqlite3
import subprocess
from pathlib import Path

import pytest

from scripts.restore_history import restore


@pytest.mark.parametrize("mode", ["offline", "corrupt", "empty", "ok"])
def test_restore_is_atomic(tmp_path, monkeypatch, mode):
    path = tmp_path / "fantasy.db"
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "abcd refs/heads/data")

    def download(args, check):
        target = Path(args[args.index("-o") + 1])
        assert args[-1].endswith("/abcd/history.db")
        if mode == "offline":
            raise subprocess.CalledProcessError(22, args)
        if mode == "corrupt":
            target.write_bytes(b"not sqlite")
            return
        with sqlite3.connect(target) as db:
            db.execute("CREATE TABLE snapshots(payload BLOB)")
            if mode == "ok":
                db.execute("INSERT INTO snapshots VALUES (1)")

    monkeypatch.setattr(subprocess, "run", download)
    if mode == "ok":
        restore(path, "example/repo")
        assert path.exists()
    else:
        with pytest.raises((ValueError, sqlite3.DatabaseError, subprocess.CalledProcessError)):
            restore(path, "example/repo")
        assert not path.exists()
    assert not list(tmp_path.glob("*.download"))


def test_branch_lookup_failure_is_not_first_run(tmp_path, monkeypatch):
    path = tmp_path / "fantasy.db"

    def offline(*args, **kwargs):
        raise subprocess.CalledProcessError(128, args)

    monkeypatch.setattr(subprocess, "check_output", offline)
    with pytest.raises(subprocess.CalledProcessError):
        restore(path, "example/repo")
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: "")
    restore(path, "example/repo")
    assert not path.exists()
