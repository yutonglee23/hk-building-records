"""Unit tests that need no database."""

from datetime import date

from hkbr.sources import ORDER_TYPES, SOURCES, window_start


def test_window_read_from_issued_description():
    notes = ("The Buildings Department has established a database of buildings with Removal "
             "Order(s) of Unauthoized Buildings Works issued after 1 May 2023 under Section 24 ...")
    assert window_start(notes) == date(2023, 5, 1)


def test_window_read_from_closed_description():
    notes = ("... complied with/withdrawn/superseded after 1 May 2024 under Mandatory "
             "Building Inspection Scheme.")
    assert window_start(notes) == date(2024, 5, 1)


def test_no_window_when_description_states_none():
    # The s26A "closed" dataset says it "is establishing a database" and gives no date.
    notes = ("The Buildings Department is establishing a database of buildings with "
             "Investigation Order(s) complied with/withdrawn/superseded under Section 26A ...")
    assert window_start(notes) is None
    assert window_start(None) is None


def test_every_order_type_has_issued_and_closed():
    keys = [s.key for s in SOURCES]
    assert len(keys) == len(set(keys))
    for t in ORDER_TYPES:
        assert f"{t}_issued" in keys and f"{t}_closed" in keys
