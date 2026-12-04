#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GA4 + Search Console のデータを自動取得 → CSV + Markdown レポート生成。

使い方:
    python pull_data.py                # 直近28日のデータを取得
    python pull_data.py --days 90      # 直近90日
    python pull_data.py --config likefit.json  # 別プロジェクト用の設定を使う
"""
import argparse
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

try:
    from google.oauth2 import service_account
    from google.analytics.data_v1beta import BetaAnalyticsDataClient
    from google.analytics.data_v1beta.types import (
        DateRange, Dimension, Metric, RunReportRequest, OrderBy
    )
    from googleapiclient.discovery import build
except ImportError:
    print("Error: 必要なライブラリが未インストールです。")
    print("実行: pip install -r requirements.txt")
    sys.exit(1)

GA4_SCOPES = ["https://www.googleapis.com/auth/analytics.readonly"]
GSC_SCOPES = ["https://www.googleapis.com/auth/webmasters.readonly"]


def load_config(config_path):
    with open(config_path, encoding="utf-8") as f:
        return json.load(f)


def get_ga4_client(key_path):
    creds = service_account.Credentials.from_service_account_file(
        key_path, scopes=GA4_SCOPES
    )
    return BetaAnalyticsDataClient(credentials=creds)


def get_gsc_service(key_path):
    creds = service_account.Credentials.from_service_account_file(
        key_path, scopes=GSC_SCOPES
    )
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def fetch_ga4_overview(client, property_id, start, end):
    """サイト全体の基本指標を取得。"""
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        metrics=[
            Metric(name="activeUsers"),
            Metric(name="newUsers"),
            Metric(name="sessions"),
            Metric(name="screenPageViews"),
            Metric(name="averageSessionDuration"),
            Metric(name="bounceRate"),
            Metric(name="conversions"),
        ],
    )
    response = client.run_report(request)
    row = response.rows[0] if response.rows else None
    if not row:
        return {}
    return {
        "active_users": int(row.metric_values[0].value),
        "new_users": int(row.metric_values[1].value),
        "sessions": int(row.metric_values[2].value),
        "pageviews": int(row.metric_values[3].value),
        "avg_session_sec": round(float(row.metric_values[4].value), 1),
        "bounce_rate": round(float(row.metric_values[5].value) * 100, 2),
        "conversions": int(float(row.metric_values[6].value)),
    }


def fetch_ga4_pages(client, property_id, start, end, limit=20):
    """ページ別のユーザー数・PV。"""
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        dimensions=[Dimension(name="pagePath")],
        metrics=[
            Metric(name="activeUsers"),
            Metric(name="screenPageViews"),
            Metric(name="averageSessionDuration"),
        ],
        order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name="activeUsers"), desc=True)],
        limit=limit,
    )
    response = client.run_report(request)
    return [
        {
            "page": row.dimension_values[0].value,
            "users": int(row.metric_values[0].value),
            "pageviews": int(row.metric_values[1].value),
            "avg_duration_sec": round(float(row.metric_values[2].value), 1),
        }
        for row in response.rows
    ]


def fetch_ga4_sources(client, property_id, start, end, limit=15):
    """流入元別のユーザー数。"""
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        dimensions=[
            Dimension(name="sessionSource"),
            Dimension(name="sessionMedium"),
        ],
        metrics=[
            Metric(name="activeUsers"),
            Metric(name="sessions"),
            Metric(name="conversions"),
        ],
        order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name="activeUsers"), desc=True)],
        limit=limit,
    )
    response = client.run_report(request)
    return [
        {
            "source": row.dimension_values[0].value,
            "medium": row.dimension_values[1].value,
            "users": int(row.metric_values[0].value),
            "sessions": int(row.metric_values[1].value),
            "conversions": int(float(row.metric_values[2].value)),
        }
        for row in response.rows
    ]


def fetch_ga4_countries(client, property_id, start, end, limit=15):
    """国別ユーザー数(ボット検出に有用)。"""
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        dimensions=[Dimension(name="country")],
        metrics=[
            Metric(name="activeUsers"),
            Metric(name="averageSessionDuration"),
        ],
        order_bys=[OrderBy(metric=OrderBy.MetricOrderBy(metric_name="activeUsers"), desc=True)],
        limit=limit,
    )
    response = client.run_report(request)
    return [
        {
            "country": row.dimension_values[0].value,
            "users": int(row.metric_values[0].value),
            "avg_duration_sec": round(float(row.metric_values[1].value), 1),
        }
        for row in response.rows
    ]


def fetch_gsc_queries(service, site_url, start, end, limit=50):
    """検索クエリ別のクリック・表示・CTR・順位。"""
    response = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start,
            "endDate": end,
            "dimensions": ["query"],
            "rowLimit": limit,
            "startRow": 0,
        }
    ).execute()
    return [
        {
            "query": row["keys"][0],
            "clicks": row["clicks"],
            "impressions": row["impressions"],
            "ctr": round(row["ctr"] * 100, 2),
            "position": round(row["position"], 2),
        }
        for row in response.get("rows", [])
    ]


def fetch_gsc_pages(service, site_url, start, end, limit=50):
    """ページ別のクリック・表示・CTR・順位。"""
    response = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start,
            "endDate": end,
            "dimensions": ["page"],
            "rowLimit": limit,
            "startRow": 0,
        }
    ).execute()
    return [
        {
            "page": row["keys"][0],
            "clicks": row["clicks"],
            "impressions": row["impressions"],
            "ctr": round(row["ctr"] * 100, 2),
            "position": round(row["position"], 2),
        }
        for row in response.get("rows", [])
    ]


def write_csv(data, path, fieldnames):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(data)


def generate_summary_md(overview, prev_overview, pages, sources, countries,
                        queries, gsc_pages, period_label, output_path):
    """LLM相談に最適化したMarkdownレポートを生成。"""
    def pct_change(curr, prev):
        if not prev:
            return "n/a"
        diff = (curr - prev) / prev * 100
        sign = "+" if diff >= 0 else ""
        return f"{sign}{diff:.1f}%"

    # 『あと一歩』クエリ抽出(順位11-30 かつ 表示20+)
    near_misses = [q for q in queries if 11 <= q["position"] <= 30 and q["impressions"] >= 20]
    near_misses.sort(key=lambda q: q["impressions"], reverse=True)

    # 高表示・低CTRクエリ
    low_ctr = [q for q in queries if q["impressions"] >= 30 and q["ctr"] < 1.0]
    low_ctr.sort(key=lambda q: q["impressions"], reverse=True)

    # 疑わしい海外トラフィック
    suspect_countries = [c for c in countries
                         if c["country"] not in ("Japan", "日本", "(not set)")
                         and c["avg_duration_sec"] < 10 and c["users"] >= 10]

    lines = []
    lines.append(f"# 分析レポート｜{period_label}")
    lines.append(f"生成日時: {date.today().isoformat()}\n")

    # GA4 サマリー
    lines.append("## 📊 全体サマリー(GA4)\n")
    lines.append("| 指標 | 今期 | 前期比 |")
    lines.append("|---|---|---|")
    lines.append(f"| アクティブユーザー | {overview['active_users']:,} | {pct_change(overview['active_users'], prev_overview.get('active_users'))} |")
    lines.append(f"| 新規ユーザー | {overview['new_users']:,} | {pct_change(overview['new_users'], prev_overview.get('new_users'))} |")
    lines.append(f"| セッション | {overview['sessions']:,} | {pct_change(overview['sessions'], prev_overview.get('sessions'))} |")
    lines.append(f"| ページビュー | {overview['pageviews']:,} | {pct_change(overview['pageviews'], prev_overview.get('pageviews'))} |")
    lines.append(f"| 平均セッション時間 | {overview['avg_session_sec']}秒 | - |")
    lines.append(f"| 直帰率 | {overview['bounce_rate']}% | - |")
    lines.append(f"| コンバージョン(キーイベント) | {overview['conversions']:,} | {pct_change(overview['conversions'], prev_overview.get('conversions'))} |\n")

    # 流入元 TOP
    lines.append("## 🚪 流入元 TOP10\n")
    lines.append("| Source / Medium | Users | Sessions | CV |")
    lines.append("|---|---|---|---|")
    for s in sources[:10]:
        lines.append(f"| {s['source']} / {s['medium']} | {s['users']:,} | {s['sessions']:,} | {s['conversions']} |")
    lines.append("")

    # 国別
    lines.append("## 🌏 国別ユーザー数\n")
    lines.append("| 国 | Users | 平均滞在 |")
    lines.append("|---|---|---|")
    for c in countries[:10]:
        note = " 🚨" if c in suspect_countries else ""
        lines.append(f"| {c['country']}{note} | {c['users']:,} | {c['avg_duration_sec']}秒 |")
    if suspect_countries:
        lines.append(f"\n🚨 = ボット疑い(滞在<10秒 かつ ユーザー≥10)")
    lines.append("")

    # ページ別アクセス
    lines.append("## 📄 人気ページ TOP10\n")
    lines.append("| ページ | Users | PV |")
    lines.append("|---|---|---|")
    for p in pages[:10]:
        lines.append(f"| {p['page']} | {p['users']:,} | {p['pageviews']:,} |")
    lines.append("")

    # Search Console
    lines.append("## 🔍 Search Console(検索流入)\n")
    total_clicks = sum(q["clicks"] for q in queries)
    total_impressions = sum(q["impressions"] for q in queries)
    avg_ctr = (total_clicks / total_impressions * 100) if total_impressions else 0
    lines.append(f"- 総クリック: **{total_clicks:,}**")
    lines.append(f"- 総表示回数: **{total_impressions:,}**")
    lines.append(f"- 平均CTR: **{avg_ctr:.2f}%**\n")

    # Top queries
    lines.append("### 検索クエリ TOP20(クリック順)\n")
    lines.append("| クエリ | クリック | 表示 | CTR | 順位 |")
    lines.append("|---|---|---|---|---|")
    for q in sorted(queries, key=lambda x: x["clicks"], reverse=True)[:20]:
        lines.append(f"| {q['query']} | {q['clicks']} | {q['impressions']} | {q['ctr']}% | {q['position']} |")
    lines.append("")

    # 『あと一歩』クエリ
    if near_misses:
        lines.append("### 🎯 『あと一歩』キーワード(順位11-30・表示20+)\n")
        lines.append("1ページ目に押し上げれば流入激増のチャンス:\n")
        lines.append("| クエリ | 表示 | 順位 | 現CTR |")
        lines.append("|---|---|---|---|")
        for q in near_misses[:15]:
            lines.append(f"| {q['query']} | {q['impressions']} | {q['position']} | {q['ctr']}% |")
        lines.append("")

    # 高表示・低CTR
    if low_ctr:
        lines.append("### 📉 高表示・低CTRクエリ(タイトル改善候補)\n")
        lines.append("| クエリ | 表示 | CTR | 順位 |")
        lines.append("|---|---|---|---|")
        for q in low_ctr[:15]:
            lines.append(f"| {q['query']} | {q['impressions']} | {q['ctr']}% | {q['position']} |")
        lines.append("")

    # Top pages in search
    lines.append("### 検索流入 ページ別 TOP20\n")
    lines.append("| ページ | クリック | 表示 | CTR | 順位 |")
    lines.append("|---|---|---|---|---|")
    for p in sorted(gsc_pages, key=lambda x: x["clicks"], reverse=True)[:20]:
        page = p["page"].replace("https://likanon.com", "")
        lines.append(f"| {page} | {p['clicks']} | {p['impressions']} | {p['ctr']}% | {p['position']} |")
    lines.append("")

    # 簡易インサイト
    lines.append("## 💡 自動検出された要注意ポイント\n")
    issues = []
    if overview['bounce_rate'] > 60:
        issues.append(f"- 直帰率 **{overview['bounce_rate']}%** が高い(60%超)。ファーストビュー見直し候補。")
    if overview['avg_session_sec'] < 30:
        issues.append(f"- 平均滞在 **{overview['avg_session_sec']}秒** が短い。コンテンツの導入改善が必要かも。")
    if avg_ctr < 1.0 and total_impressions >= 1000:
        issues.append(f"- 全体CTR **{avg_ctr:.2f}%** が低い。タイトル・descriptionの最適化余地あり。")
    if suspect_countries:
        countries_list = ", ".join(c['country'] for c in suspect_countries[:3])
        issues.append(f"- ボット疑いの海外トラフィックあり: {countries_list}")
    if not near_misses:
        issues.append("- 『あと一歩』キーワードが見当たらない。新規コンテンツ強化が必要。")
    if not issues:
        issues.append("- 特筆すべき異常なし ✓")
    lines.extend(issues)
    lines.append("")

    lines.append("---")
    lines.append("\n_このレポートはそのままClaude等のLLMに貼り付けて相談できます_")

    output_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config.json", help="設定ファイルパス")
    parser.add_argument("--days", type=int, default=None, help="取得する日数(デフォルトはconfig値)")
    args = parser.parse_args()

    script_dir = Path(__file__).parent
    config_path = script_dir / args.config
    if not config_path.exists():
        print(f"Error: {config_path} が見つかりません。config.example.json を参考に作成してください。")
        sys.exit(1)

    cfg = load_config(config_path)
    key_path = script_dir / cfg["service_account_key_path"]
    if not key_path.exists():
        print(f"Error: サービスアカウントキー {key_path} が見つかりません。")
        sys.exit(1)

    days = args.days or cfg.get("default_period_days", 28)
    end = date.today()
    start = end - timedelta(days=days)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days)
    start_s, end_s = start.isoformat(), end.isoformat()
    prev_start_s, prev_end_s = prev_start.isoformat(), prev_end.isoformat()
    period_label = f"{start_s} 〜 {end_s}({days}日間)"

    output_dir = script_dir / cfg["output_dir"] / end.isoformat()
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"▶ 期間: {period_label}")
    print(f"▶ 出力先: {output_dir}\n")

    # GA4
    print("▶ GA4データ取得中...")
    ga4 = get_ga4_client(str(key_path))
    prop_id = cfg["ga4_property_id"]
    overview = fetch_ga4_overview(ga4, prop_id, start_s, end_s)
    prev_overview = fetch_ga4_overview(ga4, prop_id, prev_start_s, prev_end_s)
    pages = fetch_ga4_pages(ga4, prop_id, start_s, end_s)
    sources = fetch_ga4_sources(ga4, prop_id, start_s, end_s)
    countries = fetch_ga4_countries(ga4, prop_id, start_s, end_s)

    write_csv(pages, output_dir / "ga4_pages.csv",
              ["page", "users", "pageviews", "avg_duration_sec"])
    write_csv(sources, output_dir / "ga4_sources.csv",
              ["source", "medium", "users", "sessions", "conversions"])
    write_csv(countries, output_dir / "ga4_countries.csv",
              ["country", "users", "avg_duration_sec"])
    print("  ✓ GA4 完了")

    # Search Console
    print("▶ Search Consoleデータ取得中...")
    gsc = get_gsc_service(str(key_path))
    site_url = cfg["gsc_site_url"]
    queries = fetch_gsc_queries(gsc, site_url, start_s, end_s)
    gsc_pages = fetch_gsc_pages(gsc, site_url, start_s, end_s)

    write_csv(queries, output_dir / "gsc_queries.csv",
              ["query", "clicks", "impressions", "ctr", "position"])
    write_csv(gsc_pages, output_dir / "gsc_pages.csv",
              ["page", "clicks", "impressions", "ctr", "position"])
    print("  ✓ Search Console 完了")

    # Markdown レポート
    print("▶ サマリーレポート生成中...")
    summary_path = output_dir / "summary.md"
    generate_summary_md(overview, prev_overview, pages, sources, countries,
                        queries, gsc_pages, period_label, summary_path)
    print(f"  ✓ {summary_path}\n")

    print(f"🎉 完了! 以下のファイルが生成されました:")
    for f in sorted(output_dir.iterdir()):
        print(f"  - {f.relative_to(script_dir)}")


if __name__ == "__main__":
    main()
