"""集計（US-03, US-04）・古い投稿の判定（US-09）・ログインの純粋な処理（US-11）。"""

from datetime import date
from decimal import Decimal

import pytest

from rishu.auth import (
    anonymous_id,
    check_csrf,
    csrf_token,
    is_allowed_account,
    load_session,
    sign_session,
)
from rishu.models import Post, Textbook
from rishu.retention import cutoff_date, is_expired
from rishu.stats import average_rating, format_average, textbook_counts


def test_ac_03_1_average_of_5_4_3_is_4_0():
    assert format_average(average_rating([5, 4, 3])) == "4.0"


def test_ac_03_2_average_is_rounded_half_up():
    assert format_average(average_rating([5, 4, 4])) == "4.3"
    # 4.25 は四捨五入で 4.3（偶数丸めの 4.2 にしない）
    assert average_rating([5, 5, 4, 3]) == Decimal("4.3")


def test_ac_03_3_no_posts_shows_dash():
    assert average_rating([]) is None
    assert format_average(None) == "—"


def _post(textbook: Textbook) -> Post:
    return Post(1, 1, 3, "c", 2025, textbook, "", "", date(2026, 1, 1))


def test_ac_04_1_textbook_counts_include_zero():
    posts = [_post(Textbook.NEEDED), _post(Textbook.NOT_NEEDED), _post(Textbook.NOT_NEEDED)]
    assert textbook_counts(posts) == {
        Textbook.NEEDED: 1,
        Textbook.NOT_NEEDED: 2,
        Textbook.NONE: 0,
    }


BASE = date(2026, 4, 1)


def test_ac_09_1_post_older_than_3_years_is_expired():
    assert is_expired(date(2023, 3, 31), BASE)
    assert not is_expired(date(2025, 4, 10), BASE)


def test_ac_09_2_exactly_3_years_ago_is_kept():
    assert cutoff_date(BASE) == date(2023, 4, 1)
    assert not is_expired(date(2023, 4, 1), BASE)


def test_ac_09_6_leap_day_base_uses_feb_28():
    leap = date(2028, 2, 29)
    assert cutoff_date(leap) == date(2025, 2, 28)
    assert is_expired(date(2025, 2, 27), leap)
    assert not is_expired(date(2025, 2, 28), leap)


@pytest.mark.parametrize(
    "account,ok",
    [
        ("taro@example.ac.jp", True),
        ("  Taro@EXAMPLE.ac.jp ", True),
        ("taro@gmail.com", False),
        ("taro@evil-example.ac.jp", False),
        ("taro@example.ac.jp.evil.com", False),
        ("taro", False),
        ("a@b@example.ac.jp", False),
        ("@example.ac.jp", False),
    ],
)
def test_ac_11_allowed_domain_must_match_exactly(account, ok):
    assert is_allowed_account(account, {"example.ac.jp"}) is ok


def test_anonymous_id_is_stable_and_hides_account():
    a = anonymous_id(b"s", "Taro@example.ac.jp")
    assert a == anonymous_id(b"s", "taro@example.ac.jp")
    assert a != anonymous_id(b"other", "taro@example.ac.jp")
    assert "taro" not in a and len(a) == 32


def test_session_signature_detects_tampering():
    token = sign_session(b"s", {"uid": "u1", "admin": False, "sid": "x"})
    assert load_session(b"s", token) == {"uid": "u1", "admin": False, "sid": "x"}
    body, sig = token.rsplit(".", 1)
    forged = sign_session(b"attacker", {"uid": "u1", "admin": True, "sid": "x"})
    assert load_session(b"s", forged) is None
    assert load_session(b"s", body + ".0" + sig[1:]) is None
    assert load_session(b"s", "garbage") is None
    assert load_session(b"s", None) is None


def test_csrf_token_is_bound_to_session():
    token = csrf_token(b"s", "sid1")
    assert check_csrf(b"s", "sid1", token)
    assert not check_csrf(b"s", "sid2", token)
    assert not check_csrf(b"s", "sid1", "")
