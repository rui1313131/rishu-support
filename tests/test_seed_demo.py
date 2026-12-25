"""ダミーデータ（scripts/seed_demo.py）。"""

import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import seed_demo  # noqa: E402

from rishu.validation import personal_info_errors  # noqa: E402


def test_seed_is_deterministic(tmp_path):
    a, b = tmp_path / "a.db", tmp_path / "b.db"
    assert seed_demo.seed(str(a), date(2026, 4, 1)) == seed_demo.seed(str(b), date(2026, 4, 1))
    with closing(sqlite3.connect(a)) as ca, closing(sqlite3.connect(b)) as cb:
        assert list(ca.iterdump()) == list(cb.iterdump())


def test_seed_has_no_personal_info_and_some_expired_posts(tmp_path):
    path = tmp_path / "s.db"
    seed_demo.seed(str(path), date(2026, 4, 1))
    with closing(sqlite3.connect(path)) as conn:
        _check(conn)


def _check(conn):
    for (comment,) in conn.execute("SELECT comment FROM posts"):
        assert personal_info_errors(comment) == []
    assert "example.ac.jp" not in "\n".join(conn.iterdump())
    expired = conn.execute("SELECT COUNT(*) FROM posts WHERE posted_on < '2023-04-01'").fetchone()[
        0
    ]
    assert expired > 0


def test_seed_posts_are_written_after_the_course(tmp_path):
    path = tmp_path / "s.db"
    seed_demo.seed(str(path), date(2026, 4, 1))
    with closing(sqlite3.connect(path)) as conn:
        rows = conn.execute("SELECT taken_year, posted_on FROM posts").fetchall()
    assert rows
    for taken_year, posted_on in rows:
        assert date(taken_year + 1, 2, 1) <= date.fromisoformat(posted_on) <= date(2026, 4, 1)
