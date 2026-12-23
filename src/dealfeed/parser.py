"""Extract product link, marketplace, ASIN and prices from a free-text deal message.

Everything here is a pure function of the message text: no network, no clock.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

URL_RE = re.compile(r"https?://[^\s<>()\[\]\"']+")
TRAILING_PUNCTUATION = ".,;:!?"

SHORT_LINK_HOSTS = {"amzn.to", "amzn.eu", "bit.ly", "ebay.us"}

# Amazon product pages carry the ASIN after /dp/ or /gp/product/.
ASIN_RE = re.compile(r"/(?:dp|gp/product)/([A-Z0-9]{10})(?=[/?]|$)")
EBAY_ITEM_RE = re.compile(r"/itm/(?:[^/]+/)?(\d{9,14})(?=[/?]|$)")

CURRENCIES = {"€": "EUR", "$": "USD", "£": "GBP"}
NUMBER = r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
PRICE_RE = re.compile(
    rf"(?P<before>[€$£])\s?(?P<a>{NUMBER})(?![\d.,]*\d)"
    rf"|(?<![\d.,])(?P<b>{NUMBER})\s?(?P<after>[€$£])"
)

PRICE_ERROR_WORDS = ("price error", "errore di prezzo", "errore prezzo")


@dataclass(frozen=True)
class Price:
    amount: Decimal
    currency: str


@dataclass(frozen=True)
class Deal:
    url: str
    marketplace: str  # "amazon", "ebay" or "other"
    region: str | None  # "it", "de", "co.uk", ... for Amazon and eBay
    item_id: str | None  # ASIN for Amazon, item number for eBay
    price: Decimal | None
    list_price: Decimal | None
    currency: str | None
    discount_pct: Decimal | None
    is_price_error: bool

    @property
    def key(self) -> str:
        """Identity used for deduplication: the product when known, else the link."""
        if self.item_id:
            return f"{self.marketplace}:{self.region}:{self.item_id}"
        return self.url


class Skipped(Exception):
    """The message cannot become a Deal. The text of the exception says why."""


def find_urls(text: str) -> list[str]:
    return [url.rstrip(TRAILING_PUNCTUATION) for url in URL_RE.findall(text)]


def is_short_link(url: str) -> bool:
    return (urlsplit(url).hostname or "").lower() in SHORT_LINK_HOSTS


def parse_amount(raw: str) -> Decimal:
    """Convert '1.299,00', '1,299.00', '19,99' or '1.299' to a Decimal.

    The last separator is the decimal point only when one or two digits follow
    it. Any other separator groups thousands.
    """
    last = max(raw.rfind("."), raw.rfind(","))
    if last != -1 and len(raw) - last - 1 <= 2:
        whole, cents = raw[:last], raw[last + 1 :]
    else:
        whole, cents = raw, ""
    whole = whole.replace(".", "").replace(",", "")
    try:
        return Decimal(f"{whole}.{cents}" if cents else whole)
    except InvalidOperation as error:
        raise ValueError(f"not a number: {raw!r}") from error


def find_prices(text: str) -> list[Price]:
    """Every amount written next to a currency symbol, in order of appearance."""
    prices = []
    for match in PRICE_RE.finditer(text):
        symbol = match["before"] or match["after"]
        raw = match["a"] or match["b"]
        prices.append(Price(parse_amount(raw), CURRENCIES[symbol]))
    return prices


def classify_url(url: str) -> tuple[str, str | None, str | None]:
    """Return (marketplace, region, item_id) for a product link."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    if host.startswith("amazon."):
        asin = ASIN_RE.search(parts.path)
        return "amazon", host.removeprefix("amazon."), asin[1] if asin else None
    if host.startswith("ebay."):
        item = EBAY_ITEM_RE.search(parts.path)
        return "ebay", host.removeprefix("ebay."), item[1] if item else None
    return "other", None, None


def canonical_url(url: str, marketplace: str, region: str | None, item_id: str | None) -> str:
    """Product link without tracking or affiliate parameters."""
    if marketplace == "amazon" and item_id:
        return f"https://www.amazon.{region}/dp/{item_id}"
    if marketplace == "ebay" and item_id:
        return f"https://www.ebay.{region}/itm/{item_id}"
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}{parts.path}"


def parse_message(text: str) -> Deal:
    """Build a Deal from a message, or raise Skipped with the reason."""
    urls = find_urls(text)
    if not urls:
        raise Skipped("no link")
    url = urls[0]
    if is_short_link(url):
        raise Skipped("short link not resolved")

    marketplace, region, item_id = classify_url(url)

    # The link is removed before looking for prices, so digits inside it never count.
    prices = find_prices(URL_RE.sub(" ", text))
    currencies = {price.currency for price in prices}
    if len(currencies) > 1:
        raise Skipped("prices in more than one currency")

    amounts = sorted(price.amount for price in prices)
    price = amounts[0] if amounts else None
    # With two or more prices the highest is read as the original price.
    list_price = amounts[-1] if len(amounts) > 1 and amounts[-1] > amounts[0] else None
    discount_pct = None
    if price is not None and list_price:
        discount_pct = ((list_price - price) / list_price * 100).quantize(Decimal("0.1"))

    lowered = text.lower()
    return Deal(
        url=canonical_url(url, marketplace, region, item_id),
        marketplace=marketplace,
        region=region,
        item_id=item_id,
        price=price,
        list_price=list_price,
        currency=currencies.pop() if currencies else None,
        discount_pct=discount_pct,
        is_price_error=any(word in lowered for word in PRICE_ERROR_WORDS),
    )
