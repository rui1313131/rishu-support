"""画面を通した受入テスト。期待値は docs/requirements.md の受入条件どおり。"""

from __future__ import annotations

from datetime import date

import pytest

from rishu import db
from rishu.models import Textbook

from .conftest import ADMIN, add_lecture, add_post, csrf_of, dump_db


@pytest.fixture
def client(make_client):
    return make_client()


@pytest.fixture
def lecture_id(db_path):
    return add_lecture(db_path)


def post_form(client, lecture_id, **overrides):
    data = {
        "rating": "4",
        "comment": "毎週小テストあり",
        "taken_year": "2025",
        "textbook": "not_needed",
        "csrf_token": csrf_of(client, f"/lectures/{lecture_id}"),
    }
    data.update(overrides)
    return client.post(f"/lectures/{lecture_id}/posts", data=data)


# --- US-11 ログイン / NFR-03 ----------------------------------------------------


def test_ac_11_1_not_logged_in_is_redirected_to_login(make_client, lecture_id):
    anon = make_client(None)
    for path in ["/", f"/lectures/{lecture_id}", "/admin", "/admin/cleanup"]:
        res = anon.get(path)
        assert res.status_code == 303 and res.headers["location"] == "/login"
    assert anon.post(f"/lectures/{lecture_id}/posts", data={}).status_code == 303
    assert anon.get("/health").json() == {"status": "ok"}


def test_ac_11_2_campus_account_can_log_in(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "講義を検索" in res.text


def test_ac_11_3_outside_account_is_rejected(make_client):
    anon = make_client(None)
    res = anon.post("/login", data={"account": "taro@gmail.com"})
    assert res.status_code == 403
    assert "学内のアカウントでログインしてください" in res.text
    assert "rishu_session" not in res.cookies
    assert anon.get("/").status_code == 303


def test_forged_cookie_is_not_accepted(make_client):
    anon = make_client(None)
    anon.cookies.set("rishu_session", "eyJ1aWQiOiJ4In0.deadbeef")
    assert anon.get("/").status_code == 303


def test_logout_clears_session(client):
    res = client.post("/logout", data={"csrf_token": csrf_of(client)})
    assert res.status_code == 303
    assert client.get("/").status_code == 303


# --- NFR-02 / NFR-04 -----------------------------------------------------------


def test_nfr_02_account_name_is_not_stored(make_client, db_path, lecture_id):
    c = make_client("hanako.secret@example.ac.jp")
    assert post_form(c, lecture_id).status_code == 303
    dump = dump_db(db_path)
    assert "hanako" not in dump and "example.ac.jp" not in dump


def test_nfr_04_post_without_csrf_token_is_rejected(client, lecture_id):
    res = post_form(client, lecture_id, csrf_token="")
    assert res.status_code == 403
    res = post_form(client, lecture_id, csrf_token="0" * 64)
    assert res.status_code == 403


def test_nfr_04_html_is_escaped(client, lecture_id):
    post_form(client, lecture_id, comment="<script>alert(1)</script>")
    html = client.get(f"/lectures/{lecture_id}").text
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_nfr_04_sql_like_text_is_stored_as_text(client, db_path, lecture_id):
    post_form(client, lecture_id, comment="'); DROP TABLE posts; --")
    assert "DROP TABLE posts" in client.get(f"/lectures/{lecture_id}").text


# --- US-01 検索 ---------------------------------------------------------------


def test_ac_01_1_partial_name_match_shows_average_and_count(client, db_path, lecture_id):
    for i, rating in enumerate([5, 4, 3]):
        add_post(db_path, lecture_id, f"u{i}", rating=rating)
    html = client.get("/", params={"q": "情報"}).text
    assert "情報基礎" in html and "2025年度" in html and "山田" in html
    assert "4.0" in html and "3件" in html


def test_ac_01_2_teacher_name_match(client, db_path):
    add_lecture(db_path, "情報基礎", "山田")
    add_lecture(db_path, "データ構造", "山田")
    add_lecture(db_path, "線形代数", "鈴木")
    with db.connect(db_path) as conn:
        names = [r.lecture.name for r in db.search_lectures(conn, "山田")]
    assert sorted(names) == ["データ構造", "情報基礎"]


def test_ac_01_3_filter_by_year(client, db_path):
    add_lecture(db_path, year=2024)
    add_lecture(db_path, year=2025)
    with db.connect(db_path) as conn:
        results = db.search_lectures(conn, "情報基礎", 2025)
        assert [r.lecture.year for r in results] == [2025]
        assert [r.lecture.year for r in db.search_lectures(conn, "情報基礎")] == [2025, 2024]
    html = client.get("/", params={"q": "情報基礎", "year": "2025"}).text
    assert html.count("/lectures/") == 1


def test_ac_01_4_no_match(client, lecture_id):
    res = client.get("/", params={"q": "量子"})
    assert res.status_code == 200
    assert "該当する講義はありません" in res.text


def test_ac_01_5_empty_query(client):
    res = client.get("/", params={"q": ""})
    assert res.status_code == 400
    assert "講義名か教員名を入力してください" in res.text


def test_search_treats_percent_as_text(client, db_path):
    add_lecture(db_path, "情報基礎", "山田")
    with db.connect(db_path) as conn:
        assert db.search_lectures(conn, "%") == []


# --- US-02 投稿 ---------------------------------------------------------------


def test_ac_02_1_post_is_shown_without_author(client, lecture_id):
    res = post_form(client, lecture_id)
    assert res.status_code == 303
    html = client.get(res.headers["location"]).text
    assert "投稿しました" in html
    assert "毎週小テストあり" in html and "2025年度受講" in html
    assert "student1" not in html


def test_ac_02_2_missing_comment_is_not_saved(client, db_path, lecture_id):
    res = post_form(client, lecture_id, comment="")
    assert res.status_code == 400
    assert "コメントを入力してください" in res.text
    with db.connect(db_path) as conn:
        assert db.list_posts(conn, lecture_id) == []


def test_ac_02_3_out_of_range_is_not_saved(client, lecture_id):
    res = post_form(client, lecture_id, rating="6")
    assert res.status_code == 400 and "評価は1〜5で選んでください" in res.text
    res = post_form(client, lecture_id, comment="あ" * 501)
    assert res.status_code == 400 and "コメントは500文字以内です" in res.text


def test_ac_02_4_student_id_is_not_saved(client, db_path, lecture_id):
    res = post_form(client, lecture_id, comment="学籍番号1234567です")
    assert res.status_code == 400
    assert "学籍番号と思われる数字（7桁以上）は書けません" in res.text
    assert "1234567" not in dump_db(db_path)


def test_ac_02_5_email_is_not_saved(client, lecture_id):
    res = post_form(client, lecture_id, comment="taro@example.ac.jp に連絡して")
    assert res.status_code == 400
    assert "メールアドレスは書けません" in res.text


def test_ac_02_6_one_post_per_lecture(client, db_path, lecture_id):
    assert post_form(client, lecture_id).status_code == 303
    res = post_form(client, lecture_id, comment="2回目")
    assert res.status_code == 400
    with db.connect(db_path) as conn:
        assert len(db.list_posts(conn, lecture_id)) == 1


@pytest.mark.xfail(
    strict=True,
    reason="AC-02-6 の文言「編集してください」に対応する編集機能が未実装。仕様の確認待ち",
)
def test_ac_02_6_message_matches_spec(client, lecture_id):
    post_form(client, lecture_id)
    res = post_form(client, lecture_id, comment="2回目")
    assert "この講義には投稿済みです。編集してください" in res.text


def test_post_to_missing_lecture_is_404(client, lecture_id):
    data = {"csrf_token": csrf_of(client)}
    assert client.post("/lectures/999/posts", data=data).status_code == 404


# --- US-03 / US-04 講義ページ ----------------------------------------------------


def test_ac_03_1_average_and_newest_first(client, db_path, lecture_id):
    add_post(db_path, lecture_id, "u1", rating=5, comment="一番古い", posted_on=date(2026, 1, 1))
    add_post(db_path, lecture_id, "u2", rating=4, comment="二番目", posted_on=date(2026, 2, 1))
    add_post(db_path, lecture_id, "u3", rating=3, comment="一番新しい", posted_on=date(2026, 3, 1))
    html = client.get(f"/lectures/{lecture_id}").text
    assert "評価の平均 4.0（3件）" in html
    assert html.index("一番新しい") < html.index("二番目") < html.index("一番古い")


def test_ac_03_2_rounding(client, db_path, lecture_id):
    for i, r in enumerate([5, 4, 4]):
        add_post(db_path, lecture_id, f"u{i}", rating=r)
    assert "評価の平均 4.3（3件）" in client.get(f"/lectures/{lecture_id}").text


def test_ac_03_3_and_ac_04_2_no_posts(client, lecture_id):
    html = client.get(f"/lectures/{lecture_id}").text
    assert "まだ投稿がありません" in html and "—" in html
    assert "教科書の情報はまだありません" in html


def test_ac_03_4_recommended_for_is_shown(client, db_path, lecture_id):
    add_post(db_path, lecture_id, "u1", recommended_for="プログラミング初心者")
    assert "おすすめ：プログラミング初心者" in client.get(f"/lectures/{lecture_id}").text


def test_ac_04_1_textbook_summary(client, db_path, lecture_id):
    add_post(db_path, lecture_id, "u1", textbook=Textbook.NEEDED)
    add_post(db_path, lecture_id, "u2", textbook=Textbook.NOT_NEEDED)
    add_post(db_path, lecture_id, "u3", textbook=Textbook.NOT_NEEDED)
    html = client.get(f"/lectures/{lecture_id}").text
    assert "教科書：必要だった 1件／不要だった 2件／指定なし 0件" in html


def test_missing_lecture_is_404(client):
    assert client.get("/lectures/999").status_code == 404


# --- US-05 課題 ---------------------------------------------------------------


def test_ac_05_1_filter_by_taken_year(client, db_path, lecture_id):
    add_post(db_path, lecture_id, "u1", taken_year=2025, assignment="レポート3回")
    add_post(db_path, lecture_id, "u2", taken_year=2024, assignment="期末試験のみ")
    html = client.get(f"/lectures/{lecture_id}", params={"year": "2025"}).text
    assert "レポート3回" in html and "期末試験のみ" not in html


def test_ac_05_2_empty_assignment_is_not_shown(client, db_path, lecture_id):
    add_post(db_path, lecture_id, "u1", assignment="")
    assert "課題：" not in client.get(f"/lectures/{lecture_id}").text


# --- US-06 質問 ---------------------------------------------------------------


def test_ac_06_1_question_and_answer(make_client, db_path, lecture_id):
    asker, senior = make_client("a@example.ac.jp"), make_client("b@example.ac.jp")
    path = f"/lectures/{lecture_id}"
    res = asker.post(
        f"{path}/questions", data={"body": "出席は取りますか", "csrf_token": csrf_of(asker, path)}
    )
    assert res.status_code == 303
    with db.connect(db_path) as conn:
        qid = db.list_questions(conn, lecture_id)[0].id
    res = senior.post(
        f"/questions/{qid}/answers",
        data={"body": "毎回取ります", "csrf_token": csrf_of(senior, path)},
    )
    assert res.status_code == 303
    html = asker.get(path).text
    assert html.index("出席は取りますか") < html.index("毎回取ります")


def test_ac_06_2_question_too_long(client, lecture_id):
    path = f"/lectures/{lecture_id}"
    res = client.post(
        f"{path}/questions", data={"body": "あ" * 201, "csrf_token": csrf_of(client, path)}
    )
    assert res.status_code == 400 and "質問は200文字以内です" in res.text


def test_answer_to_missing_question_is_404(client):
    assert (
        client.post(
            "/questions/999/answers", data={"body": "x", "csrf_token": csrf_of(client)}
        ).status_code
        == 404
    )


# --- US-07 用語 ---------------------------------------------------------------


def test_ac_07_1_term_is_listed(client, lecture_id):
    path = f"/lectures/{lecture_id}"
    data = {
        "term": "アルゴリズム",
        "description": "問題を解くための手順",
        "csrf_token": csrf_of(client, path),
    }
    assert client.post(f"{path}/terms", data=data).status_code == 303
    assert "アルゴリズム</strong>：問題を解くための手順" in client.get(path).text
    res = client.post(f"{path}/terms", data=data)
    assert "term_dup" in res.headers["location"]


def test_ac_07_2_no_terms(client, lecture_id):
    assert "用語はまだ登録されていません" in client.get(f"/lectures/{lecture_id}").text


def test_term_validation(client, lecture_id):
    path = f"/lectures/{lecture_id}"
    data = {"term": "あ" * 31, "description": "", "csrf_token": csrf_of(client, path)}
    res = client.post(f"{path}/terms", data=data)
    assert res.status_code == 400
    assert "用語は30文字以内です" in res.text and "説明を入力してください" in res.text


# --- US-08 通報 ---------------------------------------------------------------


def report(client, post_id, lecture_id, reason="abuse"):
    token = csrf_of(client, f"/lectures/{lecture_id}")
    return client.post(f"/posts/{post_id}/report", data={"reason": reason, "csrf_token": token})


def test_ac_08_1_three_reports_hide_post(make_client, db_path, lecture_id):
    pid = add_post(db_path, lecture_id, "author", comment="悪口の投稿")
    for n in range(3):
        report(make_client(f"r{n}@example.ac.jp"), pid, lecture_id)
    viewer = make_client("viewer@example.ac.jp")
    html = viewer.get(f"/lectures/{lecture_id}").text
    assert "悪口の投稿" not in html and "まだ投稿がありません" in html
    admin_html = make_client(ADMIN).get("/admin").text
    assert "確認待ち（1件）" in admin_html and "悪口の投稿" in admin_html


def test_ac_08_2_same_user_cannot_report_twice(client, db_path, lecture_id):
    pid = add_post(db_path, lecture_id, "author")
    report(client, pid, lecture_id)
    res = report(client, pid, lecture_id)
    assert "msg=report_dup" in res.headers["location"]
    assert "通報済みです" in client.get(res.headers["location"]).text
    with db.connect(db_path) as conn:
        assert db.report_count(conn, pid) == 1


def test_ac_08_3_two_reports_keep_post_visible(make_client, db_path, lecture_id):
    pid = add_post(db_path, lecture_id, "author", comment="まだ表示される")
    for n in range(2):
        report(make_client(f"r{n}@example.ac.jp"), pid, lecture_id)
    assert "まだ表示される" in make_client().get(f"/lectures/{lecture_id}").text


def test_hidden_post_is_excluded_from_average(make_client, db_path, lecture_id):
    add_post(db_path, lecture_id, "a", rating=5)
    bad = add_post(db_path, lecture_id, "b", rating=1)
    for n in range(3):
        report(make_client(f"r{n}@example.ac.jp"), bad, lecture_id)
    assert "評価の平均 5.0（1件）" in make_client().get(f"/lectures/{lecture_id}").text


@pytest.mark.parametrize("action,visible", [("keep", True), ("delete", False)])
def test_ac_08_4_admin_decides(make_client, db_path, lecture_id, action, visible):
    pid = add_post(db_path, lecture_id, "author", comment="判断対象")
    for n in range(3):
        report(make_client(f"r{n}@example.ac.jp"), pid, lecture_id)
    admin = make_client(ADMIN)
    res = admin.post(
        f"/admin/posts/{pid}/resolve",
        data={"action": action, "csrf_token": csrf_of(admin, "/admin")},
    )
    assert res.status_code == 303
    assert ("判断対象" in admin.get(f"/lectures/{lecture_id}").text) is visible
    with db.connect(db_path) as conn:
        assert db.report_count(conn, pid) == 0
        assert (db.get_post_lecture_id(conn, pid) is not None) is visible


def test_non_admin_cannot_use_admin_pages(client):
    assert client.get("/admin").status_code == 403
    assert client.get("/admin/cleanup").status_code == 403
    assert client.post("/admin/cleanup", data={"csrf_token": csrf_of(client)}).status_code == 403


def test_report_missing_post_is_404(client):
    res = client.post("/posts/999/report", data={"reason": "abuse", "csrf_token": csrf_of(client)})
    assert res.status_code == 404


# --- US-09 古い投稿の削除 ---------------------------------------------------------


@pytest.fixture
def admin(make_client):
    return make_client(ADMIN)


def test_ac_09_1_expired_post_is_deleted(admin, db_path, lecture_id):
    old = add_post(db_path, lecture_id, "u1", posted_on=date(2023, 3, 31))
    new = add_post(db_path, lecture_id, "u2", posted_on=date(2025, 4, 10))
    res = admin.post(
        "/admin/cleanup", data={"base": "2026-04-01", "csrf_token": csrf_of(admin, "/admin")}
    )
    assert "1件削除しました" in res.text
    with db.connect(db_path) as conn:
        assert db.get_post_lecture_id(conn, old) is None
        assert db.get_post_lecture_id(conn, new) == lecture_id


def test_ac_09_2_exactly_three_years_is_kept(db_path, lecture_id):
    pid = add_post(db_path, lecture_id, "u1", posted_on=date(2023, 4, 1))
    with db.connect(db_path) as conn:
        assert db.delete_expired(conn, date(2026, 4, 1)) == 0
        assert db.get_post_lecture_id(conn, pid) == lecture_id


def test_ac_09_3_confirmation_shows_count_and_cancel_deletes_nothing(admin, db_path, lecture_id):
    add_post(db_path, lecture_id, "u1", posted_on=date(2022, 1, 1))
    add_post(db_path, lecture_id, "u2", posted_on=date(2023, 1, 1))
    html = admin.get("/admin/cleanup", params={"base": "2026-04-01"}).text
    assert "2件を完全に削除します。元に戻せません。" in html
    assert 'href="/admin">キャンセル' in html
    with db.connect(db_path) as conn:
        assert db.count_expired(conn, date(2026, 4, 1)) == 2


def test_ac_09_4_reports_and_supplements_are_deleted(db_path, lecture_id):
    old = add_post(db_path, lecture_id, "u1", rating=1, posted_on=date(2023, 1, 1))
    add_post(db_path, lecture_id, "u2", rating=5, posted_on=date(2026, 1, 1))
    with db.connect(db_path) as conn:
        db.report_post(conn, old, "r1", db.ReportReason.ABUSE)
        db.add_supplement(conn, old, "s1", "補足です", date(2023, 2, 1))
        assert db.delete_expired(conn, date(2026, 4, 1)) == 1
        assert conn.execute("SELECT COUNT(*) FROM reports").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM supplements").fetchone()[0] == 0
        assert [p.rating for p in db.list_posts(conn, lecture_id)] == [5]


def test_ac_09_5_nothing_to_delete(admin, db_path, lecture_id):
    add_post(db_path, lecture_id, "u1", posted_on=date(2026, 1, 1))
    assert "削除する投稿はありません" in admin.get("/admin/cleanup").text
    res = admin.post("/admin/cleanup", data={"csrf_token": csrf_of(admin, "/admin")})
    assert "削除する投稿はありません" in res.text


def test_ac_09_6_leap_day(db_path, lecture_id):
    a = add_post(db_path, lecture_id, "u1", posted_on=date(2025, 2, 27))
    b = add_post(db_path, lecture_id, "u2", posted_on=date(2025, 2, 28))
    with db.connect(db_path) as conn:
        assert db.delete_expired(conn, date(2028, 2, 29)) == 1
        assert db.get_post_lecture_id(conn, a) is None
        assert db.get_post_lecture_id(conn, b) == lecture_id


def test_cleanup_rejects_bad_base_date(admin):
    assert admin.get("/admin/cleanup", params={"base": "2026-13-01"}).status_code == 400


# --- US-10 補足 ---------------------------------------------------------------


def test_ac_10_1_supplement_is_shown_under_post(client, db_path, lecture_id):
    pid = add_post(db_path, lecture_id, "u1", comment="教科書は不要")
    path = f"/lectures/{lecture_id}"
    data = {"body": "2025年度から教科書が指定されました", "csrf_token": csrf_of(client, path)}
    assert client.post(f"/posts/{pid}/supplements", data=data).status_code == 303
    html = client.get(path).text
    assert html.index("教科書は不要") < html.index("補足：2025年度から教科書が指定されました")


def test_ac_10_2_supplement_validation(client, db_path, lecture_id):
    pid = add_post(db_path, lecture_id, "u1")
    path = f"/lectures/{lecture_id}"
    res = client.post(
        f"/posts/{pid}/supplements", data={"body": "あ" * 201, "csrf_token": csrf_of(client, path)}
    )
    assert res.status_code == 400 and "補足は200文字以内です" in res.text
    res = client.post(
        f"/posts/{pid}/supplements",
        data={"body": "番号1234567", "csrf_token": csrf_of(client, path)},
    )
    assert res.status_code == 400 and "学籍番号と思われる数字（7桁以上）は書けません" in res.text


# --- NFR-05 1日20件まで ------------------------------------------------------------


def test_nfr_05_daily_write_limit(client, db_path, lecture_id):
    path = f"/lectures/{lecture_id}"
    token = csrf_of(client, path)
    for n in range(db.DAILY_WRITE_LIMIT):
        res = client.post(f"{path}/questions", data={"body": f"質問{n}", "csrf_token": token})
        assert res.status_code == 303
    res = client.post(f"{path}/questions", data={"body": "21件目", "csrf_token": token})
    assert res.status_code == 400 and "1日に書き込めるのは20件までです" in res.text
    assert post_form(client, lecture_id).status_code == 400
