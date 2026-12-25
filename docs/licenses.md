# 依存ライブラリのライセンス確認

確認日: 2026-12-22
確認方法: Python 3.14の仮想環境に（最初は3.10で確認し、3.14で再確認）実際にインストールし、`pip-licenses --from=mixed` でパッケージのメタデータを読み取った。読み取れないものは `importlib.metadata` で再確認した。

> **ルール**：新しいライブラリや外部コードを追加するPRでは、この表を更新すること。表に載っていない依存は追加しない（AGENTS.md参照）。

## 結論

- 使う予定の依存（推移的依存を含む）はすべて**寛容ライセンス**（MIT / BSD / Apache-2.0 / PSF）だった。
- **GPL・AGPLなどの強いコピーレフトは0件。**
- `certifi`（MPL-2.0）は開発用ツール（pip-audit → requests）を通して入るだけで、改変も再配布もしないので問題ない。
- 本リポジトリ自体のライセンスはMIT（`LICENSE`）。上の依存と矛盾しない。
- 外部のコード片（Stack Overflow、ブログ、他チームなど）は**現時点でコピーしていない**。コピーする場合は出典URLとライセンスを下の「外部コード」表に追記する。

## 実行時の依存（アプリに必要）

| パッケージ | バージョン | ライセンス | 入る理由 |
|---|---|---|---|
| fastapi | 0.168.4 | MIT | Webフレームワーク |
| starlette | 1.11.2 | BSD-3-Clause | fastapiの依存 |
| pydantic | 2.14.4 | MIT | fastapiの依存 |
| pydantic_core | 2.50.5 | MIT | pydanticの依存 |
| annotated-types | 0.8.0 | MIT | pydanticの依存 |
| annotated-doc | 0.0.7 | MIT | fastapiの依存 |
| typing-inspection | 0.4.5 | MIT | pydanticの依存 |
| typing_extensions | 4.16.0 | PSF-2.0 | 各所の依存 |
| opentelemetry-api | 1.46.2 | Apache-2.0 | fastapiの依存（当初は開発用と誤分類していた） |
| anyio | 4.16.0 | MIT | starletteの依存 |
| idna | 3.22 | BSD-3-Clause | anyioの依存 |
| uvicorn | 0.58.0 | BSD-3-Clause | ASGIサーバー |
| click | 8.5.1 | BSD-3-Clause | uvicornの依存 |
| h11 | 0.16.0 | MIT | uvicornの依存 |
| colorama | 0.4.6 | BSD-3-Clause | clickの依存（Windowsのみ） |
| Jinja2 | 3.1.6 | BSD-3-Clause | HTMLテンプレート |
| MarkupSafe | 3.0.4 | BSD-3-Clause | Jinja2の依存（自動エスケープ） |
| python-multipart | 0.0.37 | Apache-2.0 | CSVファイルのアップロード |

DBはPython標準の `sqlite3`、統計はPython標準の `statistics` を使うため、追加の依存はない。

## 開発時のみの依存（テスト・lint・ビルド・スキャン）

| パッケージ | バージョン | ライセンス |
|---|---|---|
| pytest | 9.2.0 | MIT |
| pytest-cov / coverage | 7.1.0 / 7.18.0 | MIT / Apache-2.0 |
| iniconfig, pluggy | — | MIT |
| ruff | 0.17.8 | MIT |
| httpx, httpcore | 0.29.0 / 1.0.9 | BSD-3-Clause |
| build, pyproject_hooks, tomli | 1.6.1 / 1.3.3 / 2.5.0 | MIT |
| pip-audit | 2.10.1 | Apache-2.0 |
| （pip-auditの依存）CacheControl, cyclonedx-python-lib, license-expression, msgpack, packaging, pip_api, py-serializable, requests, sortedcontainers | — | Apache-2.0（packagingはApache-2.0 OR BSD-2-Clause） |
| （pip-auditの依存）boolean.py, Pygments | — | BSD-2-Clause |
| （pip-auditの依存）charset-normalizer, filelock（4.7.0、脆弱性対応で更新。security.md参照）, markdown-it-py, mdurl, packageurl-python, pip-requirements-parser, platformdirs, pyparsing, rich, tomli_w, urllib3 | — | MIT |
| （pip-auditの依存）defusedxml | 0.7.1 | PSF |
| （pip-auditの依存）certifi | 2026.11.20 | **MPL-2.0**（上記のとおり問題なし） |
| pip-licenses | 6.0.2 | MIT |
| prettytable, wcwidth | 3.18.0 / 0.9.6 | BSD-3-Clause / MIT |

## フロントエンド（予定）

| ライブラリ | ライセンス | 状態 |
|---|---|---|
| Chart.js | MIT | 未導入（テーマ変更でグラフは不要になった） |
| authlib | BSD-3-Clause | **未導入**。Entra ID と接続するときの候補（ADR-0001）。導入時に再確認する |
| msal | MIT | **未導入**。同上 |

## 外部コード（コピーしたコード片）

| ファイル | 出典URL | ライセンス | 追加したPR |
|---|---|---|---|
| （なし） | | | |

## 再確認の手順

```powershell
.venv\Scripts\python -m piplicenses --from=mixed --order=license
```

CIでも `python -m piplicenses --partial-match --fail-on="GPL"`（AGPL・LGPLも部分一致で検出）を実行し、コピーレフトの依存が入ったら赤になるようにしてある。


## 追記（2026-12-22）テーマ変更（学食 → 履修サポートサイト）

- アプリのテーマを変えたが、**実行時の依存は変わっていない**（fastapi・uvicorn・jinja2・python-multipart）。上の表はそのまま有効。
- セッションの署名・CSRF・匿名IDは標準ライブラリ（`hmac`・`hashlib`）で作ったため、`itsdangerous` などは追加していない（ADR-0002）。
- 再確認: `pip-licenses --fail-on="GPL"` で GPL系 0件。
- 外部のコード片は引き続きコピーしていない。
