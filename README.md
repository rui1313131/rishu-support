# 履修サポートサイト（仮称）

講義を受講した先輩の**評価・コメント・実際の課題・教科書が必要だったか**を、履修前の学生が検索して読める学内向けのWebアプリです。
ソフトウェア工学の最終課題「AIエージェントと協働して開発する小規模Webサービス」として作っています。

- 想定利用者: 新入生、留学生、履修前の学生、先輩（投稿する人）、管理者
- 利用者は匿名ID（HMAC）だけで区別し、氏名・学籍番号・メールアドレスは保存しません
- ログインは現在**開発用**（許可ドメインのアカウント名を入力するだけ）です。大学の Microsoft 365 との連携は未実装です（ADR-0001）

## 動かし方（Windows PowerShell）

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv -r requirements-dev.txt
uv pip install --python .venv -e . --no-deps
Copy-Item .env.example .env   # APP_SECRET などを入れる
.venv\Scripts\python scripts\seed_demo.py --db rishu.db
.venv\Scripts\uvicorn rishu.app:app --reload
```

`http://127.0.0.1:8000` を開き、`ALLOWED_DOMAINS` のドメインのアカウント名（例 `you@example.ac.jp`）でログインします。
`ADMIN_ACCOUNTS` に入れたアカウントは管理画面（通報の確認・古い投稿の削除）を使えます。

`.env` の値は、PowerShell なら次のように読み込めます（uvicorn は `.env` を自動では読みません）。

```powershell
Get-Content .env | Where-Object { $_ -match '^[A-Z_]+=' } | ForEach-Object { $k, $v = $_ -split '=', 2; Set-Item "env:$k" $v }
```

## 文書

| 文書 | 内容 |
|---|---|
| [docs/requirements.md](docs/requirements.md) | 要求仕様（ユーザーストーリー・受入条件・非機能要求） |
| [AGENTS.md](AGENTS.md) | AIエージェントへの指示 |
| [docs/architecture.md](docs/architecture.md) | C4 コンテキスト図・コンテナ図 |
| [docs/adr/](docs/adr/) | 設計の決定記録 |
| [docs/security.md](docs/security.md) | セキュリティの対策とスキャン結果 |
| [docs/licenses.md](docs/licenses.md) | 依存ライブラリのライセンス確認 |
| [docs/ai-log/](docs/ai-log/) | AIとの協働の記録 |
| [docs/plan.md](docs/plan.md) | 発表までの計画 |

## ライセンス

MIT（[LICENSE](LICENSE)）。依存ライブラリのライセンスは [docs/licenses.md](docs/licenses.md) を参照。
