"""Optional output: post a parsed deal to a Discord webhook."""

import json
import urllib.request
from collections.abc import Callable

from dealfeed.parser import Deal


def discord_payload(deal: Deal) -> dict:
    """Message body for a Discord webhook. Kept separate from sending so it can be tested."""
    title = "Possible price error" if deal.is_price_error else "Deal"
    fields = [{"name": "Link", "value": deal.url, "inline": False}]
    if deal.price is not None:
        fields.append({"name": "Price", "value": f"{deal.price} {deal.currency}", "inline": True})
    if deal.discount_pct is not None:
        fields.append({"name": "Discount", "value": f"{deal.discount_pct}%", "inline": True})
    if deal.region:
        fields.append({"name": "Region", "value": deal.region, "inline": True})
    return {"embeds": [{"title": title, "fields": fields}]}


def send(
    webhook_url: str, deal: Deal, opener: Callable = urllib.request.urlopen, timeout: float = 10
) -> None:
    request = urllib.request.Request(
        webhook_url,
        data=json.dumps(discord_payload(deal)).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "deal-feed-parser"},
        method="POST",
    )
    with opener(request, timeout=timeout):
        pass
