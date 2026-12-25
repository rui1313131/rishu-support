"""SQLite への保存と読み出し。副作用はここに集める。

- SQL はすべてプレースホルダ（?）で組み立てる（NFR-04）。
- 利用者は匿名IDだけで区別し、氏名・学籍番号・メールアドレスは保存しない（NFR-02）。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from .models import (
    Answer,
    Lecture,
    Post,
    PostInput,
    Question,
    ReportReason,
    Supplement,
    Term,
    Textbook,
)
from .retention import cutoff_date
from .stats import average_rating

HIDE_THRESHOLD = 3
DAILY_WRITE_LIMIT = 20

SCHEMA = """
CREATE TABLE IF NOT EXISTS lectures (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    teacher TEXT NOT NULL,
    year INTEGER NOT NULL,
    UNIQUE (name, teacher, year)
);
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY,
    lecture_id INTEGER NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    taken_year INTEGER NOT NULL,
    textbook TEXT NOT NULL,
    assignment TEXT NOT NULL DEFAULT '',
    recommended_for TEXT NOT NULL DEFAULT '',
    posted_on TEXT NOT NULL,
    hidden INTEGER NOT NULL DEFAULT 0,
    UNIQUE (lecture_id, user_id)
);
CREATE TABLE IF NOT EXISTS reports (
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    PRIMARY KEY (post_id, user_id)
);
CREATE TABLE IF NOT EXISTS supplements (
    id INTEGER PRIMARY KEY,
    post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    body TEXT NOT NULL,
    posted_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    lecture_id INTEGER NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    body TEXT NOT NULL,
    posted_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS answers (
    id INTEGER PRIMARY KEY,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    body TEXT NOT NULL,
    posted_on TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS terms (
    id INTEGER PRIMARY KEY,
    lecture_id INTEGER NOT NULL REFERENCES lectures(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL,
    term TEXT NOT NULL,
    description TEXT NOT NULL,
    UNIQUE (lecture_id, term)
);
"""

_POST_COLUMNS = (
    "id, lecture_id, rating, comment, taken_year, textbook, assignment, recommended_for, posted_on"
)


@dataclass(frozen=True)
class LectureSummary:
    """検索結果の1行（AC-01-1）。"""

    lecture: Lecture
    average: Decimal | None
    post_count: int


@dataclass(frozen=True)
class PendingPost:
    """管理者の確認待ちの投稿（AC-08-1）。"""

    post: Post
    lecture: Lecture
    report_count: int


@contextmanager
def connect(path: str | Path) -> Iterator[sqlite3.Connection]:
    """接続を開き、表を用意する。終了時にコミットして必ず閉じる。"""
    conn = sqlite3.connect(path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _to_post(row: tuple) -> Post:
    return Post(
        id=row[0],
        lecture_id=row[1],
        rating=row[2],
        comment=row[3],
        taken_year=row[4],
        textbook=Textbook(row[5]),
        assignment=row[6],
        recommended_for=row[7],
        posted_on=date.fromisoformat(row[8]),
    )


# --- 講義（US-01） ---------------------------------------------------------


def add_lecture(conn: sqlite3.Connection, name: str, teacher: str, year: int) -> int:
    """講義を登録してIDを返す。同じ組がすでにあればそのIDを返す。"""
    conn.execute(
        "INSERT OR IGNORE INTO lectures (name, teacher, year) VALUES (?, ?, ?)",
        (name, teacher, year),
    )
    row = conn.execute(
        "SELECT id FROM lectures WHERE name = ? AND teacher = ? AND year = ?",
        (name, teacher, year),
    ).fetchone()
    return int(row[0])


def get_lecture(conn: sqlite3.Connection, lecture_id: int) -> Lecture | None:
    """IDで講義を1件取り出す。"""
    row = conn.execute(
        "SELECT id, name, teacher, year FROM lectures WHERE id = ?", (lecture_id,)
    ).fetchone()
    return Lecture(*row) if row else None


def search_lectures(
    conn: sqlite3.Connection, query: str, year: int | None = None
) -> list[LectureSummary]:
    """講義名か教員名に検索語を含む講義を返す（AC-01-1〜01-4）。

    並び順は開講年度の新しい順、同じ年度は講義名の文字コード順。
    LIKE ではなく instr を使い、% や _ を文字として扱う。
    """
    sql = (
        "SELECT id, name, teacher, year FROM lectures"
        " WHERE (instr(name, ?) > 0 OR instr(teacher, ?) > 0)"
    )
    params: list[object] = [query, query]
    if year is not None:
        sql += " AND year = ?"
        params.append(year)
    sql += " ORDER BY year DESC, name ASC, id ASC"
    results = []
    for row in conn.execute(sql, params).fetchall():
        ratings = [
            r[0]
            for r in conn.execute(
                "SELECT rating FROM posts WHERE lecture_id = ? AND hidden = 0", (row[0],)
            )
        ]
        results.append(LectureSummary(Lecture(*row), average_rating(ratings), len(ratings)))
    return results


def lecture_years(conn: sqlite3.Connection) -> list[int]:
    """登録されている開講年度の一覧（新しい順）。"""
    return [r[0] for r in conn.execute("SELECT DISTINCT year FROM lectures ORDER BY year DESC")]


# --- 投稿（US-02〜05） -------------------------------------------------------


def has_posted(conn: sqlite3.Connection, lecture_id: int, user_id: str) -> bool:
    """その利用者がその講義に投稿済みなら True（AC-02-6）。"""
    row = conn.execute(
        "SELECT 1 FROM posts WHERE lecture_id = ? AND user_id = ?", (lecture_id, user_id)
    ).fetchone()
    return row is not None


def add_post(
    conn: sqlite3.Connection, lecture_id: int, user_id: str, post: PostInput, posted_on: date
) -> int:
    """投稿を保存してIDを返す。投稿済みかどうかは呼び出し側が has_posted で確かめる。"""
    cur = conn.execute(
        "INSERT INTO posts (lecture_id, user_id, rating, comment, taken_year, textbook,"
        " assignment, recommended_for, posted_on) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            lecture_id,
            user_id,
            post.rating,
            post.comment,
            post.taken_year,
            post.textbook.value,
            post.assignment,
            post.recommended_for,
            posted_on.isoformat(),
        ),
    )
    return int(cur.lastrowid)


def list_posts(
    conn: sqlite3.Connection, lecture_id: int, taken_year: int | None = None
) -> list[Post]:
    """表示中の投稿を投稿日の新しい順に返す（AC-03-1, 05-1）。非表示の投稿は含めない。"""
    sql = f"SELECT {_POST_COLUMNS} FROM posts WHERE lecture_id = ? AND hidden = 0"  # noqa: S608
    params: list[object] = [lecture_id]
    if taken_year is not None:
        sql += " AND taken_year = ?"
        params.append(taken_year)
    sql += " ORDER BY posted_on DESC, id DESC"
    return [_to_post(r) for r in conn.execute(sql, params).fetchall()]


def get_post_lecture_id(conn: sqlite3.Connection, post_id: int) -> int | None:
    """投稿が属する講義のID。投稿が無ければ None。"""
    row = conn.execute("SELECT lecture_id FROM posts WHERE id = ?", (post_id,)).fetchone()
    return int(row[0]) if row else None


# --- 通報（US-08） -----------------------------------------------------------


def report_post(conn: sqlite3.Connection, post_id: int, user_id: str, reason: ReportReason) -> str:
    """投稿を通報する。戻り値は "ok" / "duplicate" / "not_found"。

    通報が HIDE_THRESHOLD 人に達したら非表示にする（AC-08-1〜08-3）。
    """
    if get_post_lecture_id(conn, post_id) is None:
        return "not_found"
    cur = conn.execute(
        "INSERT OR IGNORE INTO reports (post_id, user_id, reason) VALUES (?, ?, ?)",
        (post_id, user_id, reason.value),
    )
    if cur.rowcount == 0:
        return "duplicate"
    count = conn.execute("SELECT COUNT(*) FROM reports WHERE post_id = ?", (post_id,)).fetchone()[0]
    if count >= HIDE_THRESHOLD:
        conn.execute("UPDATE posts SET hidden = 1 WHERE id = ?", (post_id,))
    return "ok"


def report_count(conn: sqlite3.Connection, post_id: int) -> int:
    """投稿の通報数。"""
    return conn.execute("SELECT COUNT(*) FROM reports WHERE post_id = ?", (post_id,)).fetchone()[0]


def pending_posts(conn: sqlite3.Connection) -> list[PendingPost]:
    """非表示になり、管理者の確認を待っている投稿。"""
    rows = conn.execute(
        f"SELECT {_POST_COLUMNS} FROM posts WHERE hidden = 1 ORDER BY id"  # noqa: S608
    ).fetchall()
    result = []
    for row in rows:
        post = _to_post(row)
        lecture = get_lecture(conn, post.lecture_id)
        assert lecture is not None  # noqa: S101  外部キーで保証されている
        result.append(PendingPost(post, lecture, report_count(conn, post.id)))
    return result


def resolve_report(conn: sqlite3.Connection, post_id: int, keep: bool) -> bool:
    """管理者の判断を反映する（AC-08-4）。keep=True なら再表示、False なら削除。"""
    if get_post_lecture_id(conn, post_id) is None:
        return False
    if keep:
        conn.execute("DELETE FROM reports WHERE post_id = ?", (post_id,))
        conn.execute("UPDATE posts SET hidden = 0 WHERE id = ?", (post_id,))
    else:
        conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    return True


# --- 古い投稿の削除（US-09） ---------------------------------------------------


def count_expired(conn: sqlite3.Connection, base: date) -> int:
    """基準日の時点で保存期間を過ぎた投稿の数（AC-09-3, 09-5）。"""
    return conn.execute(
        "SELECT COUNT(*) FROM posts WHERE posted_on < ?", (cutoff_date(base).isoformat(),)
    ).fetchone()[0]


def delete_expired(conn: sqlite3.Connection, base: date) -> int:
    """保存期間を過ぎた投稿を完全に削除し、件数を返す（AC-09-1, 09-2, 09-4, 09-6）。

    通報と補足は外部キーの ON DELETE CASCADE で一緒に消える。
    """
    cur = conn.execute("DELETE FROM posts WHERE posted_on < ?", (cutoff_date(base).isoformat(),))
    return cur.rowcount


# --- 補足（US-10） -----------------------------------------------------------


def add_supplement(
    conn: sqlite3.Connection, post_id: int, user_id: str, body: str, day: date
) -> int:
    """投稿に補足を付ける。"""
    cur = conn.execute(
        "INSERT INTO supplements (post_id, user_id, body, posted_on) VALUES (?, ?, ?, ?)",
        (post_id, user_id, body, day.isoformat()),
    )
    return int(cur.lastrowid)


def supplements_by_post(conn: sqlite3.Connection, lecture_id: int) -> dict[int, list[Supplement]]:
    """講義の投稿ごとの補足（古い順）。"""
    rows = conn.execute(
        "SELECT s.id, s.post_id, s.body, s.posted_on FROM supplements s"
        " JOIN posts p ON p.id = s.post_id WHERE p.lecture_id = ? ORDER BY s.id",
        (lecture_id,),
    ).fetchall()
    result: dict[int, list[Supplement]] = {}
    for row in rows:
        result.setdefault(row[1], []).append(
            Supplement(row[0], row[1], row[2], date.fromisoformat(row[3]))
        )
    return result


# --- 質問と回答（US-06） --------------------------------------------------------


def add_question(
    conn: sqlite3.Connection, lecture_id: int, user_id: str, body: str, day: date
) -> int:
    """講義に質問を投稿する。"""
    cur = conn.execute(
        "INSERT INTO questions (lecture_id, user_id, body, posted_on) VALUES (?, ?, ?, ?)",
        (lecture_id, user_id, body, day.isoformat()),
    )
    return int(cur.lastrowid)


def get_question_lecture_id(conn: sqlite3.Connection, question_id: int) -> int | None:
    """質問が属する講義のID。"""
    row = conn.execute("SELECT lecture_id FROM questions WHERE id = ?", (question_id,)).fetchone()
    return int(row[0]) if row else None


def add_answer(
    conn: sqlite3.Connection, question_id: int, user_id: str, body: str, day: date
) -> int:
    """質問に回答する。"""
    cur = conn.execute(
        "INSERT INTO answers (question_id, user_id, body, posted_on) VALUES (?, ?, ?, ?)",
        (question_id, user_id, body, day.isoformat()),
    )
    return int(cur.lastrowid)


def list_questions(conn: sqlite3.Connection, lecture_id: int) -> list[Question]:
    """講義の質問（新しい順）と、それぞれの回答（古い順）。"""
    questions = []
    for qid, body, posted_on in conn.execute(
        "SELECT id, body, posted_on FROM questions WHERE lecture_id = ? ORDER BY id DESC",
        (lecture_id,),
    ).fetchall():
        answers = tuple(
            Answer(aid, qid, abody, date.fromisoformat(aday))
            for aid, abody, aday in conn.execute(
                "SELECT id, body, posted_on FROM answers WHERE question_id = ? ORDER BY id",
                (qid,),
            )
        )
        questions.append(Question(qid, lecture_id, body, date.fromisoformat(posted_on), answers))
    return questions


# --- 用語（US-07） -----------------------------------------------------------


def add_term(
    conn: sqlite3.Connection, lecture_id: int, user_id: str, term: str, description: str
) -> bool:
    """用語を登録する。同じ講義に同じ用語があれば False。"""
    cur = conn.execute(
        "INSERT OR IGNORE INTO terms (lecture_id, user_id, term, description) VALUES (?, ?, ?, ?)",
        (lecture_id, user_id, term, description),
    )
    return cur.rowcount == 1


def list_terms(conn: sqlite3.Connection, lecture_id: int) -> list[Term]:
    """講義の用語一覧（用語の文字コード順）。"""
    return [
        Term(*row)
        for row in conn.execute(
            "SELECT id, lecture_id, term, description FROM terms WHERE lecture_id = ?"
            " ORDER BY term",
            (lecture_id,),
        )
    ]


# --- 書き込み数の上限（NFR-05） ---------------------------------------------------


def count_writes_on(conn: sqlite3.Connection, user_id: str, day: date) -> int:
    """その日に、その利用者が書き込んだ投稿・補足・質問・回答の合計。"""
    total = 0
    for table in ("posts", "supplements", "questions", "answers"):
        total += conn.execute(
            f"SELECT COUNT(*) FROM {table} WHERE user_id = ? AND posted_on = ?",  # noqa: S608
            (user_id, day.isoformat()),
        ).fetchone()[0]
    return total
