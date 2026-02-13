# sbi_and_click_viewer

SBI証券とGMOクリック証券の保有銘柄CSVを統合し、日本株/米国株をまとめて可視化するCLIツールです。

## できること

- SBI証券とGMOクリック証券のCSVをまとめて読み込み
- 日本株（JPY）と米国株（USD）を同時に集計
- 銘柄ごとに数量/平均取得単価/現在値/評価額を算出
- 証券会社別・通貨別の合計を表示
- `--usd-jpy` 指定でUSD建てをJPY換算した全体金額を表示

## 使い方

```bash
python3 app.py \
  --sbijp examples/sbi_sample.csv \
  --gmo examples/gmo_sample.csv \
  --usd-jpy 150
```

`--sbijp` / `--sbius` / `--gmo` は複数回指定できます
（例: `--sbius sbi_international.txt --sbijp sbi_domestic.csv`）。
※ `--sbi` は廃止しました。

JSONでほしい場合:

```bash
python3 app.py \
  --sbijp examples/sbi_sample.csv \
  --gmo examples/gmo_sample.csv \
  --json
```

ファイル出力:

```bash
python3 app.py \
  --sbijp examples/sbi_sample.csv \
  --gmo examples/gmo_sample.csv \
  --output report.md
```

GMOクリック証券の保有株一覧を画面コピーしたテキスト（`.txt`）も、`--gmo` にそのまま渡せます:

```bash
python3 app.py \
  --sbijp examples/sbi_sample.csv \
  --gmo examples/gmo_paste_sample.txt
```

SBI証券の米国株「口座サマリー」を画面コピーしたテキスト（`.txt`）は、`--sbius` に渡せます:

```bash
python3 app.py \
  --sbius examples/sbi_us_paste_sample.txt \
  --gmo examples/gmo_paste_sample.txt
```

対応している貼り付け形式:

- 1銘柄あたり `銘柄名 -> コード -> 保有数量(株) -> 平均取得単価(円) -> 取得金額(円) -> 現在値(円)` を含む並び
- `前日比` / `評価額` / `評価損益` / `口座` / `最終取得日` / `貸株設定` はあっても無視して取り込み
- SBI米国株は `銘柄名 -> ティッカー 市場 -> 保有数量 -> 取得単価(or 参考単価) -> 現在値` を含む並びを取り込み

## CSV列名の例

以下の列名を優先的に認識します（全て必須ではありません）。

- 銘柄コード / コード / ticker / symbol
- 銘柄名 / name
- 市場 / market / 取引所
- 通貨 / currency
- 保有数量 / 数量 / 株数 / qty
- 平均取得単価 / 取得単価 / avg_cost
- 現在値 / 評価単価 / price / last_price

`市場` や `通貨` がなくても、銘柄コードから推定します。

- 4桁数字（例: `7203`）: 日本株（JP/JPY）
- 英字ティッカー（例: `AAPL`）: 米国株（US/USD）

## サンプル

- `examples/sbi_sample.csv`
- `examples/gmo_sample.csv`
- `examples/gmo_paste_sample.txt`
- `examples/sbi_us_paste_sample.txt`

## SBI証券で保有株一覧CSVをダウンロードする手順

### 日本株（円建）

1. SBI証券にログイン
2. `口座管理` を開く
3. `口座（円建）` → `保有証券` を開く
4. 画面の `CSVダウンロード` を押す

### 米国株（参考）

- 残高確認: `外国株式サイト > 口座管理 > 口座情報 > 口座サマリー`
- 取引履歴CSV: `口座管理 > 取引履歴 > 約定履歴 > CSVダウンロード`

参考リンク:

- https://search.sbisec.co.jp/v2/popwin/help/manage_03_01.html
- https://faq.sbisec.co.jp/answer/5ee9c598144d40001145dcc5/
- https://search.sbisec.co.jp/v2/popwin/help/foreign/account_06.html

## GMOクリック証券でデータを取得する手順

以下は **2026年2月12日** 時点で確認した内容です。

### 保有株一覧の確認（日本株）

1. GMOクリック証券にログイン
2. `株式` を開く
3. `保有株一覧` を開く

### CSVで取得できる項目（公式FAQ）

- 取引履歴CSV（株式）:
  - PC会員ページ: `マイページ > 精算表 > 取引履歴CSV`
  - スマホ: `ホーム > 精算表・報告書 > 精算表 > 取引履歴`

### 保有残高の確認（CSV以外）

- `マイページ > 電子書類閲覧 > 取引残高報告書`（スマホは `ホーム > 精算表・報告書 > 報告書`）

### 補足

- 公式マニュアル/FAQ上では、`保有株一覧` 画面そのもののCSVダウンロード導線は明示されていません。
- そのため、現時点では `取引履歴CSV` と `取引残高報告書` を代替データとして使う運用が現実的です。
- 本アプリでは、`保有株一覧` 画面をコピーして保存したテキスト（`.txt`）の取り込みにも対応しています。

参考リンク:

- https://www.click-sec.com/corp/kouza/entry/under_age/trading.html
- https://manual.click-sec.com/click_kabu_app-screen-holdinghistory/
- https://faq.click-sec.com/faq/show/1380
- https://faq.click-sec.com/faq/show/1377
