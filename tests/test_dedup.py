from datetime import UTC, datetime, timedelta

from dealfeed.dedup import RecentKeys

START = datetime(2026, 1, 10, 9, 0, tzinfo=UTC)


def test_second_sighting_within_ttl_is_a_duplicate():
    recent = RecentKeys(timedelta(minutes=30))
    assert recent.seen_recently("a", START) is False
    assert recent.seen_recently("a", START + timedelta(minutes=29)) is True


def test_entry_expires_exactly_at_ttl():
    recent = RecentKeys(timedelta(minutes=30))
    recent.seen_recently("a", START)
    assert recent.seen_recently("a", START + timedelta(minutes=30)) is False


def test_each_sighting_restarts_the_window():
    recent = RecentKeys(timedelta(minutes=30))
    recent.seen_recently("a", START)
    recent.seen_recently("a", START + timedelta(minutes=20))
    assert recent.seen_recently("a", START + timedelta(minutes=45)) is True


def test_keys_are_independent():
    recent = RecentKeys(timedelta(minutes=30))
    recent.seen_recently("a", START)
    assert recent.seen_recently("b", START) is False
