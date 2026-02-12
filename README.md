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
  --sbi examples/sbi_sample.csv \
  --gmo examples/gmo_sample.csv \
  --usd-jpy 150
```

JSONでほしい場合:

```bash
python3 app.py \
  --sbi examples/sbi_sample.csv \
  --gmo examples/gmo_sample.csv \
  --json
```

ファイル出力:

```bash
python3 app.py \
  --sbi examples/sbi_sample.csv \
  --gmo examples/gmo_sample.csv \
  --output report.md
```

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
