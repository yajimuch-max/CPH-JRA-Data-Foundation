# レーティング単独収集（研究用 v0.1）

既存 JRA_MASTER / EXTERNAL_MASTER / AXIS_RUNTIME は変更しない。

## 実行方法
Actions → Collect JRA Ratings Only → Run workflow → main。
最初は start_year=2025, end_year=2025, last_month=12 で実通信を試験する。
収録結果を確認後、start_year=2010, end_year=2026, last_month=12 で一括収集する。
終了後 Artifacts の RATING_RAW_COLLECTION をダウンロードする。保存期間は30日。
失敗時も成果物が生成されていれば manifest.csv と summary.json を確認する。

## 出力
- RATING_RAW_COLLECTION.zip: 原本HTML、抽出表 tables.jsonl、manifest.csv、summary.json
- 取得元URL、取得日時、SHA256、取得失敗理由を記録する。
- GⅠプレレーティングは登録馬の表。出走馬確定表ではない。
- 最終月の指定は結果一覧に適用する。GⅠプレレーティングは対象年の公開リンクを全て取得する。
- 自動コミット・定期実行・既存原本の上書きは行わない。

## 制約
取得日時は当時の公表日ではない。全行 asof_verified=False。後日改訂の可能性があり、正式な過去予想に直接投入しない。馬ID照合と収録内容の完全性の検証は別工程。
2026年末の未公開分は発表後に2026年のみ再取得する。
公開資料の取得のみを行い、収集データをリポジトリに自動公開しない。
模擬通信テスト済み。GitHub上の実通信は初回の試験で確認する。
