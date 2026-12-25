"""デモ用のダミーデータをデータベースに入れる。

講義名・教員名・投稿はすべて架空のもので、実在の講義・人物とは関係ない（AGENTS.md の規則5）。
乱数の種と基準日を固定しているので、何度実行しても同じデータになる。

使い方:
    python scripts/seed_demo.py --db rishu.db --base 2026-04-01
"""

from __future__ import annotations

import argparse
import random
from datetime import date, timedelta

from rishu import db
from rishu.auth import anonymous_id
from rishu.models import PostInput, Textbook

SEED = 42
DEMO_SECRET = b"demo-only-not-a-real-secret"

LECTURES = [
    ("情報基礎", "山田"),
    ("データ構造とアルゴリズム", "山田"),
    ("ソフトウェア工学", "佐藤"),
    ("線形代数", "鈴木"),
    ("微分積分", "鈴木"),
    ("日本語表現", "高橋"),
    ("英語コミュニケーション", "伊藤"),
    ("情報倫理", "渡辺"),
]
# 2021・2022年度の投稿の一部は3年を過ぎるので、古い投稿の削除（US-09）を試せる
YEARS = [2021, 2022, 2024, 2025]
COMMENTS = [
    "毎週小テストがあるので、復習しておくと楽です",
    "説明が丁寧で、初めてでも分かりやすかった",
    "課題が多めだけど、その分力がつきます",
    "出席は毎回取られます",
    "期末試験の比重が大きいです",
    "グループワークが中心で、話す機会が多い",
    "板書が速いので、スライドを見返すのがおすすめ",
    "前半は易しく、後半から難しくなります",
]
ASSIGNMENTS = ["レポート3回", "期末試験のみ", "毎週の小課題", "グループ発表1回", ""]
RECOMMENDED = ["プログラミング初心者", "情報系の大学院に進みたい人", "数学が好きな人", "", ""]
TERMS = {
    "情報基礎": [("アルゴリズム", "問題を解くための手順"), ("変数", "値を入れておく名前つきの箱")],
    "線形代数": [
        ("行列", "数を縦と横に並べたもの"),
        ("固有値", "行列をかけても向きが変わらない量"),
    ],
}


def seed(path: str, base: date, users: int = 30) -> int:
    """ダミーデータを入れ、入れた投稿の数を返す。"""
    rng = random.Random(SEED)
    user_ids = [anonymous_id(DEMO_SECRET, f"demo{n}@example.ac.jp") for n in range(users)]
    count = 0
    with db.connect(path) as conn:
        for year in YEARS:
            for name, teacher in LECTURES:
                lecture_id = db.add_lecture(conn, name, teacher, year)
                for uid in rng.sample(user_ids, rng.randint(0, 6)):
                    if db.has_posted(conn, lecture_id, uid):
                        continue
                    post = PostInput(
                        rating=rng.randint(1, 5),
                        comment=rng.choice(COMMENTS),
                        taken_year=year,
                        textbook=rng.choice(list(Textbook)),
                        assignment=rng.choice(ASSIGNMENTS),
                        recommended_for=rng.choice(RECOMMENDED),
                    )
                    # 投稿日は受講した年度の後半（翌年2月）以降。基準日より後にはしない
                    first_day = date(year + 1, 2, 1)
                    posted_on = min(first_day + timedelta(days=rng.randint(0, 400)), base)
                    db.add_post(conn, lecture_id, uid, post, posted_on)
                    count += 1
                for term, description in TERMS.get(name, []):
                    db.add_term(conn, lecture_id, user_ids[0], term, description)
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="rishu.db")
    parser.add_argument("--base", default="2026-04-01", type=date.fromisoformat)
    args = parser.parse_args()
    print(f"{seed(args.db, args.base)}件の投稿を入れました: {args.db}")


if __name__ == "__main__":
    main()
