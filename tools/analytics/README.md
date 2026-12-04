# GA4 + Search Console 自動分析ツール

GA4とSearch Consoleのデータを自動取得して、Markdownレポートを生成します。
**プロジェクトごとに完全分離**した構造(likanon と likefit を別々に管理)。

## 📁 フォルダ構造

```
tools/analytics/
├── pull_data.py                   # 共通スクリプト(どのプロジェクトからも使える)
├── requirements.txt               # Python依存
├── projects/
│   ├── likanon/                   # ← likanon.com 専用
│   │   ├── config.example.json
│   │   ├── config.json            # ← 自分で作る(gitignore済み)
│   │   ├── key.json               # ← 自分で配置(絶対コミット禁止)
│   │   └── reports/               # ← 日付別レポート
│   │       └── 2026-12-04/
│   │           ├── summary.md
│   │           ├── ga4_*.csv
│   │           └── gsc_*.csv
│   └── likefit/                   # ← likefit 専用(別GCP・別サービスアカウント)
│       ├── config.example.json
│       ├── config.json
│       ├── key.json
│       └── reports/
```

**完全分離のメリット**:
- likanon と likefit のGCPプロジェクト・サービスアカウント・JSONキーが別々
- 片方を事故で消しても片方は影響なし
- 権限の分離(将来的に片方だけ他人に共有も可)

---

## 📦 セットアップ(プロジェクトごとに15分)

### 既存の likefit プロジェクトを使う場合

likefit のサービスアカウント(`likefit-reader@...`)を使う:

#### STEP 1: Python環境

```bash
cd /Users/haranoreimi/likanon_web/tools/analytics
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

#### STEP 2: likefit の JSONキーを配置

1. Google Cloud Console → `likefit-reader@...` をクリック
2. 「キー」タブ → 「鍵を追加」 → 「新しい鍵を作成」 → **JSON**
3. ダウンロードされたファイルを **`projects/likefit/key.json`** にリネームして配置

#### STEP 3: API有効化(likefit の GCPプロジェクトで)

GCPコンソール → APIとサービス → ライブラリ:
- **Google Analytics Data API**
- **Search Console API**

#### STEP 4: likefit の GA4 で権限付与

GA4 → 管理 → アクセス管理 → `likefit-reader@...` を追加 → 「閲覧者」

#### STEP 5: likefit の Search Console で権限付与

Search Console → 設定 → ユーザーと権限 → `likefit-reader@...` を追加 → 「制限付き」

#### STEP 6: config.json を作成

```bash
cp projects/likefit/config.example.json projects/likefit/config.json
```

`projects/likefit/config.json` を編集:
```json
{
  "project_name": "likefit",
  "service_account_key_path": "./key.json",
  "ga4_property_id": "ここに likefit の GA4 プロパティID",
  "gsc_site_url": "sc-domain:likefit.com",
  "default_period_days": 28,
  "output_dir": "./reports"
}
```

#### STEP 7: 実行!

```bash
python pull_data.py --project likefit
```

→ `projects/likefit/reports/2026-12-04/summary.md` が生成される

---

### likanon.com 用に『完全に別』のGCPプロジェクトを作る場合(推奨)

#### STEP 1: GCPで新規プロジェクト作成

1. Google Cloud Console → 画面上部のプロジェクト名 → 「新しいプロジェクト」
2. プロジェクト名: **`likanon-analytics`** など識別しやすい名前
3. 作成

#### STEP 2: サービスアカウント作成

1. 新プロジェクトで:IAMと管理 → サービスアカウント → 「サービスアカウントを作成」
2. 名前: **`likanon-reader`**
3. ID: 自動生成されるメールアドレスをメモ(例: `likanon-reader@likanon-analytics-xxx.iam.gserviceaccount.com`)
4. ロール付与はスキップ(API側で付与するため)

#### STEP 3: JSONキー作成

1. 作成した `likanon-reader` をクリック → 「キー」タブ → 「鍵を追加」 → JSON
2. ダウンロードされたファイルを **`projects/likanon/key.json`** にリネームして配置

#### STEP 4: 新プロジェクトでAPI有効化

- Google Analytics Data API
- Search Console API

#### STEP 5: likanon の GA4 で権限付与

GA4(likanon.com のプロパティ) → 管理 → アクセス管理 → `likanon-reader@...` を追加 → 「閲覧者」

#### STEP 6: likanon の Search Console で権限付与

Search Console → likanon.com → 設定 → ユーザーと権限 → `likanon-reader@...` を追加 → 「制限付き」

#### STEP 7: config.json を作成

```bash
cp projects/likanon/config.example.json projects/likanon/config.json
```

`projects/likanon/config.json` を編集:
```json
{
  "project_name": "likanon",
  "service_account_key_path": "./key.json",
  "ga4_property_id": "542462425",
  "gsc_site_url": "sc-domain:likanon.com",
  "default_period_days": 28,
  "output_dir": "./reports"
}
```

GA4プロパティIDは GA4管理画面 → プロパティ設定で確認。

#### STEP 8: 実行!

```bash
python pull_data.py --project likanon
```

---

## 🚀 使い方

```bash
# likanon 直近28日
python pull_data.py --project likanon

# likefit 直近28日
python pull_data.py --project likefit

# likanon 直近90日
python pull_data.py --project likanon --days 90

# likanon 直近7日
python pull_data.py --project likanon --days 7
```

## 📂 出力ファイル

`projects/<プロジェクト名>/reports/<日付>/`:

- **summary.md** ← そのままClaude等に貼り付けて相談可能
- ga4_pages.csv
- ga4_sources.csv
- ga4_countries.csv
- gsc_queries.csv
- gsc_pages.csv

## 🤖 自動実行(cron設定例)

```bash
crontab -e
```

likanon だけ毎週月曜 9時:
```
0 9 * * 1 cd /Users/haranoreimi/likanon_web/tools/analytics && ./venv/bin/python pull_data.py --project likanon
```

両方を毎週月曜 9時:
```
0 9 * * 1 cd /Users/haranoreimi/likanon_web/tools/analytics && ./venv/bin/python pull_data.py --project likanon && ./venv/bin/python pull_data.py --project likefit
```

## 💡 summary.md の内容

- 全体サマリー(前期比較付き)
- 流入元 TOP10
- 国別ユーザー(**ボット検出マーク付き**)
- 人気ページ TOP10
- Search Console(クリック・表示・CTR・順位)
- 検索クエリ TOP20
- **『あと一歩』キーワード自動抽出**(順位11-30・表示20+)
- **高表示・低CTRクエリ自動抽出**(タイトル改善候補)
- **要注意ポイント自動検出**(直帰率・滞在時間・ボット疑い等)

## ➕ 新しいプロジェクト追加方法

3つ目以降のサイトを追加する場合:

```bash
mkdir -p projects/newproject/reports
cp projects/likanon/config.example.json projects/newproject/config.example.json
```

`projects/newproject/config.example.json` の `project_name` を変更。
あとは上記STEPと同じ手順でkey.jsonとconfig.jsonを配置するだけ。

## 🔐 セキュリティ

- `projects/*/key.json` は絶対にコミットしない(gitignore済み)
- `projects/*/config.json` もコミットしない(プロパティIDなど実データ含むため)
- 他人と共有しない
- 不要になったサービスアカウントは速やかに削除
- 新鍵発行時は古い鍵を削除

## 🔧 トラブルシューティング

### `PermissionDenied: 403`
→ GA4 / Search Console 側で権限付与できていない。STEP 4, 5 を再確認。

### `Property not found`
→ `ga4_property_id` が間違っている。GA4管理画面で確認。

### `Access forbidden for the site`
→ `gsc_site_url` の形式間違い。ドメインプロパティは `sc-domain:` プレフィックスが必要。
