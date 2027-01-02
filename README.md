# PLUTUS-AGON

国会活動をスポーツの選手成績のように探索する、PLUTUSの実験的データサイト。
衆議院の公式会期一覧から最新の召集済み会期を選び、公開記録を毎日更新する静的サイト。

## 起動

```sh
python -m http.server 8000
```

ブラウザで http://localhost:8000/ を開く。公開対象はHTML/CSS/JS、`data/`、`photos/`。

## 公開サイトの構成

- `/` — 総合トップ（`portal/index.html`）
- `/activity/` — 現行国会の議員活動・名鑑・分析（既存の `index.html`）
- `/history/` — 戦後国会（検証済みスナップショット）
- `/imperial/` — 帝国議会（検証済みスナップショット）

公開時に `scripts/assemble_site.py` が共通ヘッダーと歴史系のメニューを生成する。史料のURL・本文・集計データ・検索登録禁止設定は維持する。旧トップの `?session=…`、`#member=…`、`#analysis=…` は `/activity/` に引き継ぐ。活動用データと写真は従来の `/data/`・`/photos/` に置く。

リポジトリ直下のローカルプレビューは議員活動アプリのテスト用。全体を確認する場合は、Pagesワークフローと同じ検証済みスナップショットを用意して次を実行する。

```sh
python scripts/assemble_site.py --history _history_snapshot/preview-site --imperial _imperial_snapshot/imperial-site --output _site
python -m http.server 8000 --directory _site
```

## 自動更新

`.github/workflows/pages.yml` が毎日05:37（日本時間）とmainへのpushで起動する。
GitHub Actionsの「Deploy AGON」から手動更新にも対応する。

1. 衆議院「国会会期一覧」で会期番号、召集日、終了日を確認（会期中は当日まで）。
2. 国会会議録API・衆参の議員名簿、議案、質問、参院採決等を新規取得。
3. 議員別の活動件数と活動ポイントを集計し、委員名簿・政府活動・閣法を追加。
4. データの参照整合性・集計値・前回の取得件数との比較を検証。
5. 検証済みの活動データ・写真素材庫をmainに保存し、同一ワークフローでGitHub Pagesへ公開。

公開データは一時ディレクトリで構築し、成功時だけ置き換える。失敗時は前回の正常データを維持する。
通常の公式資料は毎回取得し直す。同一実行内の重複取得のみキャッシュする。
会期が変わった時は直前の正常スナップショットを `data/archive/<会期番号>/` に保管し、
`data/sessions.json` に記録する。サイトの会期選択から過去成績を閲覧できる。
旧会期のアーカイブは切替時点の保存版であり、その後の遡及訂正を自動で反映しない。

新会期の公式一覧・会議録が未掲載の場合は公開済みの会期を維持し、翌日の実行で再試行する。
前回より主要な取得件数が減少した場合も自動公開しない。原典を確認して正当な訂正と判断した場合だけ、
手動実行の `allow_decrease` を指定する。`refresh=false` は活動データを再収集せず、`refresh_photos=false` は写真を更新しない設定。両方falseなら既存データを再公開する。

## ローカルでの更新・テスト

Python 3.12、lxml、Pillowが必要。
```sh
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/refresh.py
python scripts/refresh.py --validate-only
python scripts/refresh_photos.py
python scripts/refresh_photos.py --validate-only
node tests/test_photo_ui.js
```

`refresh.py` は処理全体の会期を統一し、`fetch_meetings.py`、`build_data.py`、`enrich_activity.py` を順番に実行する。
原典のキャッシュと中間成果物は一時ディレクトリにのみ保存し、公開・commitしない。
活動データの公開物は氏名・属性・活動件数、公式資料へのリンク、活動メタデータのみ。

## 議員顔写真

`scripts/refresh_photos.py` を既存の日次Actionsに追加。活動スナップショットと独立した `photos/` に、
検証済みの議員写真（WebP、長辺最大384px）と `manifest.json` を保存する。
同一の確認済み原画像は再ダウンロードせず、会期をまたいでも同一人物の写真を再利用する。

- Wikipediaの人物IDとWikidataの日本語氏名・衆参の在職情報・読み（登録時）を照合する。記事タイトルで特定できない場合はWikidataを氏名検索し、同じ照合条件で本人を一意に特定できた場合のみ候補にする。
- Wikidata P18を優先し、候補が一意でない場合や主候補が利用条件を満たさない場合はCommonsの depicts、本人カテゴリ、Wikipediaの先頭画像等を追加探索する。検索ヒットだけでは公開しない。集合写真の明示、異なる人物間の同一画像、曖昧な本人照合は保留する。
- Commonsのファイル単位のライセンス・著作者・出典・注意情報を検証する。CC BY、CC BY-SA、CC0、明示されたパブリックドメインのみを許可し、Creative Commonsの言語別 deed URL は正規URLに統一する。肖像権の一般的な注意表示は `personality_rights_review` として分離し、個別用途の判断が済むまで公開しない。その他の利用制限・集合写真も保留する。
- **首相官邸の公式肖像取得経路**：Wikimediaとは別に、個人名簿ページで氏名・読み・所属院・個別肖像を照合し、官邸の[コピーライトポリシー](https://www.kantei.go.jp/jp/terms.html)と[公共データ利用規約（第1.0版）](https://www.digital.go.jp/resources/open_data/public_data_license_v1.0)を確認する。候補は `scripts/official_photo_sources.json` に個別登録し、第三者の権利表示や不一致のあるものは保留。本人識別のための報道・情報提供用途に限定する。既存のCommons写真は置換しない。
- `python scripts/refresh_photos.py --official-only --budget-seconds 180` または mainへの `[photos-only] [photos-official]` タグ付きpushでこの経路のみ実行する。
- フレームを変更せずWebP変換・縮小する。写真の著作者・出典・適用ライセンス・変更内容は個人成績ページで明記する。写真がない場合は共通シルエットを表示する。
- 初回は全議員。未確認分は次回実行以降に順次収集し、未発見等は14日後、確認済みは90日後に再照合する。429/一時障害時はバックオフして中断・再開する。
- `python scripts/refresh_photos.py --only-unresolved` は再試行時期に達した未取得分だけ処理する。ルール改訂で影響する保留状態は一度前倒しで再試行し、確認済み画像は変更しない。mainへの `[photos-only] [photos-unresolved]` タグ付きpushでも同じ処理を起動できる。
- `photo-state.json` は運用台帳（Pages非公開、リポジトリでは閲覧可能）。写真取得の失敗は活動集計を止めず、公開画像の整合性は別途検証する。

本人・単独肖像の判断は公開メタデータによる自動照合であり、画像ごとの目視確認を実施したものではない。
写真の権利条件は各出典ページと適用ライセンスを参照。再利用の問い合わせ・誤掲載の報告はリポジトリのIssuesへ。

参照：[Commonsの再利用案内](https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia)、
[Wikimedia API利用制限](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits)。

## 分析機能

会期ごとの公開メンバー・活動記録をブラウザ内で集計する（新たな外部API・サーバー不要）。
「分析」メニューの4画面を独立させ、同一院の範囲で切り替えられる。

- 議員間比較：最大4人、一般活動と政務・運営を別表示。同役割内順位も併記。
- 活動推移：議員・会派・院全体の日別、会期初日基準の7日区間、累積。既存配点のうち日付のあるイベントのみを集計。日付未取得の質問主意書、公布追加点（公布日未収録）、期間外記録は除外して明示する。会派・院は1人当たりと延べ合計を切替可能。
- 委員会別分析：開催院と会議名で集計（同名の衆参委員会は分離）。会議録の同一会議URLを重複排除し、会議数と活動種別ごとの議員人回、ランキング、原典を表示。他院所属の政府側参加者も含む。新規イベントは会議録APIの開催院を保持する。旧スナップショットは同一院で照合済みの通常発言・委員出席・理事出席・議事運営の記録を根拠に開催院を復元し、特定できない会議は不明と表示する。名簿上の所属、出席義務、出席率は示さない。
- 会派詳細分析：対象役割を揃え、平均・中央値・四分位点・合計、院内と同じ階級の分布、上位議員を表示。会派は会期スナップショットの所属で集計。

## 集計上の制約
- 活動ポイントは公開記録の件数についての試験的重み付け。政策の質・議員の人格・能力を評価するものではない。
- 同じ院・会期中に確認できた役割ごとの平均値との差を参考表示する。野球のWARと同等ではない。
- 出席記録は実際に氏名の掲載された会議の数。委員異動を含む全期間の分母が確定できないため出席率・欠席数を算出しない。取得時点の委員名簿は別表示。
- 参院委員名簿は公式一覧から取得先を抽出し、一覧を取得できない場合は既知の委員会コードを使用する。未取得の個別名簿は警告に記録する。会議録上の出席記録とは別扱い。
- 修正・附帯決議は会議録で提出を明言した代表発言のみ。共同提出者やすべての動議を網羅しない。
- 閣法は内閣の実績として別表示し、個人の点には含めない。
- 衆議院の個人別採決・両院本会議の個人出席は未収集。政党内部の政策立案・交渉等の網羅的な個人実績は公開資料から確定できない。

公式出典と件数はサイトの「集計ルール」およびdata/meta.jsonを参照。
