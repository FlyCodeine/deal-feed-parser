import io
import json
from decimal import Decimal
from pathlib import Path

from dealfeed import notify
from dealfeed.__main__ import main
from dealfeed.parser import parse_message

EXAMPLE = Path(__file__).parent.parent / "examples" / "messages.jsonl"


def test_example_file_end_to_end():
    out, err = io.StringIO(), io.StringIO()

    assert main([str(EXAMPLE)], out=out, err=err) == 0

    deals = [json.loads(line) for line in out.getvalue().splitlines()]
    assert len(deals) == 7
    assert deals[0]["item_id"] == "B0EXAMPLE1"
    assert deals[0]["price"] == "59.99"  # a string: no float rounding in the output
    summary = err.getvalue()
    for expected in (
        "7  parsed",
        "1  duplicate",
        "1  skipped: no link",
        "1  skipped: short link not resolved",
        "1  skipped: prices in more than one currency",
        "1  skipped: invalid input line",
    ):
        assert expected in summary
    # Every input line is accounted for: 12 lines in, 12 outcomes out.
    assert sum(int(line.split()[0]) for line in summary.splitlines()) == 12


def test_same_product_is_reported_again_after_the_dedup_window():
    out = io.StringIO()
    main([str(EXAMPLE)], out=out, err=io.StringIO())
    headphones = [json.loads(line) for line in out.getvalue().splitlines()]
    headphones = [deal for deal in headphones if deal["item_id"] == "B0EXAMPLE1"]
    assert [deal["price"] for deal in headphones] == ["59.99", "54.99"]


def test_discord_payload_contains_price_and_discount():
    deal = parse_message("59,99€ invece di 99,99€ https://www.amazon.it/dp/B0EXAMPLE1")
    fields = {f["name"]: f["value"] for f in notify.discord_payload(deal)["embeds"][0]["fields"]}
    assert fields == {
        "Link": "https://www.amazon.it/dp/B0EXAMPLE1",
        "Price": "59.99 EUR",
        "Discount": "40.0%",
        "Region": "it",
    }


def test_send_posts_json_to_the_webhook():
    sent = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_opener(request, timeout):
        sent.append(request)
        return FakeResponse()

    deal = parse_message("9,99€ https://www.amazon.it/dp/B0EXAMPLE1")
    notify.send("https://discord.invalid/webhook", deal, opener=fake_opener)

    assert sent[0].get_method() == "POST"
    assert sent[0].full_url == "https://discord.invalid/webhook"
    body = json.loads(sent[0].data)
    assert body["embeds"][0]["fields"][1]["value"] == f"{Decimal('9.99')} EUR"
