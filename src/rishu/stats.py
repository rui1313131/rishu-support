"""評価の平均と教科書の集計（副作用なし）。"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_UP, Decimal

from .models import Post, Textbook


def average_rating(ratings: Sequence[int]) -> Decimal | None:
    """評価の平均を小数第1位で返す（第2位を四捨五入、AC-03-2）。0件なら None。"""
    if not ratings:
        return None
    mean = Decimal(sum(ratings)) / Decimal(len(ratings))
    return mean.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def format_average(value: Decimal | None) -> str:
    """平均の表示用文字列。0件なら「—」（AC-03-3）。"""
    return "—" if value is None else f"{value:.1f}"


def textbook_counts(posts: Iterable[Post]) -> dict[Textbook, int]:
    """教科書の回答ごとの件数。回答が無い項目も0件として含める（AC-04-1）。"""
    counts = dict.fromkeys(Textbook, 0)
    for post in posts:
        counts[post.textbook] += 1
    return counts
