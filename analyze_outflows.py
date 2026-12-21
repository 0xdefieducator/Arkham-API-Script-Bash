"""Summarize outgoing transfer rows in a CSV from export_transfers.sh."""

import argparse
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--entity", required=True, help="Arkham entity ID in the CSV")
    parser.add_argument("--chart", required=True, type=Path, help="Path for a new PNG")
    args = parser.parse_args()

    transfers = pd.read_csv(
        args.csv, dtype={"fromEntityId": "string", "toEntityId": "string"}
    )
    required = {"blockTimestamp", "fromEntityId", "toEntityId", "tokenSymbol", "historicalUSD"}
    missing = required.difference(transfers.columns)
    if missing:
        parser.error("Missing CSV columns: " + ", ".join(sorted(missing)))

    entity = args.entity.strip().lower()
    if not entity:
        parser.error("--entity must be an entity ID from the CSV.")
    sender = transfers["fromEntityId"].str.strip().str.lower().fillna("")
    recipient = transfers["toEntityId"].str.strip().str.lower().fillna("")
    internal = sender.eq(entity) & recipient.eq(entity)
    outgoing = transfers.loc[sender.eq(entity) & ~internal].copy()
    outgoing["blockTimestamp"] = pd.to_datetime(
        outgoing["blockTimestamp"], utc=True, errors="coerce"
    )
    outgoing["historicalUSD"] = pd.to_numeric(outgoing["historicalUSD"], errors="coerce")
    usable = outgoing.dropna(subset=["blockTimestamp", "historicalUSD"])
    if usable.empty:
        parser.error("No outgoing rows with a valid timestamp and USD value.")

    hourly = usable.groupby(usable["blockTimestamp"].dt.floor("h"))["historicalUSD"].sum()
    by_token = (
        usable.groupby(usable["tokenSymbol"].fillna("Unknown"))["historicalUSD"]
        .sum()
        .sort_values(ascending=False)
    )
    print(f"{len(usable)} outgoing rows charted. Excluded {internal.sum()} known internal rows.")
    print(f"Skipped {len(outgoing) - len(usable)} outgoing rows with missing time or USD value.")
    print(f"Unlabeled destinations in chart: {recipient.loc[usable.index].eq('').sum()}.")
    print(by_token.map(lambda value: f"${value:,.2f}").to_string())

    figure, axis = plt.subplots(figsize=(9, 4), layout="constrained")
    axis.bar(hourly.index, hourly, width=0.03)
    axis.set(title=f"{args.entity} · outgoing transfer rows", xlabel="Hour (UTC)", ylabel="Historical USD")
    figure.autofmt_xdate()
    with args.chart.open("xb") as output:
        figure.savefig(output, format="png", dpi=150)
    plt.close(figure)


if __name__ == "__main__":
    main()
