#!/usr/bin/env python3
"""SBI/GMO holdings consolidator with JP/US stock support."""

from __future__ import annotations

import argparse
import csv
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


CANONICAL_FIELDS: dict[str, tuple[str, ...]] = {
    "symbol": ("銘柄コード", "コード", "ticker", "symbol", "銘柄"),
    "name": ("銘柄名", "銘柄名称", "銘柄", "name"),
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
    text = unicodedata.normalize("NFKC", (raw or "").strip())
    if not text:
        return 0.0
    if text in {"--", "-"}:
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
    if re.fullmatch(r"\d{4,5}", symbol):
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
                reader = csv.reader(f)
                raw_rows = [[cell.strip() for cell in row] for row in reader]
                parsed_rows = parse_table_rows(raw_rows)
                if parsed_rows:
                    return parsed_rows
        except Exception as exc:  # pragma: no cover
            last_error = exc
    raise ValueError(f"{path} をCSVとして読み込めませんでした: {last_error}")


def is_data_header_row(row: list[str]) -> bool:
    cells = [cell for cell in row if cell]
    if len(cells) < 3:
        return False
    symbol_aliases = set(CANONICAL_FIELDS["symbol"])
    quantity_aliases = set(CANONICAL_FIELDS["quantity"])
    price_aliases = set(CANONICAL_FIELDS["last_price"])
    has_symbol = any(cell in symbol_aliases for cell in cells)
    has_quantity = any(cell in quantity_aliases for cell in cells)
    has_price = any(cell in price_aliases for cell in cells)
    return has_symbol and has_quantity and has_price


def parse_table_rows(raw_rows: list[list[str]]) -> list[dict[str, str]]:
    parsed_rows: list[dict[str, str]] = []
    idx = 0
    while idx < len(raw_rows):
        row = raw_rows[idx]
        if not row or all(not cell for cell in row):
            idx += 1
            continue
        if not is_data_header_row(row):
            idx += 1
            continue

        header = row
        idx += 1
        while idx < len(raw_rows):
            current = raw_rows[idx]
            if not current or all(not cell for cell in current):
                break
            if is_data_header_row(current):
                break
            values = current + [""] * max(0, len(header) - len(current))
            record = {header[col]: values[col] for col in range(len(header))}
            parsed_rows.append(record)
            idx += 1
    return parsed_rows


def read_text(path: Path) -> str:
    encodings = ("utf-8-sig", "cp932", "utf-8")
    last_error: Exception | None = None
    for encoding in encodings:
        try:
            return path.read_text(encoding=encoding)
        except Exception as exc:  # pragma: no cover
            last_error = exc
    raise ValueError(f"{path} をテキストとして読み込めませんでした: {last_error}")


def normalize_text_line(text: str) -> str:
    return unicodedata.normalize("NFKC", text).strip()


def is_gmo_header_line(line: str) -> bool:
    header_keywords = (
        "銘柄名",
        "コード",
        "保有数量",
        "(注文中)",
        "平均取得単価",
        "取得金額",
        "現在値",
        "前日比",
        "評価額",
        "評価損益",
        "口座",
        "最終取得日",
        "貸株設定",
        "(貸株数)",
    )
    return any(keyword in line for keyword in header_keywords)


def is_symbol_line(line: str) -> bool:
    return bool(re.fullmatch(r"\d{4}|[A-Z][A-Z0-9.\-]{0,9}", line))


def is_quantity_line(line: str) -> bool:
    return bool(re.fullmatch(r"[+\-]?\d[\d,]*株", line))


def is_money_line(line: str) -> bool:
    return bool(re.fullmatch(r"[+\-]?\d[\d,]*(?:\.\d+)?円", line))


def is_date_line(line: str) -> bool:
    return bool(re.fullmatch(r"\d{4}/\d{2}/\d{2}", line))


def is_numeric_token(line: str) -> bool:
    return bool(re.fullmatch(r"[+\-]?\d[\d,]*(?:\.\d+)?|--|-", line))


def is_name_line(line: str) -> bool:
    if not line:
        return False
    if is_gmo_header_line(line):
        return False
    if line in {"一般", "特定", "NISA", "-", "貸株未設定", "貸株中"}:
        return False
    if line.startswith("(") and line.endswith(")"):
        return False
    if is_quantity_line(line) or is_money_line(line) or is_date_line(line):
        return False
    if "%" in line:
        return False
    return True


def parse_gmo_holdings_text(path: Path, broker: str) -> list[Position]:
    text = read_text(path)
    lines = [normalize_text_line(line) for line in text.splitlines()]
    lines = [line for line in lines if line]

    results: list[Position] = []
    for idx, line in enumerate(lines):
        if not is_name_line(line):
            continue
        if idx + 2 >= len(lines):
            continue
        symbol = lines[idx + 1].upper()
        qty_line = lines[idx + 2]
        if not is_symbol_line(symbol) or not is_quantity_line(qty_line):
            continue

        money_values: list[float] = []
        scan_idx = idx + 3
        while scan_idx < len(lines) and len(money_values) < 3:
            token = lines[scan_idx]
            if is_money_line(token):
                money_values.append(parse_number(token))
            scan_idx += 1

        if len(money_values) < 3:
            continue

        quantity = parse_number(qty_line.replace("株", ""))
        if quantity == 0:
            continue
        avg_cost = money_values[0]
        last_price = money_values[2]
        market = normalize_market("", symbol)
        currency = normalize_currency("", market)
        results.append(
            Position(
                broker=broker,
                symbol=symbol,
                name=line,
                market=market,
                currency=currency,
                quantity=quantity,
                avg_cost=avg_cost,
                last_price=last_price,
            )
        )
    return results


def is_sbi_us_section_header(line: str) -> bool:
    return bool(re.fullmatch(r"米国株式\(.+預り\)", line))


def is_sbi_symbol_market_line(line: str) -> bool:
    return bool(re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}\s+[A-Za-z][A-Za-z0-9]*", line))


def is_sbi_noise_line(line: str) -> bool:
    if not line:
        return True
    if is_sbi_us_section_header(line):
        return True
    if is_numeric_token(line):
        return True
    if line in {
        "評価額合計",
        "評価損益合計",
        "銘柄",
        "保有数量",
        "(売却注文中)",
        "取得単価",
        "参考単価",
        "現在値",
        "外貨建評価額",
        "円換算評価額",
        "外貨建評価損益",
        "円換算評価損益",
        "取引",
        "買付",
        "売却",
        "積立",
    }:
        return True
    return False


def parse_sbi_us_holdings_text(path: Path, broker: str) -> list[Position]:
    text = read_text(path)
    lines = [normalize_text_line(line) for line in text.splitlines()]
    lines = [line for line in lines if line]

    results: list[Position] = []
    for idx, line in enumerate(lines):
        if not is_sbi_symbol_market_line(line):
            continue
        symbol_market = line.split()
        symbol = symbol_market[0].upper()
        market_raw = symbol_market[1]
        if idx == 0:
            continue
        name = lines[idx - 1]
        if is_sbi_noise_line(name):
            continue

        values: list[str] = []
        scan_idx = idx + 1
        while scan_idx < len(lines) and len(values) < 3:
            token = lines[scan_idx]
            if is_sbi_us_section_header(token):
                break
            if is_numeric_token(token):
                values.append(token)
            scan_idx += 1

        if len(values) < 3:
            continue

        quantity = parse_number(values[0])
        if quantity == 0:
            continue
        avg_cost = parse_number(values[1])
        last_price = parse_number(values[2]) or avg_cost
        market = normalize_market(market_raw, symbol)
        currency = normalize_currency("USD", market)
        results.append(
            Position(
                broker=broker,
                symbol=symbol,
                name=name,
                market=market,
                currency=currency,
                quantity=quantity,
                avg_cost=avg_cost,
                last_price=last_price,
            )
        )

    return results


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


def load_positions(
    paths: list[Path],
    broker: str,
    allow_gmo_text: bool = False,
    allow_sbi_us_text: bool = False,
) -> list[Position]:
    results: list[Position] = []
    for path in paths:
        rows: list[dict[str, str]] = []
        try:
            rows = read_csv_rows(path)
        except ValueError:
            rows = []

        csv_positions: list[Position] = []
        for row in rows:
            pos = normalize_row(row, broker=broker)
            if pos:
                csv_positions.append(pos)

        if csv_positions:
            results.extend(csv_positions)
            continue

        if allow_gmo_text and broker == "GMOクリック":
            results.extend(parse_gmo_holdings_text(path, broker=broker))
            continue
        if allow_sbi_us_text and broker == "SBI":
            results.extend(parse_sbi_us_holdings_text(path, broker=broker))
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


def render_markdown(
    positions: list[dict[str, object]],
    broker_totals: dict[tuple[str, str], dict[str, float | int]],
    currency_totals: dict[str, float],
    usd_jpy: float | None,
) -> str:
    lines: list[str] = []
    lines.append("# 保有銘柄サマリー")
    lines.append("")
    lines.append("## 証券会社別合計")
    lines.append("| Broker | Currency | 銘柄数 | Value |")
    lines.append("|---|---:|---:|---:|")
    for (broker, currency), stats in sorted(broker_totals.items()):
        lines.append(
            f"| {broker} | {currency} | {int(stats['symbol_count'])} | {format_float(float(stats['value']))} |"
        )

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


def build_totals(
    positions: list[Position],
) -> tuple[dict[tuple[str, str], dict[str, float | int]], dict[str, float]]:
    broker_totals: dict[tuple[str, str], dict[str, float | int]] = {}
    currency_totals: dict[str, float] = {}
    symbol_sets: dict[tuple[str, str], set[tuple[str, str]]] = {}
    for pos in positions:
        key = (pos.broker, pos.currency)
        if key not in broker_totals:
            broker_totals[key] = {"value": 0.0, "symbol_count": 0}
            symbol_sets[key] = set()
        broker_totals[key]["value"] = float(broker_totals[key]["value"]) + pos.value
        symbol_sets[key].add((pos.symbol, pos.market))
        currency_totals[pos.currency] = currency_totals.get(pos.currency, 0.0) + pos.value
    for key in broker_totals:
        broker_totals[key]["symbol_count"] = len(symbol_sets[key])
    return broker_totals, currency_totals


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="SBI/GMO保有銘柄を統合して可視化します。",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--sbijp",
        nargs="+",
        action="append",
        default=[],
        help="SBI証券（日本株中心）のファイルパス（CSV）。複数指定可",
    )
    parser.add_argument(
        "--sbius",
        nargs="+",
        action="append",
        default=[],
        help="SBI証券（米国株中心）のファイルパス（CSV/TXT）。複数指定可",
    )
    parser.add_argument(
        "--gmo",
        nargs="+",
        action="append",
        default=[],
        help="GMOクリック証券のファイルパス（CSV/TXT）。複数指定可",
    )
    parser.add_argument("--usd-jpy", type=float, default=None, help="USDJPYレート（任意）")
    parser.add_argument("--json", action="store_true", help="JSON形式で出力")
    parser.add_argument("--output", default="", help="出力ファイルパス（未指定なら標準出力）")
    return parser.parse_args()


def flatten_arg_paths(values: list[list[str]]) -> list[Path]:
    return [Path(item) for group in values for item in group]


def main() -> int:
    args = parse_args()
    if not args.sbijp and not args.sbius and not args.gmo:
        raise SystemExit("最低1つはファイルを指定してください（--sbijp / --sbius / --gmo）")

    sbi_jp_paths = flatten_arg_paths(args.sbijp)
    sbi_us_paths = flatten_arg_paths(args.sbius)
    gmo_paths = flatten_arg_paths(args.gmo)

    positions: list[Position] = []
    positions.extend(load_positions(sbi_jp_paths, broker="SBI"))
    positions.extend(load_positions(sbi_us_paths, broker="SBI", allow_sbi_us_text=True))
    positions.extend(load_positions(gmo_paths, broker="GMOクリック", allow_gmo_text=True))
    if not positions:
        raise SystemExit("保有銘柄を検出できませんでした。CSV列名を確認してください。")

    aggregated = aggregate_positions(positions)
    broker_totals, currency_totals = build_totals(positions)

    if args.json:
        payload = {
            "holdings": aggregated,
            "broker_totals": [
                {
                    "broker": broker,
                    "currency": currency,
                    "symbol_count": int(stats["symbol_count"]),
                    "value": float(stats["value"]),
                }
                for (broker, currency), stats in sorted(broker_totals.items())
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
