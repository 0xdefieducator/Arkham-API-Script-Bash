# arkham transfer export

i wrote this to pull arkham transfers into a csv so i could look at exchange flows in qstudio.

[arkham_api_script.sh](arkham_api_script.sh) is the original script, with the filters set in the file. [export_transfers.sh](export_transfers.sh) takes the exchange, dates, and output path on the command line. each run exports one page.

for api access and docs, see [arkham](https://arkm.com/api). they allow a free trial for an individual api.

# requirements
pandas>=2.2,<4
matplotlib>=3.8,<4
