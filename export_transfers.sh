#!/usr/bin/env bash
set -euo pipefail

usage() {
    cat <<'USAGE'
Usage: ./export_transfers.sh --base ENTITY --flow in|out|all --start UTC --end UTC --output FILE
                             [--chain CHAIN] [--limit 1-500] [--offset N]

Export one page from the Arkham Intel API. Set ARKHAM_API_KEY before running.
Use UTC dates (YYYY-MM-DD) or UTC timestamps (YYYY-MM-DDTHH:MM:SSZ).
Chain defaults to ethereum, limit to 100, and offset to 0.
USAGE
}

fail() {
    printf '%s\n' "$*" >&2
    exit 1
}

base='' flow='' start='' end='' output=''
chain=ethereum limit=100 offset=0
while [[ $# -gt 0 ]]; do
    case "$1" in
        -h|--help) usage; exit 0 ;;
        --base|--flow|--start|--end|--output|--chain|--limit|--offset)
            [[ $# -ge 2 && -n "$2" && "$2" != --* ]] || fail "Missing value for $1"
            case "$1" in
                --base) base=$2 ;;
                --flow) flow=$2 ;;
                --start) start=$2 ;;
                --end) end=$2 ;;
                --output) output=$2 ;;
                --chain) chain=$2 ;;
                --limit) limit=$2 ;;
                --offset) offset=$2 ;;
            esac
            shift 2 ;;
        *) fail "Unknown option: $1. See --help." ;;
    esac
done

[[ -n "$base" && -n "$start" && -n "$end" && -n "$output" ]] || fail 'See --help for required options.'
case "$flow" in in|out|all) ;; *) fail '--flow must be in, out, or all.' ;; esac
date_pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
timestamp_pattern='^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$'
if [[ "$start" =~ $date_pattern ]]; then start="${start}T00:00:00Z"; fi
if [[ "$end" =~ $date_pattern ]]; then end="${end}T00:00:00Z"; fi
[[ "$start" =~ $timestamp_pattern && "$end" =~ $timestamp_pattern && "$start" < "$end" ]] \
    || fail 'Use UTC dates or timestamps, with --start before --end.'
[[ "$limit" =~ ^[1-9][0-9]{0,2}$ && "$limit" -le 500 ]] || fail '--limit must be between 1 and 500.'
[[ "$offset" =~ ^(0|[1-9][0-9]{0,4})$ && "$offset" -lt 10000 ]] || fail '--offset must be between 0 and 9999.'
[[ -n "${ARKHAM_API_KEY:-}" ]] || fail 'Set ARKHAM_API_KEY before running.'
[[ ! -e "$output" && ! -L "$output" ]] || fail "Output already exists: $output"
command -v jq >/dev/null || fail 'Install jq before running.'

output_dir=$(dirname -- "$output")
work_dir=$(mktemp -d "$output_dir/.arkham-export.XXXXXX")
trap 'rm -f -- "$work_dir/page.json" "$work_dir/transfers.csv"; rmdir -- "$work_dir"' EXIT

curl --silent --show-error --fail --max-time 45 --get \
    --header "API-Key: $ARKHAM_API_KEY" \
    --data-urlencode "base=$base" \
    --data-urlencode "flow=$flow" \
    --data-urlencode "timeGte=$start" \
    --data-urlencode "timeLte=$end" \
    --data-urlencode "chains=$chain" \
    --data-urlencode "limit=$limit" \
    --data-urlencode "offset=$offset" \
    --data-urlencode 'sortKey=time' \
    --data-urlencode 'sortDir=asc' \
    --output "$work_dir/page.json" \
    'https://api.arkm.com/transfers'

row_count=$(jq -er '.transfers | if type == "array" then length else error("Expected a transfers array") end' "$work_dir/page.json")
total=$(jq -r '.count // .total // "unknown"' "$work_dir/page.json")
jq -r '
    (["transactionHash","blockTimestamp","chain","fromAddress","fromEntityId",
      "toAddress","toEntityId","tokenAddress","tokenSymbol","unitValue","historicalUSD"] | @csv),
    (.transfers[] |
      if ((.toAddresses // []) | length) > 0 then error("Multiple-recipient transfers are unsupported; use an EVM chain") else . end | [
        .transactionHash, .blockTimestamp, (.chain // .fromAddress.chain),
        .fromAddress.address, .fromAddress.arkhamEntity.id,
        .toAddress.address, .toAddress.arkhamEntity.id,
        .tokenAddress, (.tokenSymbol // .symbol), .unitValue, .historicalUSD
    ] | @csv)
' "$work_dir/page.json" > "$work_dir/transfers.csv"
# A hard link publishes the finished CSV and fails if another file already exists.
ln -T -- "$work_dir/transfers.csv" "$output" 2>/dev/null || {
    # macOS ln lacks -T. Guard against existing destinations on that platform.
    [[ ! -e "$output" && ! -L "$output" ]] || fail "Output already exists: $output"
    ln -- "$work_dir/transfers.csv" "$output"
}

printf 'Saved %s rows to %s (one page, offset %s, limit %s, API total %s).\n' "$row_count" "$output" "$offset" "$limit" "$total"
printf 'Query: %s, %s, %s, UTC %s through %s.\n' "$base" "$chain" "$flow" "$start" "$end"
