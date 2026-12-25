"""入力の検証（US-01, US-02, US-06, US-10）。"""

from datetime import date

import pytest

from rishu.models import Textbook
from rishu.validation import (
    MSG_EMAIL,
    MSG_STUDENT_ID,
    personal_info_errors,
    school_year,
    validate_post,
    validate_query,
    validate_text,
)

BASE = date(2026, 4, 1)


def valid_form(**overrides: str) -> dict[str, str]:
    form = {
        "rating": "4",
        "comment": "毎週小テストあり",
        "taken_year": "2025",
        "textbook": "not_needed",
    }
    form.update(overrides)
    return form


def test_ac_02_1_valid_post_is_accepted():
    post, errors = validate_post(valid_form(), BASE)
    assert errors == []
    assert post is not None
    assert (post.rating, post.comment, post.taken_year, post.textbook) == (
        4,
        "毎週小テストあり",
        2025,
        Textbook.NOT_NEEDED,
    )


def test_ac_02_2_empty_comment_is_rejected():
    post, errors = validate_post(valid_form(comment="   "), BASE)
    assert post is None
    assert "コメントを入力してください" in errors


def test_ac_02_3_rating_6_is_rejected():
    _, errors = validate_post(valid_form(rating="6"), BASE)
    assert "評価は1〜5で選んでください" in errors


def test_ac_02_3_comment_501_chars_is_rejected():
    _, errors = validate_post(valid_form(comment="あ" * 501), BASE)
    assert "コメントは500文字以内です" in errors


def test_ac_02_3_comment_500_chars_is_accepted():
    post, errors = validate_post(valid_form(comment="あ" * 500), BASE)
    assert errors == [] and post is not None


@pytest.mark.parametrize("rating", ["0", "", "abc", "４", "1.5"])
def test_ac_02_3_invalid_rating_values(rating):
    _, errors = validate_post(valid_form(rating=rating), BASE)
    assert "評価は1〜5で選んでください" in errors


@pytest.mark.parametrize(
    "year,ok", [("1999", False), ("2000", True), ("2025", True), ("2026", False)]
)
def test_taken_year_range_is_2000_to_school_year(year, ok):
    # 基準日 2026-04-01 は 2026年度。ただし 2026-03-31 なら 2025年度
    _, errors = validate_post(valid_form(taken_year=year), date(2026, 3, 31))
    assert (errors == []) is ok


def test_school_year_starts_in_april():
    assert school_year(date(2026, 3, 31)) == 2025
    assert school_year(date(2026, 4, 1)) == 2026


def test_textbook_must_be_one_of_three():
    _, errors = validate_post(valid_form(textbook="maybe"), BASE)
    assert "教科書の項目を選んでください" in errors


def test_optional_fields_length_limits():
    _, errors = validate_post(valid_form(assignment="あ" * 301, recommended_for="あ" * 101), BASE)
    assert "課題の内容は300文字以内です" in errors
    assert "おすすめの人は100文字以内です" in errors


@pytest.mark.parametrize("text", ["学籍番号1234567です", "１２３４５６７", "12345678"])
def test_ac_02_4_seven_or_more_digits_are_rejected(text):
    _, errors = validate_post(valid_form(comment=text), BASE)
    assert MSG_STUDENT_ID in errors


def test_ac_02_4_six_digits_are_allowed():
    assert personal_info_errors("2025年度の第123456回") == []


@pytest.mark.parametrize(
    "text", ["taro@example.ac.jp", "連絡は ｔａｒｏ＠ｅｘａｍｐｌｅ．ｊｐ まで"]
)
def test_ac_02_5_email_is_rejected(text):
    _, errors = validate_post(valid_form(comment=text), BASE)
    assert MSG_EMAIL in errors


def test_personal_info_in_assignment_is_also_rejected():
    _, errors = validate_post(valid_form(assignment="提出先 taro@example.ac.jp"), BASE)
    assert MSG_EMAIL in errors


def test_ac_06_2_question_201_chars_is_rejected():
    assert validate_text("あ" * 201, "質問") == ["質問は200文字以内です"]
    assert validate_text("あ" * 200, "質問") == []


def test_ac_10_2_supplement_limits():
    assert validate_text("あ" * 201, "補足") == ["補足は200文字以内です"]
    assert validate_text("番号1234567", "補足") == [MSG_STUDENT_ID]
    assert validate_text("  ", "補足") == ["補足を入力してください"]


def test_ac_01_5_empty_query_is_rejected():
    assert validate_query("   ") == (None, "講義名か教員名を入力してください")


def test_query_is_stripped_and_limited_to_50_chars():
    assert validate_query("  情報 ") == ("情報", None)
    assert validate_query("あ" * 51) == (None, "検索語は50文字以内です")
    assert validate_query("あ" * 50) == ("あ" * 50, None)
