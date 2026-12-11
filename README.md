# Receipt Minute

When someone sends a transaction signature as proof of payment, how much of the named asset actually reached the owner, and what was it worth at the time? Receipt Minute answers both questions from public records. A reviewer can follow each number back to an account balance or a timestamped market observation.

[Open the four sample reports](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/) · [Watch the narrated walkthrough](https://qhuynguyen0812-cyber.github.io/receipt-minute/output/playwright/receipt-minute.mp4)

## Four reports from three transactions

| Sample | What the records show |
| --- | --- |
| [JUP credit](examples/jup-credit.json) | The owner gained 123.151705 JUP. CoinGecko’s latest observation timestamped before the receipt valued it at $25.1960. The pool traded at prices equivalent to $25.2558–$25.5517 for that amount during the receipt minute. |
| [JUP zero change](examples/jup-flat.json) | The owner signed and paid a network fee. Its recorded JUP balance began and ended at zero. The JUP valuation requires no price request. |
| [USDC credit](examples/usdc-credit.json) | The owner is absent from the transaction account list. Token-account metadata still identifies a 0.427500 USDC credit. USDC is the quote asset of the selected SOL/USDC pool. |
| [Missing reference price](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/missing-reference.html) | In that same USDC transaction, a different owner’s pool balance also gained 976,870.761923 DEADFRESH. CoinGecko’s contract lookup returned HTTP 404. Prices in the DEADFRESH / SOL pool valued the change between $59.42 and $85.41 across the minute. The exact USD value at receipt remains unknown. |

These public transactions illustrate balance changes. A transfer’s business purpose and the beneficiary’s income require separate evidence.

![JUP credit with independent pricing sources](output/playwright/jup-credit.png)
![JUP transaction with zero net balance change](output/playwright/jup-flat.png)
![USDC credit to an owner absent from the transaction account list](output/playwright/usdc-credit.png)

## Run it

Use Python 3.10 or newer. To reproduce a report offline, run this from the repository root. This step uses the Python standard library.

```sh
python build_demo.py --input examples/usdc-credit.json --output my-report
```

Open `my-report/index.html`. The owner gained 0.427500 USDC. Follow **Evidence JSON** to inspect the before and after amounts, fee payer and market sources. The HTML and its evidence file can be shared together.

To look up another transaction from mainnet, install the one dependency and pass a signature, owner address and mint. All three are public. Network calls are read-only.

```sh
python -m pip install -r requirements.txt
python receipt_minute.py 3xkEt5AvibAwxJuog6W11s1322yjNrCazppvGi4kDw5Uk4WXPkXQDoYH8hJM9UYjX1E2nHRQsozRrwn27jWJKSXz CcXcW9Ad7DpvcWjv7iDz6RUUdmBSP8dXZS9EbQktQzXq JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN --pool C8Gr6AUuq9hEdSYJzoEpNcdjpojPZwqG5MtQbeouNNwg --json receipt.json
python build_demo.py --input receipt.json --output my-report
```

Open `my-report/index.html`. Use `SOL` in place of the mint for a native SOL balance. This includes changes from fees, rent and account closure. Omitting `--pool` selects the highest 24-hour-volume eligible pool in the returned directory page paired with SOL, USDC or USDT. Pinning a pool makes the choice reproducible as liquidity moves. The selected venue is visible in the evidence.

To run the regression checks and rebuild the four sample reports offline:

```sh
python -m unittest -v test_receipts
python build_demo.py
```

Open `demo/index.html`. The public endpoints require no credentials. [.env.example](.env.example) documents the default configuration.

## How CoinGecko API is used

The CLI resolves a Solana mint through CoinGecko’s contract lookup and verifies the returned Solana mapping. It queries the historical USD market chart, discards observations later than the transaction and reports the age of the most recent remaining price. Native SOL uses the Solana coin ID. A reference older than 75 minutes is marked unavailable.

GeckoTerminal supplies a second observation. The CLI verifies the pool’s two mints, requests the OHLCV series by the exact asset mint, checks the returned asset and counterasset, then accepts only a closed, traded candle in the transaction’s UTC minute. A minute-wide low/high can include subsequent trades. It describes one venue and does not establish the exact execution price of a transfer. Debits reverse the order of signed value bounds.

The two data sources fail independently. A missing candle, missing market history or rate limit leaves an explicit gap in the report. Public API coverage and retention can change. The examples preserve the values and source URLs observed at lookup time. [CoinGecko market data](https://www.coingecko.com/en/api) · [GeckoTerminal on-chain market data](https://www.geckoterminal.com/)

## How Solana is used

The CLI checks successful finalized signature status, reads the parsed mainnet transaction, and matches its slot and signature. It groups raw pre/post token balances by owner and mint across all matching accounts, including newly created or closed accounts and transfers of account authority. It accepts the SPL Token and Token-2022 program IDs. The report includes account indices, amounts, owner signing status and the transaction fee payer. Missing required owner or program metadata prevents a token attribution. Token extensions with confidential balances and receipts whose public metadata is incomplete are outside the supported cases.

## Build disclosure

This project was built with AI assistance for the December 2026 Long Tail Analytics, Data & Media track. Both the receipt processor and the HTML evidence viewer were created during the event. The screenshots and narrated walkthrough use the bundled mainnet examples.
