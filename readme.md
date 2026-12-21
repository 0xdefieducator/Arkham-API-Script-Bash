# arkham transfer export and outflow analysis

export one page of arkham intel transfers to csv, then summarize outgoing rows by hour and token. the [original bash script](arkham_api_script.sh) uses manually edited filters and requires bash 4 or newer.

## run the offline example

the included [csv](examples/synthetic_transfers.csv) uses invented transactions and labels. it includes an internal transfer and a missing usd value so you can see how those records are handled.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python analyze_outflows.py examples/synthetic_transfers.csv \
  --entity demo-exchange --chart demo-outflows.png
```

the command writes a png and prints a usd breakdown by token. it excludes transfers between wallets with the same entity id. rows with no destination label may still include internal transfers. missing usd values are skipped. results describe the rows in the csv, so an incomplete export can undercount the exchange's activity.

## export a live sample

install `curl` and `jq`, then set `ARKHAM_API_KEY` in your shell with a key from your [arkham api account](https://arkm.com/api). keep the key out of files and git.

```sh
mkdir -p output
./export_transfers.sh --base bybit --flow out --chain ethereum \
  --start 2025-02-21T12:00:00Z --end 2025-02-21T13:00:00Z \
  --limit 100 --output output/bybit-transfers.csv
python analyze_outflows.py output/bybit-transfers.csv \
  --entity bybit --chart output/bybit-outflows.png
```

this is one page for one evm chain, such as ethereum, sorted by time. a date without a time means midnight utc at the start of that date. arkham bills the transfers endpoint per returned row. the script prints the query window, returned row count, and api total when supplied. to inspect a later page, keep the query window fixed and pass `--offset` equal to the number of rows already retrieved. use a fresh output filename. full-window totals require complete coverage.

for a real before/after analysis, use complete time buckets from the [arkham histogram endpoint](https://arkm.com/api/docs/use-cases/traders/inflow-outflow-monitoring) or a data source you have permission to share. check the [arkham api terms](https://arkm.com/api-terms-of-service) before publishing an export.
