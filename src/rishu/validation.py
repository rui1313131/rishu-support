"""入力の検証（副作用なし）。メッセージは docs/requirements.md の受入条件どおりにする。"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from datetime import date

from .models import PostInput, Textbook

MIN_YEAR = 2000
COMMENT_MAX = 500
ASSIGNMENT_MAX = 300
RECOMMENDED_MAX = 100
SHORT_TEXT_MAX = 200
QUERY_MAX = 50
TERM_MAX = 30

MSG_STUDENT_ID = "学籍番号と思われる数字（7桁以上）は書けません"
MSG_EMAIL = "メールアドレスは書けません"

_STUDENT_ID_RE = re.compile(r"[0-9]{7,}")
_EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


def school_year(day: date) -> int:
    """日付が属する年度（4月始まり）を返す。"""
    return day.year if day.month >= 4 else day.year - 1


def personal_info_errors(text: str) -> list[str]:
    """学籍番号らしき数字7桁以上の連続と、メールアドレス形式を検出する（AC-02-4, 02-5）。

    全角の数字や「＠」も NFKC 正規化で半角にしてから調べる。
    """
    normalized = unicodedata.normalize("NFKC", text)
    errors = []
    if _STUDENT_ID_RE.search(normalized):
        errors.append(MSG_STUDENT_ID)
    if _EMAIL_RE.search(normalized):
        errors.append(MSG_EMAIL)
    return errors


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    value = value.strip()
    if not value.isascii() or not value.isdecimal():
        return None
    return int(value)


def validate_post(form: Mapping[str, str], base: date) -> tuple[PostInput | None, list[str]]:
    """投稿フォームを検証する（US-02）。誤りが1つでもあれば PostInput は None。"""
    errors: list[str] = []

    rating = _parse_int(form.get("rating"))
    if rating is None or not 1 <= rating <= 5:
        errors.append("評価は1〜5で選んでください")

    comment = (form.get("comment") or "").strip()
    if not comment:
        errors.append("コメントを入力してください")
    elif len(comment) > COMMENT_MAX:
        errors.append(f"コメントは{COMMENT_MAX}文字以内です")

    max_year = school_year(base)
    taken_year = _parse_int(form.get("taken_year"))
    if taken_year is None or not MIN_YEAR <= taken_year <= max_year:
        errors.append(f"受講年度は{MIN_YEAR}〜{max_year}で入力してください")

    textbook_raw = form.get("textbook") or ""
    textbook = Textbook(textbook_raw) if textbook_raw in set(Textbook) else None
    if textbook is None:
        errors.append("教科書の項目を選んでください")

    assignment = (form.get("assignment") or "").strip()
    if len(assignment) > ASSIGNMENT_MAX:
        errors.append(f"課題の内容は{ASSIGNMENT_MAX}文字以内です")

    recommended_for = (form.get("recommended_for") or "").strip()
    if len(recommended_for) > RECOMMENDED_MAX:
        errors.append(f"おすすめの人は{RECOMMENDED_MAX}文字以内です")

    for message in personal_info_errors(" ".join([comment, assignment, recommended_for])):
        errors.append(message)

    if errors:
        return None, errors
    assert rating is not None and taken_year is not None and textbook is not None  # noqa: S101
    return (
        PostInput(
            rating=rating,
            comment=comment,
            taken_year=taken_year,
            textbook=textbook,
            assignment=assignment,
            recommended_for=recommended_for,
        ),
        [],
    )


def validate_text(value: str | None, label: str, max_len: int = SHORT_TEXT_MAX) -> list[str]:
    """質問・回答・補足などの短い文章を検証する（US-06, US-10）。"""
    text = (value or "").strip()
    if not text:
        return [f"{label}を入力してください"]
    errors = []
    if len(text) > max_len:
        errors.append(f"{label}は{max_len}文字以内です")
    errors.extend(personal_info_errors(text))
    return errors


def validate_query(value: str | None) -> tuple[str | None, str | None]:
    """検索語を検証する（US-01）。戻り値は (検索語, エラー文)。"""
    query = (value or "").strip()
    if not query:
        return None, "講義名か教員名を入力してください"
    if len(query) > QUERY_MAX:
        return None, f"検索語は{QUERY_MAX}文字以内です"
    return query, None
