"""ログインまわりの純粋な処理：匿名ID・署名付きセッション・CSRFトークン（副作用なし）。

標準ライブラリの hmac / hashlib だけで作る（ADR-0002：依存を増やさない）。
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from collections.abc import Collection
from typing import Any


def normalize_account(account: str) -> str:
    """アカウント名を比較用に小文字・前後の空白なしにする。"""
    return account.strip().lower()


def is_allowed_account(account: str, allowed_domains: Collection[str]) -> bool:
    """アカウントのドメインが許可リストと完全一致すれば True（AC-11-2, 11-3）。"""
    normalized = normalize_account(account)
    if normalized.count("@") != 1:
        return False
    local, domain = normalized.split("@")
    if not local or not domain:
        return False
    return domain in {d.strip().lower() for d in allowed_domains if d.strip()}


def anonymous_id(secret: bytes, account: str) -> str:
    """アカウントから本人を特定できない匿名IDを作る（NFR-02）。

    秘密の値を混ぜた HMAC-SHA256 なので、IDからアカウントを逆算できない。
    """
    digest = hmac.new(secret, normalize_account(account).encode(), hashlib.sha256)
    return digest.hexdigest()[:32]


def _sign(secret: bytes, body: bytes) -> str:
    return hmac.new(secret, body, hashlib.sha256).hexdigest()


def sign_session(secret: bytes, payload: dict[str, Any]) -> str:
    """セッション情報を改ざん検知できる文字列にする。"""
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode())
    return f"{body.decode()}.{_sign(secret, body)}"


def load_session(secret: bytes, token: str | None) -> dict[str, Any] | None:
    """署名を確かめてセッション情報を取り出す。改ざん・形式違いなら None。"""
    if not token or "." not in token:
        return None
    body, signature = token.rsplit(".", 1)
    if not hmac.compare_digest(signature, _sign(secret, body.encode())):
        return None
    try:
        payload = json.loads(base64.urlsafe_b64decode(body.encode()))
    except (binascii.Error, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def csrf_token(secret: bytes, session_id: str) -> str:
    """セッションごとのCSRFトークン（NFR-04）。"""
    return _sign(secret, b"csrf:" + session_id.encode())


def check_csrf(secret: bytes, session_id: str, token: str | None) -> bool:
    """フォームから送られたCSRFトークンが正しければ True。"""
    return bool(token) and hmac.compare_digest(csrf_token(secret, session_id), token or "")
