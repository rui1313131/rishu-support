"""テスト共通の準備。期待値は docs/requirements.md の受入条件から取る。"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import date

import pytest
from fastapi.testclient import TestClient

from rishu import db
from rishu.app import Settings, create_app
from rishu.models import PostInput, Textbook

TODAY = date(2026, 4, 1)
SECRET = b"test-secret"
ADMIN = "admin@example.ac.jp"


@pytest.fixture
def db_path(tmp_path) -> str:
    return str(tmp_path / "test.db")


@pytest.fixture
def settings(db_path) -> Settings:
    return Settings(
        db_path=db_path,
        secret=SECRET,
        allowed_domains={"example.ac.jp"},
        admin_accounts={ADMIN},
        today=lambda: TODAY,
    )


@pytest.fixture
def make_client(settings) -> Callable[[str | None], TestClient]:
    """ログイン済み（account=None なら未ログイン）のクライアントを作る。"""
    app = create_app(settings)

    def _make(account: str | None = "student1@example.ac.jp") -> TestClient:
        client = TestClient(app, follow_redirects=False)
        if account is not None:
            res = client.post("/login", data={"account": account})
            assert res.status_code == 303
        return client

    return _make


def csrf_of(client: TestClient, path: str = "/") -> str:
    """画面に埋め込まれた CSRF トークンを取り出す。"""
    html = client.get(path).text
    match = re.search(r'name="csrf_token" value="([0-9a-f]+)"', html)
    assert match, "CSRFトークンが画面にない"
    return match.group(1)


def add_lecture(
    db_path: str, name: str = "情報基礎", teacher: str = "山田", year: int = 2025
) -> int:
    with db.connect(db_path) as conn:
        return db.add_lecture(conn, name, teacher, year)


def add_post(
    db_path: str,
    lecture_id: int,
    user: str,
    rating: int = 4,
    comment: str = "毎週小テストあり",
    taken_year: int = 2025,
    textbook: Textbook = Textbook.NOT_NEEDED,
    posted_on: date = TODAY,
    assignment: str = "",
    recommended_for: str = "",
) -> int:
    post = PostInput(rating, comment, taken_year, textbook, assignment, recommended_for)
    with db.connect(db_path) as conn:
        return db.add_post(conn, lecture_id, user, post, posted_on)


def dump_db(db_path) -> str:
    """データベースの中身をSQL文として全部取り出す（保存された値の確認用）。"""
    with closing(sqlite3.connect(db_path)) as conn:
        return "\n".join(conn.iterdump())
