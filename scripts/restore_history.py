"""Validate the daily cache or atomically restore a public history backup."""

import os
import sqlite3
import subprocess
from pathlib import Path


def validate(path: Path) -> None:
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Invalid history database")
        if not db.execute("SELECT payload FROM snapshots LIMIT 1").fetchone():
            raise ValueError("Empty history database")


def restore(path: Path, repo: str) -> None:
    if path.exists():
        validate(path)
        return
    # An empty successful lookup means first deployment. Network errors must fail.
    ref = subprocess.check_output(
        ["git", "ls-remote", f"https://github.com/{repo}.git", "refs/heads/data"],
        text=True,
    ).strip()
    if not ref:
        print("No data branch yet. Starting a new history.")
        return
    sha = ref.split()[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".download")
    try:
        subprocess.run(
            [
                "curl",
                "-fsSL",
                "--retry",
                "3",
                "--max-time",
                "90",
                "-o",
                str(temp),
                f"https://raw.githubusercontent.com/{repo}/{sha}/history.db",
            ],
            check=True,
        )
        validate(temp)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    restore(Path("data/fantasy.db"), os.environ["GITHUB_REPOSITORY"])
