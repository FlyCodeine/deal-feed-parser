from decimal import Decimal

import pytest

from dealfeed.parser import (
    Price,
    Skipped,
    classify_url,
    find_prices,
    find_urls,
    parse_amount,
    parse_message,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("19,99", "19.99"),
        ("19.99", "19.99"),
        ("1.299,00", "1299.00"),
        ("1,299.00", "1299.00"),
        ("1.299", "1299"),  # three digits after the separator: thousands, not decimals
        ("1,299", "1299"),
        ("12.345.678,9", "12345678.9"),
        ("250", "250"),
    ],
)
def test_parse_amount_handles_european_and_us_formats(raw, expected):
    assert parse_amount(raw) == Decimal(expected)


def test_find_prices_reads_symbol_before_and_after():
    text = "Ora 59,99€ invece di € 99,99, spedizione $5"
    assert find_prices(text) == [
        Price(Decimal("59.99"), "EUR"),
        Price(Decimal("99.99"), "EUR"),
        Price(Decimal("5"), "USD"),
    ]


def test_numbers_without_a_currency_are_not_prices():
    assert find_prices("taglie 42-45, 2 pezzi, modello 2024") == []


def test_find_urls_drops_trailing_punctuation():
    assert find_urls("guarda https://example.com/a, poi https://example.com/b.") == [
        "https://example.com/a",
        "https://example.com/b",
    ]


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://www.amazon.it/dp/B0EXAMPLE1", ("amazon", "it", "B0EXAMPLE1")),
        ("https://amazon.co.uk/Some-Title/dp/B0EXAMPLE1/ref=x", ("amazon", "co.uk", "B0EXAMPLE1")),
        ("https://www.amazon.de/gp/product/B0EXAMPLE1?th=1", ("amazon", "de", "B0EXAMPLE1")),
        ("https://www.amazon.it/s?k=cuffie", ("amazon", "it", None)),
        ("https://www.ebay.it/itm/123456789012", ("ebay", "it", "123456789012")),
        ("https://www.ebay.de/itm/some-title/123456789012?x=1", ("ebay", "de", "123456789012")),
        ("https://shop.example.com/p/1", ("other", None, None)),
    ],
)
def test_classify_url(url, expected):
    assert classify_url(url) == expected


def test_parse_message_with_two_prices_computes_the_discount():
    deal = parse_message("Cuffie a 59,99€ invece di 99,99€ https://www.amazon.it/dp/B0EXAMPLE1")
    assert deal.price == Decimal("59.99")
    assert deal.list_price == Decimal("99.99")
    assert deal.currency == "EUR"
    assert deal.discount_pct == Decimal("40.0")
    assert deal.is_price_error is False


def test_affiliate_and_tracking_parameters_are_removed():
    deal = parse_message("9,99€ https://www.amazon.it/Title/dp/B0EXAMPLE1/ref=abc?tag=someone-21")
    assert deal.url == "https://www.amazon.it/dp/B0EXAMPLE1"


def test_digits_inside_the_link_are_not_read_as_prices():
    deal = parse_message("Guarda qui https://shop.example.com/p/99€-offer/1234")
    assert deal.price is None


def test_single_price_has_no_list_price_or_discount():
    deal = parse_message("£189.99 https://www.amazon.co.uk/dp/B0EXAMPLE4")
    assert (deal.price, deal.list_price, deal.discount_pct) == (Decimal("189.99"), None, None)


def test_price_error_is_detected_in_italian_and_english():
    assert parse_message("ERRORE DI PREZZO 1€ https://www.amazon.it/dp/B0EXAMPLE1").is_price_error
    assert parse_message("Price error! $1 https://www.amazon.com/dp/B0EXAMPLE1").is_price_error


def test_same_product_has_the_same_key_whatever_the_link_looks_like():
    first = parse_message("https://www.amazon.it/dp/B0EXAMPLE1?tag=a")
    second = parse_message("https://amazon.it/Some-Title/gp/product/B0EXAMPLE1/ref=b")
    other_country = parse_message("https://www.amazon.de/dp/B0EXAMPLE1")
    assert first.key == second.key
    assert first.key != other_country.key


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Buongiorno a tutti!", "no link"),
        ("19,90€ https://amzn.to/3abcDEF", "short link not resolved"),
        ("49,00€ oppure $55.00 https://www.amazon.it/dp/B0EXAMPLE5", "more than one currency"),
    ],
)
def test_messages_that_cannot_be_parsed_say_why(text, reason):
    with pytest.raises(Skipped, match=reason):
        parse_message(text)
