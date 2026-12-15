# Receipt Minute

A receipt shows **$10.00**. Does it clear a $10 minimum? Receipt Minute checks what reached a Solana owner, finds the latest CoinGecko price at or before the block and compares the unrounded value with the minimum.

[Trace a split credit](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#flow-7) · [How sixteen zeros add up to four cents](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/rollup.html) · [Test the $10 rule in 120 more blocks](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/followup.html) · [Explore the original study](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#original) · [Open a receipt](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/usdc-credit.html) · [Watch the walkthrough](https://qhuynguyen0812-cyber.github.io/receipt-minute/output/playwright/receipt-minute.mp4)

## Nine credits showed $10.00. Only one reached $10.

[Inspect all nine calculations](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#nine). Of 2,608 positive USDC changes in the 120-block follow-up, nine credits to seven owners fell in the interval **[$9.995, $10.005)**. All nine met a **10 USDC** minimum. At the last [CoinGecko](https://www.coingecko.com/en/coins/usd-coin) price before each block, only one met a **10 USD** minimum.

[Compare 06](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#case-6) with [08](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#case-8). Both round half up to $10.00. Credit 06 was 10 USDC worth $9.997096276368869. Credit 08 was 10.00732 USDC worth $10.004295601487642891608. Each selection shows the actual operands, price age, explorer link and owner-key check.

[View the chart](demo/nine.png) · [Open the vector figure](demo/nine.svg) · [Download the nine rows](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/nine.csv)

**How close was 06?** Expand the line under the receipt. At its recorded price, 10.002904 USDC falls just short and 10.002905 USDC qualifies. The observed credit was 10 USDC. The two calculated amounts differ by a single base unit. Use **Copy link** to send a reviewer straight to that credit.

For each observation, divide 10,000,000 by the recorded USD price per USDC and round up to a whole unit, keeping exact integers unchanged. Subtract that cutoff from the actual credit in millionths of a USDC to get the signed margin. The eight shortfalls range from **0.002905 to 0.003256 USDC**. Credit 08 exceeded its cutoff by **0.004296 USDC**. The margin depends on the chosen reference price.

Run `python build_demo.py` to rebuild the HTML, CSV and SVG offline, then `python -m unittest test_ten test_margin` to cross-check with decimal arithmetic. The preview PNG is a 1200 × 630 browser capture of the SVG at 1×. Keep decimal columns as text when opening the CSV in a spreadsheet. Each row links to its Solana transaction. The image omits all addresses and signatures.

This is a closer look at the same 120 blocks, including the two credits missed by the owner search below. A credit means a net increase for one owner in one transaction. It can be an internal movement. This descriptive slice cannot estimate error rates for other periods.

## What if you add the displayed cents?

**Try the [four-cent example](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/rollup.html#357-16).** Use **Save chart (PNG)** for the running difference through the selected credit. **Copy summary** includes both totals, the sample dates, price source and a link that reopens the same step. The page draws the chart locally and does not publish it. If you have Playwright for Python and Chromium, run `python check_chart.py` to check five downloadable charts offline. For a report, keep the sample description with the figure. The address may have other transactions outside these blocks.

[Replay sixteen zeros](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/rollup.html#357-2). Advance from credit 2 to credit 3. Each shows $0.00, yet the running subtotal now rounds to $0.01. At credit 16 the exact sum is $0.03738903044285775898. Adding the displayed cents still gives zero.

In the **same 120 blocks**, 212 of 962 USDC owner addresses had more than one positive change. For each owner, we compared adding the displayed amounts with keeping exact dollar values until the subtotal. **74 of the 212** subtotals differed. The 42 increases totaled 74¢ and the 32 decreases totaled 53¢. Checking just the net change of +21¢ hides $1.27 of absolute differences. The other 750 addresses each have a single credit, so the methods agree by construction.

| Selected owner | Credits | Add shown cents | Round subtotal | Difference |
| --- | ---: | ---: | ---: | ---: |
| [357](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/rollup.html#357-16) | 16 | $0.00 | $0.04 | +4¢ |
| [911](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/rollup.html#911-206) | 206 | $16.22 | $16.46 | +24¢ |
| [716](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/rollup.html#716-168) | 168 | $11.11 | $10.98 | −13¢ |

This is an exploratory analysis of sampled positive changes. It cannot measure balances, income or losses. Each row is one owner’s increase in one successful transaction. We multiply integer micro-USDC by the recorded CoinGecko USD price at or before the block, divide by one million and round half up only at the chosen stage. The viewer shows all repeated owners in saved order within each block. Follow a step to Solana Explorer or find its signature and owner in [the recorded inputs](demo/replication.json).

Run `python rollup.py` and `python -m unittest test_rollup` after installing the [requirements](requirements.txt). The build runs offline. It rejects a price older than five minutes, checks the original sampling plan and emits [all owner totals](demo/rollup.csv) plus a self-contained viewer. Owner numbers start at 1 in lexicographic address order.

To check the sixteen credits against Solana, run `python rollup.py --verify-example`. This optional read-only check requests four finalized blocks and compares each entire block summary with the saved data. On 15 Dec 2026 the four blocks matched. Slots 481174000, 481211000, 481214000 and 481230000 contained 3, 7, 5 and 1 of these credits respectively. The check does not refetch historical CoinGecko prices.

## Which side of the transaction counts?

[Follow 07](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#flow-7) and [compare 08](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#flow-8). What if a receipt used the full decrease in a token account as the amount received? In seven of these nine transactions the numbers coincide. In two they differ. **In 07 alone that shortcut changes the $10 decision**, even before rounding.

| Case | Decrease (USDC) | Selected owner gained | Another account gained | $10 using decrease | $10 using owner gain |
| --- | ---: | ---: | ---: | --- | --- |
| 07 | 10.045000 | 10.000000 | 0.045000 | Met | Below |
| 08 | 10.017337 | 10.007320 | 0.010017 | Met | Met |

In 07 the owner is absent from the transaction keys. Account #5 is present. Its raw balance goes from 32,716,755,325 to 32,726,755,325. Divide the change by one million, then multiply by the recorded CoinGecko price of $0.9996957996727317. That gives $9.996957996727317. The full decrease would imply $10.0419443077125899265. The balance changes do not establish who paid whom or why.

After installing the dependencies, run `python reconcile.py` offline with the [nine balance excerpts](demo/balances.json), or `python reconcile.py --verify` to check all nine against Solana. The latter checks mainnet genesis, then calls `getTransaction` at finalized commitment for each signature, including the version 1 transaction in 08. It compares the slot, time, outcome, account indices, mint, program, ownership, raw balances and owner key membership with the saved evidence. It uses the same historical CoinGecko observations throughout. A missing transaction or a rate limit prevents live confirmation.

These nine cases have paired USDC accounts, unchanged authorities and one negative balance change each. The short check rejects different structures. Use the full receipt processor for the general case. The excerpts retain transaction indices and a flag for the selected owner. Offline arithmetic alone cannot authenticate the chain data.

## What disappears under a stricter freshness rule?

[Compare 3, 4 and 5 minutes](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/followup.html#missed-10-3). A reviewer looking only at credits missed by an owner search might see zero differences at three minutes. That setting also defers 265 of 683 credits, including both borderline receipts. Switch to [all credits](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/followup.html#all-10-3). Three differences still appear among the 1,615 credits checked at three minutes.

| Maximum quote age | Missed credits checked | Deferred | Different $10 decisions |
| --- | ---: | ---: | ---: |
| 3 minutes | 418 | 265 | 0 |
| 4 minutes | 533 | 150 | 1 |
| 5 minutes | 683 | 0 | 2 |

Select **Save chart (PNG)** for a figure with the sample, comparison, price source and reproduction link. **Copy evidence link** preserves the same cohort, minimum and price cutoff for a second reviewer. The figure omits addresses and transaction IDs. Both features run in the browser using the frozen observations. The five-minute window is the primary test.

## Does rounding still change the decision with fresh prices?

**Yes, in two more transactions.** In the original 96 blocks both affected credits went to one owner and both prices were over 50 minutes old. We tested the same $10 rule on 120 later blocks with a five-minute price limit. Two different owners received 10 USDC each. Both credits display as $10.00. One goes to a different owner from the original pair.

| Finalized slot | Owner relative to first pair | Quote age | USD per USDC | Value before rounding | Evidence |
| --- | --- | ---: | ---: | ---: | --- |
| [481,198,000](https://explorer.solana.com/tx/2HqddRuQif3PKpnXnxAE9ixQ21xdaHZZN525iWuNzAgA2Jn61gMZpLmoo1oqu1STUfLpAoP15bufK5zdW8xHedGf) | Different | 4m 10s | 0.9997096276368869 | 9.997096276368869 | [Row](demo/replication.json#L8717-L8720) |
| [481,209,000](https://explorer.solana.com/tx/3mdUx8e8FiNNMBiQeqt7rUSXTr4Y7fiNjwtJtPBbX6vcghjStfoF3rbLwQ89nBdXhdAXfjdkF3p2mGEvzBhjxqEV) | Same | 3m 32s | 0.9996957996727317 | 9.996957996727317 | [Row](demo/replication.json#L10143-L10146) |

A search limited to transaction account keys would miss 683 of 2,608 positive USDC changes, including these two. We counted each owner once per successful transaction across all their token accounts. **Compare the full value first, then round for display.** A minimum stated in USDC can be checked directly in token units.

| Which credits clear $10? | Reviewed | Comparing displayed cents | Comparing full values | Owners affected |
| --- | ---: | ---: | ---: | ---: |
| Missed by the owner search | 683 | 101 | 99 | 2 |
| Same subset without the original owner | 679 | 97 | 96 | 1 |
| All owner credits | 2,608 | 780 | 772 | 6 |

<details>
<summary>Reproduce the 120-block follow-up and check the $1 and $100 results</summary>

[Slot plan](demo/replication-plan.json) · [Block summaries and prices](demo/replication.json) · [CoinGecko market data](https://www.coingecko.com/en/api)

We fixed the slots locally before retrieving the blocks. We took every 1,000th slot between 481,140,000 and 481,259,000, from 13 Dec 20:21:47 to 14 Dec 03:27:31 UTC, 2026. All 120 were available. Of 43,560 transactions, 29,191 succeeded. Quotes were 1 to 297 seconds old, so the age rule deferred no credits. At a $1 minimum, rounding first kept 131 of the 683 missed credits versus 129 at full precision. At $100 both methods kept 50.

[Check what happens with fresher prices](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/followup.html#missed-10-4). At four minutes, one difference remains and 150 of 683 credits are deferred. At three minutes there are no differences among the 418 checked, with 265 deferred. A stricter time limit changes which credits you can review. The two shorter limits are exploratory.

Open `demo/followup.html` offline or share the link for a specific view. Run `python followup.py` to regenerate the 27 comparisons after installing the dependencies.

Install the dependencies with `python -m pip install -r requirements.txt`, then run `python replication.py` offline. It uses exact fractions for half-up rounding. Run `python -m unittest test_replication` for an independent decimal calculation. To check the ledger, `python replication.py --verify-blocks` retrieves all 120 finalized blocks. It uses saved prices because CoinGecko’s one-day chart rolls forward. The JSON gives the request URL, capture time and the observation used for every block.

The observations are reference prices. A credit can represent a pool or an internal transfer. The results describe this window and cannot establish a network-wide error rate or identify earned income.

</details>

## Original 96 blocks and the effect of quote age

A payment reviewer sees two receipts for 10 USDC. Both display as $10.00. **Both fall below a $10 threshold** when the reviewer multiplies by the saved CoinGecko price and compares before rounding.

Across 96 sampled Solana blocks, 423 of 1,941 owner credits had no owner address in the transaction account keys. Of those 423, rounding first selected 42 credits. Comparing at full precision selected 40. The two extra credits went to **one owner**. Exclude all three credits to that owner and both methods select the same 39 of 420. These examples show how a decision can flip. They do not establish how often it happens across Solana.

| Finalized slot | Quote age | USD per USDC | USD for 10 USDC | Saved row |
| --- | ---: | ---: | ---: | --- |
| [480,175,000](https://explorer.solana.com/tx/5FHW16m269WKTfsjtcF57pBm2vEDAAQYfLsUEoJ3U6oiUTExPtrYgpbJz5XiTHsdiQer39Rp3UGZwPHqHJURhHXV) | 50m 34s | 0.9997484868574835 | 9.997484868574835 | [Credit](demo/prior.json#L3027-L3030) |
| [480,125,000](https://explorer.solana.com/tx/2DgW92koTEoYDNSEbhnc5Zxvukoz6r9n6cXu5zQo2wbScFGY2B8XtimDWMNPexLEXmstTbg2wrAAQnPYFzEW4XPe) | 51m 57s | 0.9996739544925678 | 9.996739544925678 | [Credit](demo/prior.json#L1741-L1744) |

**What changes if we require a fresh price?** A five-minute limit defers 91 credits, including the two above. All 91 came from the [11 Dec sample](demo/prior.json), where only 8 of 99 still qualify for pricing. Every missed credit in the three later samples has a price within five minutes. The ten fewer full-precision matches reflect a different population. The underlying credits remain in the ledger.

<details>
<summary>Compare eight price-age limits and reproduce the counts offline</summary>

| Max age in minutes | Eligible | Deferred | At least $10 after rounding | At least $10 before rounding |
| ---: | ---: | ---: | ---: | ---: |
| 5 | 332 | 91 | 30 | 30 |
| 15 | 347 | 76 | 32 | 32 |
| 30 | 371 | 52 | 35 | 35 |
| 45 | 391 | 32 | 40 | 40 |
| 50 | 398 | 25 | 40 | 40 |
| 51 | 408 | 15 | 41 | 40 |
| 52 | 414 | 9 | 42 | 40 |
| 75 | 423 | 0 | 42 | 40 |

At 50 minutes the counts agree. At 51 minutes one extra credit enters the rounded column. At 52 minutes both do. These limits illustrate where the two saved observations enter the sample. They are exploratory choices, not a recommendation for pricing live receipts.

Run `python freshness.py` in the repository root with Python 3.10 or later. The [independent audit](freshness.py) uses only the standard library and four saved samples. It compares exact fractions against 10 and 9.995 (the half-up boundary for $10.00), includes quotes exactly at the age limit and prints the transaction signatures. Prices are historical references and may differ from execution prices.

</details>

For the interactive comparison, open [the study](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/) or download [the self-contained HTML file](demo/cutoffs.html) and open it locally. To rebuild it, install the requirements and run `python cutoffs.py`. Compare six minimums for all owners or just the missed subset. This exploratory analysis keeps the original three windows and the separate follow-up below intact.

## Does the $1 rule hold on another day?

[Change the cutoff and remove the largest owners](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#concentration) · [Sampling plan](demo/holdout-plan.json) · [Data](demo/holdout.json)

On 13 Dec we fixed 24 more slots before inspecting their contents. Would fewer than one sixth of the missed credits still cover over 99% of missed value at a $1 minimum? Across 6,832 transactions we found 405 owner increases. Of the 88 absent from an owner-key lookup, **7 covered 99.89%** of the missed value. Just one of those seven was worth $7,457.94.

| Owners removed by total missed value | Credits at $1 or more | Share kept | Value outside review |
| --- | ---: | ---: | ---: |
| None | 7 of 88 | 99.89% | $9.08 |
| Largest | 6 of 87 | 98.60% | $9.08 |
| Largest three | 4 of 85 | 88.05% | $9.08 |

The same $9.08 matters more in a smaller pool. Report the dollars outside review along with the percentage. At $100, removing the three largest owners leaves all $76.03 of the remaining value outside review. These fixed intervals describe this sample only. The original 72 blocks below stay separate.

Run `python holdout.py` offline to reproduce both cutoffs. Use `python holdout.py --verify-blocks` to compare all 24 blocks with finalized Solana data, or `--verify-chain` to also compare CoinGecko's observations. Later market data may differ in granularity. A second public RPC (PublicNode) matched all 24 recorded block summaries when checked on 13 Dec.

## Does the finding repeat?

[Compare the three samples](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/repeat.html) · [First sample](demo/sample.json) · [Later sample](demo/second.json) · [Prior day](demo/prior.json)

**How can a reviewer prioritize 335 exceptions?** In 72 sampled Solana blocks, we counted 1,536 increases in USDC, one per owner per transaction. In 335 cases the owner did not appear in the transaction account keys. The 48 missed credits worth at least $1 account for over 99.6% of the missed value in each sample. Keep all entries for reconciliation. A balance increase can include a protocol or internal transfer.

![Three samples and the fraction of missed USDC value that a one-dollar review threshold keeps](output/playwright/comparison.png)

| Sample, Dec 2026 UTC | Missed / all credits | Missed / all at least $1 | Missed value kept at $1 |
| --- | ---: | ---: | ---: |
| 12 Dec 04:43–11:33 | 90 / 380 | 12 / 134 | $2,545.27 of $2,554.98 (99.62%) |
| 12 Dec 14:32–21:23 | 146 / 667 | 20 / 275 | $3,972.82 of $3,986.44 (99.66%) |
| 11 Dec 04:35–11:26 | 99 / 489 | 16 / 241 | $4,285.15 of $4,296.09 (99.75%) |

**What would a shorter queue cost?** Select [at least $1](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/repeat.html#dollar), then [at least $100](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/repeat.html#hundred). The queue shrinks from 48 to 18 credits, but the value left outside rises from $34.27 to $774.81. These figures sum unrounded values across all three samples. The money still arrived. Use **Copy finding and link** to share the selected filter, coverage and source. Nothing is posted automatically.

**Trace one example.** [Follow the largest credit lost from the queue at $100](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/#case). At slot 480,690,000, token account #2 rose from 24.512755 to 122.552755 USDC. Its owner is missing from all six transaction keys. CoinGecko’s observation 71 seconds earlier puts the 98.04 USDC increase at about $98.03. The [transaction excerpt](demo/case.json) keeps the keys, signatures and token balances used by the offline check. It omits instructions and logs. Compare it with the [finalized transaction](https://explorer.solana.com/tx/4vyzFBVcw9LSztCS8JGrS5rmTMVtGEqyzMxcyhcGAApaxE8G24CHQKF4LGYRc9zyH4QXhuyFoqemYZQUJ3MX2qHV) for independent verification.

**Try to disprove it.** Open the comparison and expand the checks below the charts.

- Remove the largest missed credit from each sample before calculating the shares. The remaining shares are 99.50%, 99.54% and 99.14%.
- [Exclude two recurring owners](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/repeat.html#omit). We selected them by the highest omission counts in the first sample. That removes 41, 76 and 53 misses, leaving 99.71%, 99.70% and 99.77% of the original missed value.
- Replace the recorded CoinGecko price with $1 per USDC. Five decisions change across the $1 and $100 thresholds, all for owners present in the keys. The comparison links to all five records.

The two follow-ups each used 24 slots selected before reading that sample, spaced 5,000 apart. All were available. We checked slots 480,640,000–480,755,000 first (12,317 transactions, 7,630 successful, 894 with USDC records). Next we checked the previous day at a similar UTC hour to the first sample, slots 480,070,000–480,185,000 (8,424 transactions, 5,948 successful, 532 with USDC records). The previous day has coarser prices, up to 3,500 seconds old compared with 299 and 296 seconds for the 12 Dec samples. Some owners recur across samples. These results describe two dates, and the timestamps refer to market observations and can differ from execution prices.

## What a wallet lookup misses

**Would you count a 100 USDC credit toward a $100 minimum?** [Open block 22 at the cutoff](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/study.html#view-hundred-slot-480580000). Expand **Inspect all 24 blocks** if needed. The blue row shows $99.988862 at the recorded CoinGecko price. Choose **Compare at $1 per USDC** and the same credit enters the total. Select **Evidence** for the owner and Solana transaction. Share **Link to this block** to reproduce a specific comparison.

[Explore the 24-block study](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/study.html) · [Download the evidence](demo/sample.json)

In 24 sampled finalized Solana blocks, searching transaction account keys alone would miss **90 of 380 positive owner-level USDC changes**. The miss rate in this sample falls from **23.7% to 9.0% (12 of 134)** when we count only credits worth at least $1. Small credits explain 78 of the 90 omissions. Across all sizes, omitted credits represent 10.3% of the USD reference value. One 13,200 USDC credit accounts for over half of all sampled value. Excluding it raises the missing share of value to 22.2%. Try **≥ $100** and **≥ $100 at par** to see why a 100 USDC credit crossed only one of these thresholds.

The sample takes one block every 5,000 slots from 480,475,000 through 480,590,000 on 12 December 2026. It includes 7,046 transactions. Of 5,173 successful ones, 548 had USDC balance metadata. We summed the change across each owner's accounts per transaction, retained strictly positive changes, and compared the owner with all resolved account keys. The 380 credits involve 198 distinct owners. They can include programs, pools and repeated owners. This short, systematic sample cannot establish a chain-wide error rate or a count of people paid.

We verified the mint against [CoinGecko](https://www.coingecko.com/en/coins/usd-coin) and applied the latest USD observation at or before each block, with no interpolation. Maximum age in this sample was 299 seconds. All filters run on unrounded decimal amounts. The saved file includes block hashes, source URLs, observations, signature, owner, raw USDC change and the result of the account lookup. It omits unrelated balances.

Run these commands with Python 3.10+ from the repository root. The first command installs the same dependency as the receipt CLI.

```sh
python -m pip install -r requirements.txt
python study.py --window all
python build_study.py
python repeat.py
python build_demo.py
python followup.py
python -m unittest discover -v
```

Open `demo/study.html` and choose **Inspect all 24 blocks**. Select a bar to check the count and follow a missed credit to its Solana transaction. The filters and counts work offline. Share the address bar link to reproduce a filter, for example [credits worth at least $1](https://qhuynguyen0812-cyber.github.io/receipt-minute/demo/study.html#view-dollar).

Omissions occurred in **22 of 24 blocks**. Leaving out one block at a time puts the overall miss rate between **22.95% and 24.65%**. This checks sensitivity to a single block within this sample. It gives no statistical confidence interval for other periods.

Open `demo/repeat.html` to compare all three windows offline. The two optional checks below read public endpoints. Use `first`, `second`, `prior` or `all` for the window. The older `both` flag still selects the two December 12 samples. Allow a few minutes per run.

- `python study.py --window all --verify-blocks` checks the mainnet genesis, all 72 finalized blocks, the owner balances and key membership. It does not verify the stored prices.
- `python study.py --window all --verify-chain` also checks the mint mapping, CoinGecko observations and timestamps. [Historical intervals and values can change](https://docs.coingecko.com/reference/coins-id-market-chart-range). A different price or timestamp stops this strict check. Neither command overwrites the captured evidence.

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

This project was built with AI assistance for the December 2026 Long Tail Analytics, Data & Media track. Both the receipt processor and the HTML evidence viewer were created during the event. The video covers the four receipt reports. The follow-up study above uses additional mainnet evidence.
