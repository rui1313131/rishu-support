"""講義・投稿などのデータ型（副作用なし）。

画面に出す型には投稿者の匿名IDを含めない（NFR-02）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Textbook(StrEnum):
    """教科書が必要だったか（US-04）。"""

    NEEDED = "needed"
    NOT_NEEDED = "not_needed"
    NONE = "none"


TEXTBOOK_LABELS: dict[Textbook, str] = {
    Textbook.NEEDED: "必要だった",
    Textbook.NOT_NEEDED: "不要だった",
    Textbook.NONE: "指定なし",
}


class ReportReason(StrEnum):
    """通報の理由（US-08）。"""

    ABUSE = "abuse"
    PERSONAL = "personal"
    WRONG = "wrong"
    OTHER = "other"


REPORT_REASON_LABELS: dict[ReportReason, str] = {
    ReportReason.ABUSE: "悪口・攻撃",
    ReportReason.PERSONAL: "個人情報",
    ReportReason.WRONG: "誤った情報",
    ReportReason.OTHER: "その他",
}


@dataclass(frozen=True)
class Lecture:
    """講義。講義名・担当教員名・開講年度の組で1件。"""

    id: int
    name: str
    teacher: str
    year: int


@dataclass(frozen=True)
class PostInput:
    """検証済みの投稿内容（US-02）。"""

    rating: int
    comment: str
    taken_year: int
    textbook: Textbook
    assignment: str = ""
    recommended_for: str = ""


@dataclass(frozen=True)
class Post:
    """画面に出す投稿。投稿者は含めない。"""

    id: int
    lecture_id: int
    rating: int
    comment: str
    taken_year: int
    textbook: Textbook
    assignment: str
    recommended_for: str
    posted_on: date


@dataclass(frozen=True)
class Supplement:
    """投稿への補足（US-10）。"""

    id: int
    post_id: int
    body: str
    posted_on: date


@dataclass(frozen=True)
class Answer:
    """質問への回答（US-06）。"""

    id: int
    question_id: int
    body: str
    posted_on: date


@dataclass(frozen=True)
class Question:
    """講義への質問と、その回答（US-06）。"""

    id: int
    lecture_id: int
    body: str
    posted_on: date
    answers: tuple[Answer, ...] = ()


@dataclass(frozen=True)
class Term:
    """専門用語と説明（US-07）。"""

    id: int
    lecture_id: int
    term: str
    description: str
