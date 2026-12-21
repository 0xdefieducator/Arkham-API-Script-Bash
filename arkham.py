"""pull arkham transfers or hourly and daily flows into a csv."""

import argparse
import csv
import json
import os
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_URL = "https://api.arkm.com"
TRANSFER_COLUMNS = (
    "transactionHash", "blockTimestamp", "chain", "fromAddress", "fromEntityId",
    "toAddress", "toEntityId", "tokenAddress", "tokenSymbol", "unitValue", "historicalUSD",
)
FLOW_COLUMNS = ("time", "count", "usd")


def utc_time(value):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        value += "T00:00:00Z"
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as error:
        raise argparse.ArgumentTypeError("use yyyy-mm-dd or yyyy-mm-ddThh:mm:ssZ") from error


def usd_amount(value):
    try:
        amount = Decimal(value)
    except InvalidOperation as error:
        raise argparse.ArgumentTypeError("enter a non-negative usd amount") from error
    if not amount.is_finite() or amount < 0:
        raise argparse.ArgumentTypeError("enter a non-negative usd amount")
    return amount


def get_json(endpoint, params, api_key):
    url = f"{API_URL}{endpoint}?{urlencode(params)}"
    request = Request(url, headers={"Accept": "application/json"})
    request.add_unredirected_header("API-Key", api_key)
    with urlopen(request, timeout=45) as response:
        return json.load(response, parse_float=Decimal)


def transfer_rows(data):
    if not isinstance(data, dict) or not isinstance(data.get("transfers"), list):
        raise ValueError("expected a transfers list from arkham")

    rows = []
    for transfer in data["transfers"]:
        if transfer.get("toAddresses"):
            raise ValueError("transfers with multiple recipients need a separate export")
        sender = transfer.get("fromAddress") or {}
        recipient = transfer.get("toAddress") or {}
        rows.append((
            transfer.get("transactionHash"),
            transfer.get("blockTimestamp"),
            transfer.get("chain") or sender.get("chain"),
            sender.get("address"),
            (sender.get("arkhamEntity") or {}).get("id"),
            recipient.get("address"),
            (recipient.get("arkhamEntity") or {}).get("id"),
            transfer.get("tokenAddress"),
            transfer.get("tokenSymbol") or transfer.get("symbol"),
            transfer.get("unitValue"),
            transfer.get("historicalUSD"),
        ))
    return rows


def flow_rows(data):
    if not isinstance(data, list):
        raise ValueError("expected a list of time buckets from arkham")
    return [tuple(bucket[column] for column in FLOW_COLUMNS) for bucket in data]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    transfers = commands.add_parser("transfers", help="export one page of transfers")
    flows = commands.add_parser("flows", help="export hourly or daily totals")
    for command in (transfers, flows):
        command.add_argument("--base", required=True, help="arkham entity id or wallet address")
        command.add_argument("--start", required=True, type=utc_time, help="start date or utc timestamp")
        command.add_argument("--end", required=True, type=utc_time, help="end date or utc timestamp")
        command.add_argument("--tokens", help="comma-separated arkham token ids or contract addresses")
        command.add_argument("--output", required=True, type=Path, help="path to a new csv file")

    transfers.add_argument("--chain", default="ethereum", help="chain to query (default: ethereum)")
    transfers.add_argument("--flow", choices=("in", "out", "self", "all"), required=True)
    transfers.add_argument("--min-usd", type=usd_amount, help="minimum usd value per transfer")
    transfers.add_argument("--limit", type=int, default=100, metavar="1-500")
    transfers.add_argument("--offset", type=int, default=0, help="number of transfers to skip")

    flows.add_argument("--chain", help="chain to query (default: all chains)")
    flows.add_argument("--flow", choices=("in", "out"), required=True)
    flows.add_argument("--granularity", choices=("1h", "1d"), default="1h")

    args = parser.parse_args()
    if args.start >= args.end:
        parser.error("--start must be before --end")
    if args.command == "transfers":
        if not 1 <= args.limit <= 500:
            parser.error("--limit must be between 1 and 500")
        if args.offset < 0 or args.offset + args.limit > 10000:
            parser.error("--offset must be non-negative and --offset plus --limit must be at most 10000")
    if args.output.exists() or args.output.is_symlink():
        parser.error(f"output already exists: {args.output}")
    if not args.output.parent.is_dir():
        parser.error(f"output directory does not exist: {args.output.parent}")

    api_key = os.environ.get("ARKHAM_API_KEY", "").strip()
    if not api_key:
        parser.error("set ARKHAM_API_KEY before running")

    params = {
        "base": args.base,
        "flow": args.flow,
        "timeGte": args.start.isoformat() + "Z",
        "timeLte": args.end.isoformat() + "Z",
    }
    if args.chain:
        params["chains"] = args.chain
    if args.tokens:
        params["tokens"] = args.tokens

    try:
        if args.command == "transfers":
            params.update(limit=args.limit, offset=args.offset, sortKey="time", sortDir="asc")
            if args.min_usd is not None:
                params["usdGte"] = str(args.min_usd)
            data = get_json("/transfers", params, api_key)
            rows = transfer_rows(data)
            columns = TRANSFER_COLUMNS
            total = data.get("count", "unknown")
            summary = f"one page, offset {args.offset}, arkham count: {total}"
        else:
            params["granularity"] = args.granularity
            data = get_json("/transfers/histogram", params, api_key)
            rows = flow_rows(data)
            columns = FLOW_COLUMNS
            summary = f"{args.granularity} buckets, {args.flow}"
        with args.output.open("x", newline="", encoding="utf-8") as csv_file:
            writer = csv.writer(csv_file)
            writer.writerow(columns)
            writer.writerows(rows)
    except HTTPError as error:
        parser.exit(1, f"arkham returned http {error.code}: {error.reason}\n")
    except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f"could not export csv: {error}\n")

    print(f"wrote {len(rows)} rows to {args.output} ({summary})")


if __name__ == "__main__":
    main()
