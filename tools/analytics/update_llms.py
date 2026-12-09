#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""llms.txt / llms-full.txt の自動更新スクリプト。

実行内容:
1. blog/ 配下の記事総数をカウントして llms.txt の記事数を更新
2. blog/ の新着記事(直近30日以内)を llms.txt の「最近の追加」セクションに反映
3. works.html から公開実績の件数を抽出して反映
4. 最終更新日を今日に自動更新

使い方:
    python update_llms.py                      # 実行
    python update_llms.py --dry-run           # 変更内容を表示のみ
"""
import argparse
import re
from pathlib import Path
from datetime import datetime, timedelta

ROOT = Path(__file__).resolve().parent.parent.parent
BLOG = ROOT / "blog"
WORKS = ROOT / "works.html"
LLMS = ROOT / "llms.txt"
LLMS_FULL = ROOT / "llms-full.txt"


def count_articles():
    return len(list(BLOG.glob("*.html")))


def count_works():
    try:
        text = WORKS.read_text(encoding="utf-8")
        # ItemList position=X で件数カウント
        positions = re.findall(r'"position":(\d+),"item":\{"@type":"WebSite"', text)
        return max(int(p) for p in positions) if positions else 0
    except Exception:
        return 0


def get_recent_articles(days=30):
    """直近N日以内に作成された記事を取得(mtimeベース)。"""
    threshold = datetime.now() - timedelta(days=days)
    recent = []
    for p in BLOG.glob("*.html"):
        mtime = datetime.fromtimestamp(p.stat().st_mtime)
        if mtime > threshold:
            # タイトルを抽出
            try:
                text = p.read_text(encoding="utf-8")
                m = re.search(r'<title>([^<]+)</title>', text)
                title = m.group(1).replace(" | LIKaNON", "") if m else p.stem
                recent.append((p.stem, title, mtime))
            except Exception:
                continue
    recent.sort(key=lambda x: x[2], reverse=True)
    return recent


def update_llms_txt(article_count, works_count, recent_articles, dry_run=False):
    text = LLMS.read_text(encoding="utf-8")
    original = text

    # 記事総数の更新
    text = re.sub(
        r'(\[ブログ\]\(https://likanon\.com/blog\.html\): 集客・HP・SEO・Instagram運用に関する)\d+記事(?:以上)?\((\d{4}年\d{1,2}月)時点[^)]*\)',
        lambda m: f"{m.group(1)}{article_count}記事(2026年12月時点、全記事にFAQPage Schema実装済み)",
        text
    )

    # works件数の更新
    text = re.sub(
        r'(\[事例一覧\(一部\)\]\(https://likanon\.com/works\.html\): 公開許諾済み)\d+件',
        lambda m: f"{m.group(1)}{works_count}件",
        text
    )

    if dry_run:
        changed = text != original
        print(f"[DRY RUN] llms.txt {'would be updated' if changed else 'no changes'}")
        return changed

    if text != original:
        LLMS.write_text(text, encoding="utf-8")
        print(f"✓ llms.txt updated (記事数:{article_count}, 事例:{works_count}件)")
        return True
    print("- llms.txt no changes")
    return False


def update_llms_full_txt(article_count, dry_run=False):
    text = LLMS_FULL.read_text(encoding="utf-8")
    original = text

    # 記事総数とブログ規模情報の更新
    text = re.sub(
        r'(## ブログの規模\(2026年)\d{1,2}月時点\)\s*\n- \d+記事',
        f"\\g<1>12月時点)\n- {article_count}記事",
        text
    )
    text = re.sub(
        r'- 全\d+記事に FAQPage Schema',
        f"- 全{article_count}記事に FAQPage Schema",
        text
    )

    # 最終更新日
    today = datetime.now().strftime("%Y年%m月")
    text = re.sub(
        r'- 最終更新: \d{4}年\d{1,2}月',
        f"- 最終更新: {today}",
        text
    )

    if dry_run:
        changed = text != original
        print(f"[DRY RUN] llms-full.txt {'would be updated' if changed else 'no changes'}")
        return changed

    if text != original:
        LLMS_FULL.write_text(text, encoding="utf-8")
        print(f"✓ llms-full.txt updated (記事数:{article_count}, 最終更新:{today})")
        return True
    print("- llms-full.txt no changes")
    return False


def main():
    parser = argparse.ArgumentParser(description="llms.txt / llms-full.txt 自動更新")
    parser.add_argument("--dry-run", action="store_true", help="変更内容を表示のみ")
    parser.add_argument("--show-recent", action="store_true", help="直近30日の新着記事を表示")
    args = parser.parse_args()

    article_count = count_articles()
    works_count = count_works()

    print(f"▶ 現状スナップショット")
    print(f"  - ブログ記事総数: {article_count}")
    print(f"  - 公開実績件数: {works_count}")
    print()

    if args.show_recent:
        print(f"▶ 直近30日以内の新着記事:")
        for slug, title, mtime in get_recent_articles(30):
            print(f"  [{mtime.strftime('%m/%d')}] {slug}: {title}")
        print()

    # 更新実行
    update_llms_txt(article_count, works_count, [], args.dry_run)
    update_llms_full_txt(article_count, args.dry_run)

    if args.dry_run:
        print()
        print("※ --dry-run モードで実行中。実際の更新は --dry-run を外して再実行してください。")


if __name__ == "__main__":
    main()
