#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""GA4 + Search Console のデータを自動取得 → CSV + Markdown レポート生成。

プロジェクト完全分離型。likanon と likefit を別々に管理。

使い方:
    python pull_data.py --project likanon           # likanon 直近28日
    python pull_data.py --project likefit           # likefit 直近28日
    python pull_data.py --project likanon --days 90 # 期間指定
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
SCRIPT_DIR = Path(__file__).parent


def load_project_config(project_name):
    project_dir = SCRIPT_DIR / "projects" / project_name
    if not project_dir.exists():
        print(f"Error: プロジェクトフォルダ {project_dir} が存在しません。")
        print(f"存在するプロジェクト: {[p.name for p in (SCRIPT_DIR / 'projects').iterdir() if p.is_dir()]}")
        sys.exit(1)
    config_path = project_dir / "config.json"
    if not config_path.exists():
        print(f"Error: {config_path} がありません。")
        print(f"ヒント: cp projects/{project_name}/config.example.json projects/{project_name}/config.json")
        sys.exit(1)
    with open(config_path, encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["_project_dir"] = project_dir
    return cfg


def get_ga4_client(key_path):
    creds = service_account.Credentials.from_service_account_file(key_path, scopes=GA4_SCOPES)
    return BetaAnalyticsDataClient(credentials=creds)


def get_gsc_service(key_path):
    creds = service_account.Credentials.from_service_account_file(key_path, scopes=GSC_SCOPES)
    return build("searchconsole", "v1", credentials=creds, cache_discovery=False)


def fetch_ga4_overview(client, property_id, start, end):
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
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        dimensions=[Dimension(name="sessionSource"), Dimension(name="sessionMedium")],
        metrics=[Metric(name="activeUsers"), Metric(name="sessions"), Metric(name="conversions")],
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
    request = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        dimensions=[Dimension(name="country")],
        metrics=[Metric(name="activeUsers"), Metric(name="averageSessionDuration")],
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
    response = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start, "endDate": end,
            "dimensions": ["query"], "rowLimit": limit, "startRow": 0,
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
    response = service.searchanalytics().query(
        siteUrl=site_url,
        body={
            "startDate": start, "endDate": end,
            "dimensions": ["page"], "rowLimit": limit, "startRow": 0,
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


def generate_summary_md(cfg, overview, prev_overview, pages, sources, countries,
                        queries, gsc_pages, period_label, output_path):
    def pct_change(curr, prev):
        if not prev:
            return "n/a"
        diff = (curr - prev) / prev * 100
        sign = "+" if diff >= 0 else ""
        return f"{sign}{diff:.1f}%"

    near_misses = sorted(
        [q for q in queries if 11 <= q["position"] <= 30 and q["impressions"] >= 20],
        key=lambda q: q["impressions"], reverse=True
    )
    low_ctr = sorted(
        [q for q in queries if q["impressions"] >= 30 and q["ctr"] < 1.0],
        key=lambda q: q["impressions"], reverse=True
    )
    suspect_countries = [
        c for c in countries
        if c["country"] not in ("Japan", "日本", "(not set)")
        and c["avg_duration_sec"] < 10 and c["users"] >= 10
    ]

    lines = [
        f"# 分析レポート｜{cfg['project_name']}｜{period_label}",
        f"生成日時: {date.today().isoformat()}",
        f"サイト: {cfg['gsc_site_url']}",
        "",
        "## 📊 全体サマリー(GA4)\n",
        "| 指標 | 今期 | 前期比 |",
        "|---|---|---|",
        f"| アクティブユーザー | {overview['active_users']:,} | {pct_change(overview['active_users'], prev_overview.get('active_users'))} |",
        f"| 新規ユーザー | {overview['new_users']:,} | {pct_change(overview['new_users'], prev_overview.get('new_users'))} |",
        f"| セッション | {overview['sessions']:,} | {pct_change(overview['sessions'], prev_overview.get('sessions'))} |",
        f"| ページビュー | {overview['pageviews']:,} | {pct_change(overview['pageviews'], prev_overview.get('pageviews'))} |",
        f"| 平均セッション時間 | {overview['avg_session_sec']}秒 | - |",
        f"| 直帰率 | {overview['bounce_rate']}% | - |",
        f"| コンバージョン | {overview['conversions']:,} | {pct_change(overview['conversions'], prev_overview.get('conversions'))} |",
        "",
        "## 🚪 流入元 TOP10\n",
        "| Source / Medium | Users | Sessions | CV |",
        "|---|---|---|---|",
    ]
    for s in sources[:10]:
        lines.append(f"| {s['source']} / {s['medium']} | {s['users']:,} | {s['sessions']:,} | {s['conversions']} |")

    lines.extend(["", "## 🌏 国別ユーザー数\n", "| 国 | Users | 平均滞在 |", "|---|---|---|"])
    for c in countries[:10]:
        note = " 🚨" if c in suspect_countries else ""
        lines.append(f"| {c['country']}{note} | {c['users']:,} | {c['avg_duration_sec']}秒 |")
    if suspect_countries:
        lines.append("\n🚨 = ボット疑い(滞在<10秒 かつ ユーザー≥10)")
    lines.append("")

    lines.extend(["## 📄 人気ページ TOP10\n", "| ページ | Users | PV |", "|---|---|---|"])
    for p in pages[:10]:
        lines.append(f"| {p['page']} | {p['users']:,} | {p['pageviews']:,} |")
    lines.append("")

    total_clicks = sum(q["clicks"] for q in queries)
    total_impressions = sum(q["impressions"] for q in queries)
    avg_ctr = (total_clicks / total_impressions * 100) if total_impressions else 0
    lines.extend([
        "## 🔍 Search Console(検索流入)\n",
        f"- 総クリック: **{total_clicks:,}**",
        f"- 総表示回数: **{total_impressions:,}**",
        f"- 平均CTR: **{avg_ctr:.2f}%**",
        "",
        "### 検索クエリ TOP20(クリック順)\n",
        "| クエリ | クリック | 表示 | CTR | 順位 |",
        "|---|---|---|---|---|",
    ])
    for q in sorted(queries, key=lambda x: x["clicks"], reverse=True)[:20]:
        lines.append(f"| {q['query']} | {q['clicks']} | {q['impressions']} | {q['ctr']}% | {q['position']} |")
    lines.append("")

    if near_misses:
        lines.extend([
            "### 🎯 『あと一歩』キーワード(順位11-30・表示20+)\n",
            "1ページ目に押し上げれば流入激増のチャンス:\n",
            "| クエリ | 表示 | 順位 | 現CTR |",
            "|---|---|---|---|",
        ])
        for q in near_misses[:15]:
            lines.append(f"| {q['query']} | {q['impressions']} | {q['position']} | {q['ctr']}% |")
        lines.append("")

    if low_ctr:
        lines.extend([
            "### 📉 高表示・低CTRクエリ(タイトル改善候補)\n",
            "| クエリ | 表示 | CTR | 順位 |",
            "|---|---|---|---|",
        ])
        for q in low_ctr[:15]:
            lines.append(f"| {q['query']} | {q['impressions']} | {q['ctr']}% | {q['position']} |")
        lines.append("")

    lines.extend([
        "### 検索流入 ページ別 TOP20\n",
        "| ページ | クリック | 表示 | CTR | 順位 |",
        "|---|---|---|---|---|",
    ])
    domain = cfg['gsc_site_url'].replace('sc-domain:', '').rstrip('/')
    for p in sorted(gsc_pages, key=lambda x: x["clicks"], reverse=True)[:20]:
        page = p["page"].replace(f"https://{domain}", "")
        lines.append(f"| {page} | {p['clicks']} | {p['impressions']} | {p['ctr']}% | {p['position']} |")
    lines.append("")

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
    lines.append("\n---\n\n_このレポートはそのままClaude等のLLMに貼り付けて相談できます_")

    output_path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True, help="プロジェクト名(likanon, likefit等)")
    parser.add_argument("--days", type=int, default=None, help="期間(デフォルト:configから)")
    args = parser.parse_args()

    cfg = load_project_config(args.project)
    project_dir = cfg["_project_dir"]
    key_path = project_dir / cfg["service_account_key_path"]
    if not key_path.exists():
        print(f"Error: サービスアカウントキー {key_path} が見つかりません。")
        print(f"ヒント: ダウンロードしたJSONを {key_path} に配置してください。")
        sys.exit(1)

    days = args.days or cfg.get("default_period_days", 28)
    end = date.today()
    start = end - timedelta(days=days)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=days)
    start_s, end_s = start.isoformat(), end.isoformat()
    prev_start_s, prev_end_s = prev_start.isoformat(), prev_end.isoformat()
    period_label = f"{start_s} 〜 {end_s}({days}日間)"

    output_dir = project_dir / cfg["output_dir"] / end.isoformat()
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"▶ プロジェクト: {cfg['project_name']}")
    print(f"▶ 期間: {period_label}")
    print(f"▶ 出力先: {output_dir}\n")

    print("▶ GA4データ取得中...")
    ga4 = get_ga4_client(str(key_path))
    prop_id = cfg["ga4_property_id"]
    overview = fetch_ga4_overview(ga4, prop_id, start_s, end_s)
    prev_overview = fetch_ga4_overview(ga4, prop_id, prev_start_s, prev_end_s)
    pages = fetch_ga4_pages(ga4, prop_id, start_s, end_s)
    sources = fetch_ga4_sources(ga4, prop_id, start_s, end_s)
    countries = fetch_ga4_countries(ga4, prop_id, start_s, end_s)

    write_csv(pages, output_dir / "ga4_pages.csv", ["page", "users", "pageviews", "avg_duration_sec"])
    write_csv(sources, output_dir / "ga4_sources.csv", ["source", "medium", "users", "sessions", "conversions"])
    write_csv(countries, output_dir / "ga4_countries.csv", ["country", "users", "avg_duration_sec"])
    print("  ✓ GA4 完了")

    print("▶ Search Consoleデータ取得中...")
    gsc = get_gsc_service(str(key_path))
    site_url = cfg["gsc_site_url"]
    queries = fetch_gsc_queries(gsc, site_url, start_s, end_s)
    gsc_pages = fetch_gsc_pages(gsc, site_url, start_s, end_s)
    write_csv(queries, output_dir / "gsc_queries.csv", ["query", "clicks", "impressions", "ctr", "position"])
    write_csv(gsc_pages, output_dir / "gsc_pages.csv", ["page", "clicks", "impressions", "ctr", "position"])
    print("  ✓ Search Console 完了")

    print("▶ サマリーレポート生成中...")
    summary_path = output_dir / "summary.md"
    generate_summary_md(cfg, overview, prev_overview, pages, sources, countries,
                        queries, gsc_pages, period_label, summary_path)
    print(f"  ✓ {summary_path}\n")

    print("🎉 完了! 生成ファイル:")
    for f in sorted(output_dir.iterdir()):
        print(f"  - {f.relative_to(SCRIPT_DIR)}")


if __name__ == "__main__":
    main()
