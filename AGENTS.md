# AGENTS.md — AIコーディングエージェント向けのプロジェクト文脈

このファイルは、このリポジトリで作業するAIエージェント（OpenCode、Claude Code など）が最初に読む前提情報です。
**このファイルと `docs/requirements.md` は人間が書いて管理します。** AIは変更しないでください（`opencode.jsonc` で編集を拒否しています）。
人間が変更したら、理由を `docs/ai-log/` に残します。

## プロジェクト概要

- 名前: 履修サポートサイト（仮称、パッケージ名 `rishu`）
- 目的: 講義を受講した先輩の評価・コメント・実際の課題・教科書の要否を、履修前の学生が検索して読めるようにする
- 想定利用者: 新入生、留学生、履修前の学生、先輩（投稿する人）、管理者
- 要求仕様: `docs/requirements.md`（ストーリーは `US-01`、受入条件は `AC-01-1` の形式）
- 設計: `docs/architecture.md`、決定の記録: `docs/adr/`

## 技術スタック（変更するときは先にADRを書く）

- Python 3.11以上（CIは3.12と3.14） / FastAPI / Jinja2 / SQLite（標準ライブラリ `sqlite3`）
- 署名付きCookie・匿名ID・CSRFトークンは標準ライブラリの `hmac` と `hashlib` で作る（ADR-0002）
- テスト: pytest / lint・format: ruff / CI: GitHub Actions

## ディレクトリ構成

```
src/rishu/
  models.py      データ型（副作用なし）
  validation.py  入力の検証と個人情報の検出（副作用なし）
  stats.py       評価の平均・教科書の集計（副作用なし）
  retention.py   3年を過ぎた投稿の判定（副作用なし・決定的）
  auth.py        匿名ID・署名付きセッション・CSRF（副作用なし）
  db.py          SQLiteへの保存と読み出し（副作用はここに集める）
  app.py         FastAPIのルーティングと画面（薄く保つ）
  templates/     Jinja2テンプレート
scripts/seed_demo.py  架空のダミーデータを入れる
tests/         pytest。受入テストは test_ac_<US番号>_<連番>_... と名付ける
```

## 守ること（必須）

1. **テストの期待値は受入条件から取る。** テストを合格させるために期待値を実装に合わせて書き換えない。実装と受入条件が食い違ったら、どちらが正しいかを人間に確認する。確認待ちのテストは `xfail(strict=True)` にして理由を書く。
2. **日付で判定する処理は基準日を引数で受け取る。** `retention.py` などの中で現在時刻を読まない。テストの結果を実行日に左右させない。
3. **個人情報を保存しない。** 利用者は匿名ID（HMAC）だけで区別し、氏名・学籍番号・メールアドレスはDBにもログにも残さない。投稿の個人情報チェック（AC-02-4, 02-5）を外さない。
4. **ダミーデータは架空のものだけ。** 実在の講義・教員・学生の情報を、コード・テスト・サンプルに書かない。
5. **秘密情報をコミットしない。** `APP_SECRET` などは環境変数（`.env`、gitignore済み）から読む。
6. **依存を勝手に増やさない。** 追加するときはライセンスを確認して `docs/licenses.md` に追記してからPRに含める。GPL/AGPL/LGPLは不可。外部のコード片をコピーしたら出典URLとライセンスを記録する。
7. **入力は信用しない。** SQLはプレースホルダ（`?`）で組み立てる。Jinja2の自動エスケープを切らない。すべてのPOSTでCSRFトークンを確かめる。ログインしていない人には `/login` と `/health` 以外を見せない。
8. **1つのPRは1つのユーザーストーリー（または1つの技術的な変更）にする。** PRの説明に対応するUS番号と「AIが書いた部分」を書く。

## コマンド（Windows PowerShell）

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv -r requirements-dev.txt
uv pip install --python .venv -e . --no-deps
.venv\Scripts\ruff check .            # lint
.venv\Scripts\ruff format --check .   # フォーマット確認
.venv\Scripts\python -m pytest        # テスト（カバレッジ付き）
.venv\Scripts\python -m build         # ビルド
.venv\Scripts\python scripts\seed_demo.py --db rishu.db   # ダミーデータ
.venv\Scripts\uvicorn rishu.app:app --reload               # 起動（http://127.0.0.1:8000）
```

作業を終える前に、lint・test・build がすべて通ることを確認すること。

## コーディング規約

- 型ヒントを付ける。公開関数にはdocstringを1〜3行で書く（日本語可）
- ロジックは副作用のないモジュール（validation / stats / retention / auth）に寄せ、`app.py` は薄く保つ
- 日付は `datetime.date`。年度は4月始まり（`validation.school_year`）
- 画面の文言は受入条件の文言と完全に同じにする（テストが文言で判定するため）
