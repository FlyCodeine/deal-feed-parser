# deal-feed-parser

Turns free-text deal messages ("Cuffie a 59,99€ invece di 99,99€ https://...") into
structured, deduplicated records, and says why a message was skipped when it
cannot be parsed.

## Problem

Deal channels post the same products over and over, in free text, with prices in
European or US format, links wrapped in tracking parameters, and plenty of
messages that are not deals at all. Before the data is useful, each message has
to become a record with a product, a price and a currency, and repeated posts of
the same product have to be recognised.

## How it works

```
messages.jsonl -> parse_message -> RecentKeys (dedup) -> deals.jsonl
                       |                                  (+ optional Discord webhook)
                       v
                 skipped, with a reason
```

- `parser.py` is pure text processing: first link, marketplace and region,
  ASIN or eBay item number, every amount next to a currency symbol. The lowest
  amount is the price, the highest (if different) the original price.
- `dedup.py` keeps the products seen in the last N minutes. It uses the timestamp
  of each message, not the system clock, so a replayed file behaves like a live feed.
- `__main__.py` reads JSON lines, writes JSON lines, and prints one count per
  outcome so every input line is accounted for.

## Quick start

Requires Python 3.11+. No runtime dependencies.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m dealfeed examples/messages.jsonl
pytest
```

Output for the example file (12 lines in):

```
{"ts": "2026-01-10T09:00:00+00:00", "url": "https://www.amazon.it/dp/B0EXAMPLE1", "marketplace": "amazon", "region": "it", "item_id": "B0EXAMPLE1", "price": "59.99", "list_price": "99.99", "currency": "EUR", "discount_pct": "40.0", "is_price_error": false}
...
    1  duplicate
    7  parsed
    1  skipped: invalid input line
    1  skipped: no link
    1  skipped: prices in more than one currency
    1  skipped: short link not resolved
```

The messages in `examples/` are made up for the tests. The product codes are not real.

To post each parsed deal to a Discord channel, copy `.env.example` to `.env`, set
`DISCORD_WEBHOOK_URL`, export it and add `--notify`.

## Technical choices

- **`Decimal`, not `float`**, for prices, and strings in the JSON output.
- **A skipped message raises `Skipped` with a reason** instead of returning `None`.
  The reasons become the counters in the summary, so a format the parser does not
  understand shows up as a number and not as silence.
- **Deduplication on the product, not on the link.** Two links to the same ASIN in
  the same country are one deal. The same ASIN in another country is a different one.
- **Canonical links.** Tracking and affiliate parameters are dropped.
- **Time is an input.** `RecentKeys` never reads the clock, which keeps the tests
  instant and deterministic.
- **Standard library only** at runtime. The webhook call uses `urllib`.

## Limits

- Only the first link of a message is used.
- Short links (`amzn.to`, `bit.ly`) are not followed, so those messages are skipped
  and counted. Many real channels use them.
- Prices need a currency symbol (€, $, £). "EUR 19,99" or "19,99 euro" are not read.
- "Lowest amount is the price" is a heuristic. A message that mentions a shipping
  cost or a coupon value will get the wrong price.
- A number like `1.299` is read as one thousand two hundred ninety-nine. That is
  right for European prices and wrong for a US price with three decimals.
- The dedup state lives in memory and is lost when the process ends.
- It reads a file or stdin. Collecting the messages is out of scope.

## Where this comes from

This is a rewrite of a private script I wrote in 2023 that relayed deals from
Telegram channels to Discord. The original mixed everything in one file and
contained things that do not belong in a public repository: account sessions,
webhook URLs, a page scraper that imitated a browser, affiliate link rewriting
and add-to-cart links. None of that is here. What is kept is the part worth
keeping, the parsing and the deduplication, written again with types and tests.

## License

MIT
