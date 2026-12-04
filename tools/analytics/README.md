# GA4 + Search Console 自動分析ツール

GA4とSearch Consoleのデータを自動取得して、Markdownレポートを生成します。
スクショ・CSV手動共有の運用から解放されます。

## 📦 セットアップ(初回のみ・15分)

### STEP 1: Python環境の準備

```bash
cd tools/analytics
python3 -m venv venv
source venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
```

### STEP 2: サービスアカウントのJSONキーを配置

Google Cloud Console で作成済みのサービスアカウント(例: `likefit-reader`)から:

1. IAM → サービスアカウント → 該当アカウントをクリック
2. 「キー」タブ → 「鍵を追加」 → 「新しい鍵を作成」 → **JSON**形式
3. ダウンロードされた JSON を **`service-account-key.json`** にリネームして、このフォルダ直下に配置

⚠️ **絶対にGitに commit しないでください**(`.gitignore`で保護済み)

### STEP 3: GCP で API を有効化

GCPコンソール → APIとサービス → ライブラリで以下を有効化:

- **Google Analytics Data API** (GA4用)
- **Search Console API**

### STEP 4: GA4側で権限付与

1. GA4 → 管理 → アカウントのアクセス管理
2. サービスアカウントのメール(例: `likefit-reader@...gserviceaccount.com`)を追加
3. 権限: **「閲覧者」**

### STEP 5: Search Console側で権限付与

1. Search Console → 設定 → ユーザーと権限
2. 「ユーザーを追加」 → サービスアカウントのメールを入力
3. 権限: **「制限付き」**(読み取り専用)

### STEP 6: config.json を作成

```bash
cp config.example.json config.json
```

`config.json` を編集して以下を記入:

```json
{
  "service_account_key_path": "./service-account-key.json",
  "ga4_property_id": "542462425",
  "gsc_site_url": "sc-domain:likanon.com",
  "default_period_days": 28,
  "output_dir": "./reports"
}
```

- **ga4_property_id**: GA4管理画面 → プロパティ設定で確認
- **gsc_site_url**: ドメインプロパティなら `sc-domain:likanon.com`、URLプレフィックスなら `https://likanon.com/`

## 🚀 使い方

### 基本実行(直近28日)

```bash
source venv/bin/activate
python pull_data.py
```

### 期間指定

```bash
python pull_data.py --days 90    # 直近90日
python pull_data.py --days 7     # 直近7日
```

### 別プロジェクトに切り替え(例: likefit)

```bash
# config.likefit.json を別途作成しておく
python pull_data.py --config config.likefit.json
```

## 📂 出力ファイル

`reports/2026-12-04/` のような日付フォルダに:

- **summary.md** ← そのままClaude等のLLMに貼り付けて相談可能
- ga4_pages.csv
- ga4_sources.csv
- ga4_countries.csv
- gsc_queries.csv
- gsc_pages.csv

## 🤖 自動実行(cron設定例)

毎週月曜 9時に自動実行する場合:

```bash
crontab -e
```

追加:
```
0 9 * * 1 cd /Users/haranoreimi/likanon_web/tools/analytics && ./venv/bin/python pull_data.py
```

## 💡 summary.md の内容

- 全体サマリー(前期比較付き)
- 流入元 TOP10
- 国別ユーザー(ボット検出マーク付き)
- 人気ページ TOP10
- Search Console データ(クリック・表示・CTR・順位)
- 検索クエリ TOP20
- **『あと一歩』キーワード**(順位11-30・表示20+)自動抽出
- **高表示・低CTRクエリ**(タイトル改善候補)自動抽出
- 要注意ポイント自動検出(直帰率・滞在時間・ボット疑い等)

## 🔧 トラブルシューティング

### `PermissionDenied: 403 User does not have sufficient permissions`
→ GA4 / Search Console 側で権限付与できていません。STEP 4, 5 を再確認。

### `Property not found`
→ `ga4_property_id` が間違っています。GA4管理画面で確認。

### `Access forbidden for the site`
→ `gsc_site_url` の形式間違い。ドメインプロパティは `sc-domain:` プレフィックスが必要。

## 🔐 セキュリティ

- `service-account-key.json` は絶対にGitにコミットしない(`.gitignore`で保護済み)
- 他人と共有しない(秘密情報と同じ扱い)
- 不要になったサービスアカウントは速やかに削除
