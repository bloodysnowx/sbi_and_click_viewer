#!/usr/bin/env python3
"""SBI/GMO holdings consolidator with JP/US stock support."""

from __future__ import annotations

import argparse
import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


CANONICAL_FIELDS: dict[str, tuple[str, ...]] = {
    "symbol": ("銘柄コード", "コード", "ticker", "symbol", "銘柄"),
    "name": ("銘柄名", "銘柄", "name"),
    "market": ("市場", "market", "取引所"),
    "currency": ("通貨", "currency"),
    "quantity": ("保有数量", "数量", "株数", "保有株数", "qty", "quantity"),
    "avg_cost": ("平均取得単価", "取得単価", "取得価格", "平均約定単価", "avg_cost", "cost"),
    "last_price": ("現在値", "時価単価", "評価単価", "price", "last_price", "終値"),
}


@dataclass
class Position:
    broker: str
    symbol: str
    name: str
    market: str
    currency: str
    quantity: float
    avg_cost: float
    last_price: float

    @property
    def value(self) -> float:
        return self.quantity * self.last_price


def parse_number(raw: str) -> float:
    text = (raw or "").strip()
    if not text:
        return 0.0
    text = re.sub(r"[,\s円$¥]", "", text)
    return float(text)


def pick_value(row: dict[str, str], aliases: Iterable[str]) -> str:
    for key in aliases:
        if key in row and row[key] is not None and str(row[key]).strip():
            return str(row[key]).strip()
    return ""


def normalize_market(raw_market: str, symbol: str) -> str:
    text = (raw_market or "").upper()
    if any(token in text for token in ("US", "NASDAQ", "NYSE", "米国", "米")):
        return "US"
    if any(token in text for token in ("JP", "TSE", "東証", "日本")):
        return "JP"
    if re.fullmatch(r"\d{4}", symbol):
        return "JP"
    if re.fullmatch(r"[A-Z.\-]+", symbol):
        return "US"
    return "OTHER"


def normalize_currency(raw_currency: str, market: str) -> str:
    text = (raw_currency or "").upper()
    if any(token in text for token in ("USD", "US$", "米ドル", "$")):
        return "USD"
    if any(token in text for token in ("JPY", "円", "YEN", "¥")):
        return "JPY"
    return "USD" if market == "US" else "JPY"


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    encodings = ("utf-8-sig", "cp932", "utf-8")
    last_error: Exception | None = None
    for encoding in encodings:
        try:
            with path.open("r", encoding=encoding, newline="") as f:
                reader = csv.DictReader(f)
                return [dict(row) for row in reader]
        except Exception as exc:  # pragma: no cover
            last_error = exc
    raise ValueError(f"{path} をCSVとして読み込めませんでした: {last_error}")


def normalize_row(row: dict[str, str], broker: str) -> Position | None:
    symbol = pick_value(row, CANONICAL_FIELDS["symbol"]).upper()
    name = pick_value(row, CANONICAL_FIELDS["name"])
    market_raw = pick_value(row, CANONICAL_FIELDS["market"])
    currency_raw = pick_value(row, CANONICAL_FIELDS["currency"])
    qty_raw = pick_value(row, CANONICAL_FIELDS["quantity"])
    avg_raw = pick_value(row, CANONICAL_FIELDS["avg_cost"])
    price_raw = pick_value(row, CANONICAL_FIELDS["last_price"])

    if not symbol and name:
        code_in_name = re.search(r"\b([A-Z]{1,5}|\d{4})\b", name.upper())
        symbol = code_in_name.group(1) if code_in_name else ""
    if not symbol:
        return None

    quantity = parse_number(qty_raw)
    if quantity == 0:
        return None

    avg_cost = parse_number(avg_raw)
    last_price = parse_number(price_raw) or avg_cost
    market = normalize_market(market_raw, symbol)
    currency = normalize_currency(currency_raw, market)
    return Position(
        broker=broker,
        symbol=symbol,
        name=name or symbol,
        market=market,
        currency=currency,
        quantity=quantity,
        avg_cost=avg_cost,
        last_price=last_price,
    )


def load_positions(paths: list[Path], broker: str) -> list[Position]:
    results: list[Position] = []
    for path in paths:
        rows = read_csv_rows(path)
        for row in rows:
            pos = normalize_row(row, broker=broker)
            if pos:
                results.append(pos)
    return results


def aggregate_positions(positions: list[Position]) -> list[dict[str, object]]:
    buckets: dict[tuple[str, str, str], dict[str, object]] = {}
    for pos in positions:
        key = (pos.symbol, pos.market, pos.currency)
        if key not in buckets:
            buckets[key] = {
                "symbol": pos.symbol,
                "name": pos.name,
                "market": pos.market,
                "currency": pos.currency,
                "quantity": 0.0,
                "cost_sum": 0.0,
                "price_sum": 0.0,
                "value": 0.0,
            }
        bucket = buckets[key]
        bucket["name"] = bucket["name"] or pos.name
        bucket["quantity"] += pos.quantity
        bucket["cost_sum"] += pos.avg_cost * pos.quantity
        bucket["price_sum"] += pos.last_price * pos.quantity
        bucket["value"] += pos.value

    rows: list[dict[str, object]] = []
    for item in buckets.values():
        qty = float(item["quantity"])
        if qty == 0:
            continue
        rows.append(
            {
                "symbol": item["symbol"],
                "name": item["name"],
                "market": item["market"],
                "currency": item["currency"],
                "quantity": qty,
                "avg_cost": float(item["cost_sum"]) / qty,
                "last_price": float(item["price_sum"]) / qty,
                "value": float(item["value"]),
            }
        )
    return sorted(rows, key=lambda r: (str(r["market"]), str(r["symbol"])))


def format_float(value: float) -> str:
    return f"{value:,.2f}"


def render_markdown(positions: list[dict[str, object]], broker_totals: dict[tuple[str, str], float], currency_totals: dict[str, float], usd_jpy: float | None) -> str:
    lines: list[str] = []
    lines.append("# 保有銘柄サマリー")
    lines.append("")
    lines.append("## 証券会社別合計")
    lines.append("| Broker | Currency | Value |")
    lines.append("|---|---:|---:|")
    for (broker, currency), total in sorted(broker_totals.items()):
        lines.append(f"| {broker} | {currency} | {format_float(total)} |")

    lines.append("")
    lines.append("## 通貨別合計")
    lines.append("| Currency | Value |")
    lines.append("|---|---:|")
    for currency, total in sorted(currency_totals.items()):
        lines.append(f"| {currency} | {format_float(total)} |")

    if usd_jpy and "USD" in currency_totals:
        total_jpy = currency_totals.get("JPY", 0.0) + currency_totals["USD"] * usd_jpy
        lines.append("")
        lines.append(f"JPY換算合計（USDJPY={usd_jpy}）: **{format_float(total_jpy)} JPY**")

    lines.append("")
    lines.append("## 銘柄一覧")
    lines.append("| Symbol | Name | Market | Currency | Quantity | Avg Cost | Last Price | Value |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|")
    for row in positions:
        lines.append(
            "| {symbol} | {name} | {market} | {currency} | {quantity} | {avg_cost} | {last_price} | {value} |".format(
                symbol=row["symbol"],
                name=row["name"],
                market=row["market"],
                currency=row["currency"],
                quantity=format_float(float(row["quantity"])),
                avg_cost=format_float(float(row["avg_cost"])),
                last_price=format_float(float(row["last_price"])),
                value=format_float(float(row["value"])),
            )
        )
    return "\n".join(lines)


def build_totals(positions: list[Position]) -> tuple[dict[tuple[str, str], float], dict[str, float]]:
    broker_totals: dict[tuple[str, str], float] = {}
    currency_totals: dict[str, float] = {}
    for pos in positions:
        key = (pos.broker, pos.currency)
        broker_totals[key] = broker_totals.get(key, 0.0) + pos.value
        currency_totals[pos.currency] = currency_totals.get(pos.currency, 0.0) + pos.value
    return broker_totals, currency_totals


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SBI/GMO保有銘柄を統合して可視化します。")
    parser.add_argument("--sbi", nargs="*", default=[], help="SBI証券CSVファイルのパス")
    parser.add_argument("--gmo", nargs="*", default=[], help="GMOクリック証券CSVファイルのパス")
    parser.add_argument("--usd-jpy", type=float, default=None, help="USDJPYレート（任意）")
    parser.add_argument("--json", action="store_true", help="JSON形式で出力")
    parser.add_argument("--output", default="", help="出力ファイルパス（未指定なら標準出力）")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not args.sbi and not args.gmo:
        raise SystemExit("最低1つはCSVファイルを指定してください（--sbi または --gmo）")

    sbi_paths = [Path(p) for p in args.sbi]
    gmo_paths = [Path(p) for p in args.gmo]

    positions: list[Position] = []
    positions.extend(load_positions(sbi_paths, broker="SBI"))
    positions.extend(load_positions(gmo_paths, broker="GMOクリック"))
    if not positions:
        raise SystemExit("保有銘柄を検出できませんでした。CSV列名を確認してください。")

    aggregated = aggregate_positions(positions)
    broker_totals, currency_totals = build_totals(positions)

    if args.json:
        payload = {
            "holdings": aggregated,
            "broker_totals": [
                {"broker": broker, "currency": currency, "value": total}
                for (broker, currency), total in sorted(broker_totals.items())
            ],
            "currency_totals": currency_totals,
            "usd_jpy": args.usd_jpy,
        }
        content = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        content = render_markdown(aggregated, broker_totals, currency_totals, args.usd_jpy)

    if args.output:
        Path(args.output).write_text(content, encoding="utf-8")
    else:
        print(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
