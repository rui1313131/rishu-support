# アーキテクチャ — 履修サポートサイト

C4モデルのレベル1（コンテキスト）とレベル2（コンテナ）を Mermaid で書く。GitHub 上でそのまま図として表示される。

## レベル1：システムコンテキスト図

```mermaid
C4Context
    title システムコンテキスト図 — 履修サポートサイト

    Person(student, "履修前の学生", "新入生・留学生など。講義を検索し、先輩の声と用語を読む。質問する")
    Person(senior, "先輩", "受講した講義の評価・コメントを匿名で投稿する。回答・補足を書く")
    Person(admin, "管理者", "通報された投稿を確認する。3年を過ぎた投稿を削除する")

    System(app, "履修サポートサイト", "講義ごとの先輩の声を集め、検索・表示する")
    System_Ext(idp, "大学の Microsoft 365（Entra ID）", "学内アカウントの認証。現在は未接続で、開発用ログインで代替（ADR-0001）")

    Rel(student, app, "検索・閲覧・質問", "HTTPS")
    Rel(senior, app, "投稿・回答・補足・通報", "HTTPS")
    Rel(admin, app, "通報の確認・古い投稿の削除", "HTTPS")
    Rel(app, idp, "サインインの確認（予定）", "OpenID Connect")
```

- 外部に送るデータは無い。Entra ID と接続した場合も、受け取ったアカウント名は匿名IDに変換してすぐ捨てる（ADR-0003）。

## レベル2：コンテナ図

```mermaid
C4Container
    title コンテナ図 — 履修サポートサイト

    Person(user, "利用者", "学生・先輩・管理者")

    System_Boundary(b, "履修サポートサイト") {
        Container(web, "Webアプリ", "Python 3.12 / FastAPI / Jinja2", "画面の生成、ログイン、CSRF確認、入力の検証、集計")
        ContainerDb(db, "データベース", "SQLite（1ファイル）", "講義・投稿・通報・補足・質問・回答・用語。利用者は匿名IDのみ")
    }
    System_Ext(idp, "Microsoft Entra ID", "未接続（予定）")

    Rel(user, web, "使う", "HTTPS（署名付きCookieでセッション）")
    Rel(web, db, "読み書き", "sqlite3・プレースホルダ")
    Rel(web, idp, "認証（予定）", "OpenID Connect")
```

## Webアプリの中の分け方

| モジュール | 役割 | 副作用 |
|---|---|---|
| `validation.py` | 入力の検証、学籍番号・メールアドレスの検出 | なし |
| `stats.py` | 評価の平均（小数第2位を四捨五入）、教科書の集計 | なし |
| `retention.py` | 3年を過ぎたかの判定（基準日は引数） | なし |
| `auth.py` | 匿名ID・署名付きセッション・CSRFトークン | なし |
| `db.py` | SQLite の読み書き | あり（ここだけ） |
| `app.py` | ルーティングと画面 | あり（薄く保つ） |

副作用のないモジュールにロジックを寄せているので、受入条件の多くはデータベースや画面を使わずにテストできる。

## 主な流れ：投稿（US-02）

```mermaid
sequenceDiagram
    actor S as 先輩
    participant A as app.py
    participant V as validation.py
    participant D as db.py
    S->>A: POST /lectures/1/posts（CSRFトークン付き）
    A->>A: セッションの署名とCSRFトークンを確認
    A->>V: validate_post(フォーム, 基準日)
    V-->>A: エラー一覧（学籍番号・メールアドレスを含む）
    alt エラーあり
        A-->>S: 400 とエラー文（保存しない）
    else エラーなし
        A->>D: 投稿済みか・今日20件を超えていないか
        A->>D: add_post(匿名ID, 内容, 投稿日)
        A-->>S: 303 で講義ページへ
    end
```

## 決定の記録

- [ADR-0001 認証は Entra ID を前提にし、開発中は開発用ログインで代替する](adr/0001-auth-entra-id-with-dev-login.md)
- [ADR-0002 FastAPI・SQLite・標準ライブラリで作り、依存を増やさない](adr/0002-fastapi-sqlite-stdlib.md)
- [ADR-0003 利用者は匿名IDで区別し、投稿は3年で完全に削除する](adr/0003-anonymous-id-and-retention.md)
