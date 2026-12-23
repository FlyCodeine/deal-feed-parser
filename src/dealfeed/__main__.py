"""Command line: python -m dealfeed messages.jsonl > deals.jsonl

Input: one JSON object per line with "text" and an ISO 8601 "ts".
Output: one JSON object per parsed deal on stdout, a summary on stderr.
"""

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import TextIO

from dealfeed import notify
from dealfeed.dedup import RecentKeys
from dealfeed.parser import Deal, Skipped, parse_message


def process(
    lines: Iterable[str], recent: RecentKeys, outcomes: Counter
) -> Iterator[tuple[datetime, Deal]]:
    """Yield the deals worth reporting and count what happened to every line."""
    for line in lines:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
            text, timestamp = message["text"], datetime.fromisoformat(message["ts"])
        except (ValueError, KeyError, TypeError):
            outcomes["skipped: invalid input line"] += 1
            continue
        try:
            deal = parse_message(text)
        except Skipped as reason:
            outcomes[f"skipped: {reason}"] += 1
            continue
        if recent.seen_recently(deal.key, timestamp):
            outcomes["duplicate"] += 1
            continue
        outcomes["parsed"] += 1
        yield timestamp, deal


def to_json(timestamp: datetime, deal: Deal) -> str:
    record = {"ts": timestamp.isoformat(), **asdict(deal)}
    # Decimals are written as strings so no precision is lost in JSON.
    return json.dumps(record, default=str, ensure_ascii=False)


def main(argv: list[str] | None = None, out: TextIO = sys.stdout, err: TextIO = sys.stderr) -> int:
    parser = argparse.ArgumentParser(prog="dealfeed", description=__doc__.splitlines()[0])
    parser.add_argument("input", help="JSONL file with messages, or - for stdin")
    parser.add_argument("--dedup-minutes", type=int, default=30, help="default: 30")
    parser.add_argument("--notify", action="store_true", help="post to DISCORD_WEBHOOK_URL")
    args = parser.parse_args(argv)

    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "")
    if args.notify and not webhook_url:
        parser.error("--notify needs the DISCORD_WEBHOOK_URL environment variable")

    outcomes: Counter = Counter()
    recent = RecentKeys(timedelta(minutes=args.dedup_minutes))
    source = sys.stdin if args.input == "-" else open(args.input, encoding="utf-8")  # noqa: SIM115
    with source:
        for timestamp, deal in process(source, recent, outcomes):
            print(to_json(timestamp, deal), file=out)
            if args.notify:
                notify.send(webhook_url, deal)

    for outcome, count in sorted(outcomes.items()):
        print(f"{count:>5}  {outcome}", file=err)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
