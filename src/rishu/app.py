"""FastAPI のルーティングと画面。

ロジックは validation / stats / retention / db に置き、ここは薄く保つ。

ログインは「開発用ログイン」：大学のアカウント名を入力し、許可ドメインかどうかだけを確かめる。
本番で Microsoft Entra ID（OpenID Connect）に置き換える予定（ADR-0001、要求仕様 Q-01）。
"""

from __future__ import annotations

import logging
import os
import secrets
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from . import db
from .auth import (
    anonymous_id,
    check_csrf,
    csrf_token,
    is_allowed_account,
    load_session,
    normalize_account,
    sign_session,
)
from .models import REPORT_REASON_LABELS, TEXTBOOK_LABELS, ReportReason, Textbook
from .retention import cutoff_date
from .stats import average_rating, format_average, textbook_counts
from .validation import TERM_MAX, school_year, validate_post, validate_query, validate_text

logger = logging.getLogger(__name__)

SESSION_COOKIE = "rishu_session"
PUBLIC_PATHS = {"/login", "/health"}

# 画面に出すお知らせ。利用者の入力を画面に返さないよう、コードで受け取って文言に変える。
NOTICES = {
    "posted": "投稿しました",
    "reported": "通報しました",
    "report_dup": "通報済みです",
    "supplemented": "補足を付けました",
    "asked": "質問を投稿しました",
    "answered": "回答を投稿しました",
    "term_added": "用語を登録しました",
    "term_dup": "その用語はすでに登録されています",
}

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@dataclass
class Settings:
    """アプリの設定。テストでは直接作って渡す。"""

    db_path: str
    secret: bytes
    allowed_domains: Collection[str]
    admin_accounts: Collection[str] = field(default_factory=set)
    secure_cookie: bool = False
    today: Callable[[], date] = date.today


def settings_from_env() -> Settings:
    """環境変数から設定を読む。秘密の値はコードに書かない（NFR-11）。"""
    secret = os.environ.get("APP_SECRET", "")
    if not secret:
        logger.warning(
            "APP_SECRET が未設定のため一時的な値を使います。再起動すると匿名IDが変わります。"
        )
        secret = secrets.token_hex(32)
    return Settings(
        db_path=os.environ.get("DB_PATH", "rishu.db"),
        secret=secret.encode(),
        allowed_domains=_split(os.environ.get("ALLOWED_DOMAINS", "example.ac.jp")),
        admin_accounts={normalize_account(a) for a in _split(os.environ.get("ADMIN_ACCOUNTS", ""))},
        secure_cookie=os.environ.get("SECURE_COOKIE", "0") == "1",
    )


def _split(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


def create_app(settings: Settings) -> FastAPI:
    """設定を受け取ってアプリを組み立てる。"""
    app = FastAPI(title="履修サポートサイト")

    @app.middleware("http")
    async def require_login(request: Request, call_next):  # type: ignore[no-untyped-def]
        """ログインしていなければログイン画面へ移動させる（AC-11-1, NFR-03）。"""
        session = load_session(settings.secret, request.cookies.get(SESSION_COOKIE))
        request.state.user = session
        if session is None and request.url.path not in PUBLIC_PATHS:
            return RedirectResponse("/login", status_code=303)
        return await call_next(request)

    def user(request: Request) -> dict[str, Any]:
        return request.state.user

    def render(request: Request, name: str, status_code: int = 200, **ctx: Any) -> HTMLResponse:
        session = request.state.user
        ctx.setdefault("notice", NOTICES.get(request.query_params.get("msg", "")))
        return TEMPLATES.TemplateResponse(
            request,
            name,
            {
                "user": session,
                "csrf": csrf_token(settings.secret, session["sid"]) if session else "",
                "textbook_labels": TEXTBOOK_LABELS,
                "reason_labels": REPORT_REASON_LABELS,
                **ctx,
            },
            status_code=status_code,
        )

    def verify_csrf(request: Request, token: str) -> None:
        if not check_csrf(settings.secret, user(request)["sid"], token):
            raise HTTPException(status_code=403, detail="フォームの有効期限が切れました")

    def require_admin(request: Request) -> None:
        if not user(request).get("admin"):
            raise HTTPException(status_code=403, detail="管理者だけが使えます")

    def over_limit(conn: Any, request: Request) -> bool:
        return db.count_writes_on(conn, user(request)["uid"], settings.today()) >= (
            db.DAILY_WRITE_LIMIT
        )

    limit_message = f"1日に書き込めるのは{db.DAILY_WRITE_LIMIT}件までです"

    # --- ログイン（US-11） ------------------------------------------------------

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/login", response_class=HTMLResponse)
    def login_form(request: Request) -> HTMLResponse:
        return render(request, "login.html")

    @app.post("/login", response_class=HTMLResponse)
    def login(request: Request, account: str = Form("")) -> Response:
        if not is_allowed_account(account, settings.allowed_domains):
            return render(
                request,
                "login.html",
                status_code=403,
                error="学内のアカウントでログインしてください",
            )
        session = {
            "uid": anonymous_id(settings.secret, account),
            "admin": normalize_account(account) in settings.admin_accounts,
            "sid": secrets.token_hex(16),
        }
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(
            SESSION_COOKIE,
            sign_session(settings.secret, session),
            httponly=True,
            samesite="lax",
            secure=settings.secure_cookie,
        )
        return response

    @app.post("/logout")
    def logout(request: Request, csrf_token: str = Form("")) -> Response:
        verify_csrf(request, csrf_token)
        response = RedirectResponse("/login", status_code=303)
        response.delete_cookie(SESSION_COOKIE)
        return response

    # --- 検索（US-01） -------------------------------------------------------

    @app.get("/", response_class=HTMLResponse)
    def search(request: Request, q: str | None = None, year: str = "") -> HTMLResponse:
        with db.connect(settings.db_path) as conn:
            years = db.lecture_years(conn)
            if q is None:
                return render(request, "search.html", years=years, results=None, q="", year=year)
            query, error = validate_query(q)
            year_value = int(year) if year.isdecimal() else None
            results = db.search_lectures(conn, query, year_value) if query else None
        return render(
            request,
            "search.html",
            status_code=400 if error else 200,
            years=years,
            results=results,
            error=error,
            q=q,
            year=year,
            format_average=format_average,
        )

    # --- 講義ページ（US-03〜07, 10） ----------------------------------------------

    def lecture_page(
        request: Request,
        lecture_id: int,
        year: str = "",
        errors: list[str] | None = None,
        status_code: int = 200,
        form: dict[str, str] | None = None,
    ) -> HTMLResponse:
        with db.connect(settings.db_path) as conn:
            lecture = db.get_lecture(conn, lecture_id)
            if lecture is None:
                raise HTTPException(status_code=404, detail="講義が見つかりません")
            all_posts = db.list_posts(conn, lecture_id)
            year_value = int(year) if year.isdecimal() else None
            posts = db.list_posts(conn, lecture_id, year_value) if year_value else all_posts
            ctx = {
                "lecture": lecture,
                "posts": posts,
                "post_count": len(all_posts),
                "average": format_average(average_rating([p.rating for p in all_posts])),
                "textbook": textbook_counts(all_posts),
                "taken_years": sorted({p.taken_year for p in all_posts}, reverse=True),
                "year": year,
                "supplements": db.supplements_by_post(conn, lecture_id),
                "questions": db.list_questions(conn, lecture_id),
                "terms": db.list_terms(conn, lecture_id),
                "posted": db.has_posted(conn, lecture_id, user(request)["uid"]),
                "base_year_max": school_year(settings.today()),
            }
        return render(
            request,
            "lecture.html",
            status_code=status_code,
            errors=errors or [],
            form=form or {},
            **ctx,
        )

    @app.get("/lectures/{lecture_id}", response_class=HTMLResponse)
    def lecture_detail(request: Request, lecture_id: int, year: str = "") -> HTMLResponse:
        return lecture_page(request, lecture_id, year)

    @app.post("/lectures/{lecture_id}/posts", response_class=HTMLResponse)
    async def create_post(request: Request, lecture_id: int) -> Response:
        form = {k: str(v) for k, v in (await request.form()).items()}
        verify_csrf(request, form.get("csrf_token", ""))
        uid = user(request)["uid"]
        post, errors = validate_post(form, settings.today())
        with db.connect(settings.db_path) as conn:
            if db.get_lecture(conn, lecture_id) is None:
                raise HTTPException(status_code=404, detail="講義が見つかりません")
            if not errors and db.has_posted(conn, lecture_id, uid):
                errors = ["この講義には投稿済みです"]
            if not errors and over_limit(conn, request):
                errors = [limit_message]
            if not errors and post is not None:
                db.add_post(conn, lecture_id, uid, post, settings.today())
        if errors:
            return lecture_page(request, lecture_id, errors=errors, status_code=400, form=form)
        return RedirectResponse(f"/lectures/{lecture_id}?msg=posted", status_code=303)

    @app.post("/posts/{post_id}/report")
    def report(
        request: Request, post_id: int, reason: str = Form(""), csrf_token: str = Form("")
    ) -> Response:
        verify_csrf(request, csrf_token)
        reason_value = ReportReason(reason) if reason in set(ReportReason) else ReportReason.OTHER
        with db.connect(settings.db_path) as conn:
            lecture_id = db.get_post_lecture_id(conn, post_id)
            if lecture_id is None:
                raise HTTPException(status_code=404, detail="投稿が見つかりません")
            result = db.report_post(conn, post_id, user(request)["uid"], reason_value)
        msg = "report_dup" if result == "duplicate" else "reported"
        return RedirectResponse(f"/lectures/{lecture_id}?msg={msg}", status_code=303)

    @app.post("/posts/{post_id}/supplements", response_class=HTMLResponse)
    def supplement(
        request: Request, post_id: int, body: str = Form(""), csrf_token: str = Form("")
    ) -> Response:
        verify_csrf(request, csrf_token)
        errors = validate_text(body, "補足")
        with db.connect(settings.db_path) as conn:
            lecture_id = db.get_post_lecture_id(conn, post_id)
            if lecture_id is None:
                raise HTTPException(status_code=404, detail="投稿が見つかりません")
            if not errors and over_limit(conn, request):
                errors = [limit_message]
            if not errors:
                db.add_supplement(
                    conn, post_id, user(request)["uid"], body.strip(), settings.today()
                )
        if errors:
            return lecture_page(request, lecture_id, errors=errors, status_code=400)
        return RedirectResponse(f"/lectures/{lecture_id}?msg=supplemented", status_code=303)

    @app.post("/lectures/{lecture_id}/questions", response_class=HTMLResponse)
    def ask(
        request: Request, lecture_id: int, body: str = Form(""), csrf_token: str = Form("")
    ) -> Response:
        verify_csrf(request, csrf_token)
        errors = validate_text(body, "質問")
        with db.connect(settings.db_path) as conn:
            if db.get_lecture(conn, lecture_id) is None:
                raise HTTPException(status_code=404, detail="講義が見つかりません")
            if not errors and over_limit(conn, request):
                errors = [limit_message]
            if not errors:
                db.add_question(
                    conn, lecture_id, user(request)["uid"], body.strip(), settings.today()
                )
        if errors:
            return lecture_page(request, lecture_id, errors=errors, status_code=400)
        return RedirectResponse(f"/lectures/{lecture_id}?msg=asked", status_code=303)

    @app.post("/questions/{question_id}/answers", response_class=HTMLResponse)
    def answer(
        request: Request, question_id: int, body: str = Form(""), csrf_token: str = Form("")
    ) -> Response:
        verify_csrf(request, csrf_token)
        errors = validate_text(body, "回答")
        with db.connect(settings.db_path) as conn:
            lecture_id = db.get_question_lecture_id(conn, question_id)
            if lecture_id is None:
                raise HTTPException(status_code=404, detail="質問が見つかりません")
            if not errors and over_limit(conn, request):
                errors = [limit_message]
            if not errors:
                db.add_answer(
                    conn, question_id, user(request)["uid"], body.strip(), settings.today()
                )
        if errors:
            return lecture_page(request, lecture_id, errors=errors, status_code=400)
        return RedirectResponse(f"/lectures/{lecture_id}?msg=answered", status_code=303)

    @app.post("/lectures/{lecture_id}/terms", response_class=HTMLResponse)
    def add_term(
        request: Request,
        lecture_id: int,
        term: str = Form(""),
        description: str = Form(""),
        csrf_token: str = Form(""),
    ) -> Response:
        verify_csrf(request, csrf_token)
        errors = validate_text(term, "用語", TERM_MAX) + validate_text(description, "説明")
        with db.connect(settings.db_path) as conn:
            if db.get_lecture(conn, lecture_id) is None:
                raise HTTPException(status_code=404, detail="講義が見つかりません")
            added = not errors and db.add_term(
                conn, lecture_id, user(request)["uid"], term.strip(), description.strip()
            )
        if errors:
            return lecture_page(request, lecture_id, errors=errors, status_code=400)
        msg = "term_added" if added else "term_dup"
        return RedirectResponse(f"/lectures/{lecture_id}?msg={msg}", status_code=303)

    # --- 管理者（US-08, US-09） --------------------------------------------------

    @app.get("/admin", response_class=HTMLResponse)
    def admin(request: Request) -> HTMLResponse:
        require_admin(request)
        with db.connect(settings.db_path) as conn:
            pending = db.pending_posts(conn)
        return render(request, "admin.html", pending=pending)

    @app.post("/admin/posts/{post_id}/resolve")
    def resolve(
        request: Request, post_id: int, action: str = Form(""), csrf_token: str = Form("")
    ) -> Response:
        require_admin(request)
        verify_csrf(request, csrf_token)
        if action not in {"keep", "delete"}:
            raise HTTPException(status_code=400, detail="操作が正しくありません")
        with db.connect(settings.db_path) as conn:
            if not db.resolve_report(conn, post_id, keep=action == "keep"):
                raise HTTPException(status_code=404, detail="投稿が見つかりません")
        return RedirectResponse("/admin", status_code=303)

    def parse_base(value: str) -> date:
        if not value:
            return settings.today()
        try:
            return date.fromisoformat(value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="基準日の形式が正しくありません") from exc

    @app.get("/admin/cleanup", response_class=HTMLResponse)
    def cleanup_confirm(request: Request, base: str = "") -> HTMLResponse:
        """削除前に件数を確認する画面（AC-09-3, 09-5）。"""
        require_admin(request)
        base_date = parse_base(base)
        with db.connect(settings.db_path) as conn:
            count = db.count_expired(conn, base_date)
        return render(
            request,
            "cleanup.html",
            base=base_date,
            cutoff=cutoff_date(base_date),
            count=count,
            done=None,
        )

    @app.post("/admin/cleanup", response_class=HTMLResponse)
    def cleanup(request: Request, base: str = Form(""), csrf_token: str = Form("")) -> HTMLResponse:
        """古い投稿を完全に削除する（AC-09-1）。"""
        require_admin(request)
        verify_csrf(request, csrf_token)
        base_date = parse_base(base)
        with db.connect(settings.db_path) as conn:
            deleted = db.delete_expired(conn, base_date)
        logger.info("古い投稿を削除しました: 基準日=%s 件数=%d", base_date, deleted)
        return render(
            request,
            "cleanup.html",
            base=base_date,
            cutoff=cutoff_date(base_date),
            count=0,
            done=deleted,
        )

    return app


app = create_app(settings_from_env())

__all__ = ["Settings", "Textbook", "app", "create_app", "settings_from_env"]
