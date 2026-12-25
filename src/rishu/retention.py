"""古い投稿の判定（副作用なし・決定的）。基準日は必ず引数で受け取る（US-09）。"""

from __future__ import annotations

from datetime import date

RETENTION_YEARS = 3


def cutoff_date(base: date, years: int = RETENTION_YEARS) -> date:
    """これより前の投稿日は削除対象になる日付（基準日の years 年前の同じ日）。

    同じ日が無い（2月29日）ときは2月28日にする（AC-09-6）。
    """
    try:
        return base.replace(year=base.year - years)
    except ValueError:
        return base.replace(year=base.year - years, day=28)


def is_expired(posted_on: date, base: date) -> bool:
    """投稿日が保存期間を過ぎていれば True（AC-09-1, 09-2）。"""
    return posted_on < cutoff_date(base)
