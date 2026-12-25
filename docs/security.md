# セキュリティ — 対策とスキャンの結果

## スキャンの仕組み

| 対象 | ツール | 実行タイミング |
|---|---|---|
| 依存パッケージの既知の脆弱性 | pip-audit | CI（毎回のpush・PR） |
| 依存の更新 | Dependabot（pip・GitHub Actions） | 毎週 |
| 依存のライセンス（GPL系の混入） | pip-licenses | CI |
| 秘密情報のコミット | gitleaks | CI |
| Pythonコードの危険な書き方 | ruff の `S` ルール（bandit と同じ規則を ruff で実行） | CI（lint） |

## 設計上の対策

| 脅威 | 対策 | 確認しているテスト |
|---|---|---|
| 学外の人の利用 | ログインしていない人は `/login` と `/health` 以外へ行けない。許可ドメイン以外のアカウントは拒否（NFR-03） | `test_ac_11_1_*`, `test_ac_11_3_*`, `test_ac_11_allowed_domain_must_match_exactly` |
| Cookie の改ざん・なりすまし | セッションを HMAC-SHA256 で署名。HttpOnly・SameSite=Lax。公開時は `SECURE_COOKIE=1` | `test_session_signature_detects_tampering`, `test_forged_cookie_is_not_accepted` |
| CSRF | すべての POST でセッションに結び付いたトークンを確認（NFR-04） | `test_nfr_04_post_without_csrf_token_is_rejected`, `test_csrf_token_is_bound_to_session` |
| SQLインジェクション | すべてプレースホルダ（`?`）。検索は LIKE ではなく `instr` | `test_nfr_04_sql_like_text_is_stored_as_text`, `test_search_treats_percent_as_text` |
| XSS | Jinja2 の自動エスケープを有効のまま使う。お知らせはコードで受け取り、利用者の入力を画面に返さない | `test_nfr_04_html_is_escaped` |
| 個人情報の書き込み | 数字7桁以上とメールアドレス形式を拒否（全角も NFKC で正規化して検出、NFR-01） | `test_ac_02_4_*`, `test_ac_02_5_*` |
| 個人情報の保存 | アカウント名は匿名ID（HMAC）に変換し、DBにもCookieにも保存しない（NFR-02、ADR-0003） | `test_nfr_02_account_name_is_not_stored` |
| 荒らし | 1人1日20件まで（NFR-05）。3人の通報で非表示（US-08） | `test_nfr_05_daily_write_limit`, `test_ac_08_1_*` |
| 古い情報の残存 | 投稿日から3年を過ぎた投稿を完全に削除（NFR-06） | `test_ac_09_*` |
| 管理機能の悪用 | 管理画面は `ADMIN_ACCOUNTS` のアカウントだけ。削除の前に件数を確認させる | `test_non_admin_cannot_use_admin_pages`, `test_ac_09_3_*` |
| 秘密情報の漏えい | `APP_SECRET` は `.env` から読む（gitignore済み）。`.env.example` は空欄 | gitleaks（CI） |

## 結果と対応の記録

### 2026-12-22 #1 filelock の既知の脆弱性（pip-audit）

- **検出**: 最初の環境（Python 3.10）で `pip-audit` を実行したところ、`filelock 4.1.0` に既知の脆弱性が44件見つかった（例: CVE-2026-112906, CVE-2026-112940。修正版 4.2.1）
- **影響範囲**: filelock は pip-audit 自身の依存（pip-audit → CacheControl → filelock）で、アプリの実行時には使われない
- **対応**: 修正版は Python 3.11以上が必須だったため、対象を Python 3.11以上（CIは3.12と3.14）に引き上げた（ADR-0002 追記）。再スキャンで脆弱性0件
- **再発防止**: `requirements-dev.txt` でバージョンを固定し、Dependabot で毎週更新PRを受け取る

### 2026-12-22 #2 例外の握りつぶし（ruff S110）※旧テーマ（学食）のコード

- **検出**: 旧テーマのコードで `try / except / pass` を使っていて、ruff の S110 に指摘された
- **対応**: `logger.warning(..., exc_info=True)` で記録するようにした。テーマ変更でこのコードは削除済み（`docs/archive/gakushoku_code_v0.1.zip`）

### 2026-12-22 #3 テーマ変更後の再スキャン

- `pip-audit -r requirements-dev.txt`：既知の脆弱性 0件
- `pip-licenses --fail-on="GPL"`：GPL系 0件
- ruff（`S` ルールを含む）：指摘 0件

## 既知の限界（発表で説明すること）

1. **開発用ログインは本人確認をしない。** 許可ドメインのアカウント名を知っていれば、誰でもその人として入れる。**インターネットに公開してはいけない。** Microsoft Entra ID と接続するまでは、学内のPCでのデモに限る（ADR-0001）。
2. **氏名は自動では検出できない。** 注意書きと通報で対応している。
3. **補足・質問・回答は通報できない。** 通報できるのは投稿だけ（要求仕様では補足も通報の対象。未実装）。
4. ログイン画面には CSRF トークンが無い（ログインCSRF）。開発用ログインでは影響が小さいため後回しにした。Entra ID に置き換えるときに `state` パラメータで対策する。
5. HTTPS はアプリでは扱わない。公開するときは前段にHTTPSのリバースプロキシを置き、`SECURE_COOKIE=1` にする。
