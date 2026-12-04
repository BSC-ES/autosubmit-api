import datetime
from zoneinfo import ZoneInfo

import pytest

from autosubmit_api.common.utils import UTC, parse_datetime, to_utc_iso

MADRID = ZoneInfo("Europe/Madrid")
"""Timezone used to check how the timestamps without offset are read."""

class TestParseDatetime:
    @pytest.mark.parametrize(
        "value, expected",
        [
            # Standard ISO format, written by versions of AS that store timezone-aware timestamps
            ("2026-12-04T17:00:00+00:00", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04T17:00:00Z", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04T19:00:00+02:00", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04T17:00:00+0000", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04T17:00:00.123456+00:00", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04T19:00:00+01:00:00", "2026-12-04T18:00:00+00:00"),
            ("2026-12-04 19:00:00+02:00", "2026-12-04T17:00:00+00:00"),
            # Format of legacy Autosubmit versions, with local clock
            ("2026-12-04 18:00:00", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04 18:00:00.123456", "2026-12-04T17:00:00+00:00"),
            # Format of the legacy history modules of the API
            ("2026-12-04-18:00:00", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04-18:00:00.123456", "2026-12-04T17:00:00+00:00"),
            ("2026-12-04-18:00:00+01:00", "2026-12-04T17:00:00+00:00"),
            # ISO with offset: legacy, local clock assumed
            ("2026-12-04T18:00:00", "2026-12-04T17:00:00+00:00"),
            # Date only: midnight, read with the local clock
            ("2026-12-04", "2026-12-03T23:00:00+00:00"),
            ("20261204", "2026-12-03T23:00:00+00:00"),
            # Whitespace ignored
            (" 2026-12-04 18:00:00 ", "2026-12-04T17:00:00+00:00"),
            # Datetime object
            (datetime.datetime(2026, 12, 4, 18, 0, 0), "2026-12-04T17:00:00+00:00"),
            (
                datetime.datetime(2026, 12, 4, 18, 0, 0, tzinfo=MADRID),
                "2026-12-04T17:00:00+00:00",
            ),
            (datetime.date(2026, 12, 4), "2026-12-03T23:00:00+00:00"),
            # Epochs
            (1788512400, "2026-09-04T09:00:00+00:00"),
            (1788512400.6, "2026-09-04T09:00:00+00:00"),
            (0, None),
        ], ids=[
            "ISO with +00:00",
            "ISO with Z",
            "ISO with +02:00",
            "ISO with +0000",
            "ISO with microseconds",
            "ISO with +01:00:00",
            "ISO with space instead of T",
            "Legacy local clock",
            "Legacy local clock with microseconds",
            "Legacy history module format",
            "Legacy history module format with microseconds",
            "Legacy history module format with +01:00",
            "ISO without offset, legacy local clock assumed",
            "Date only, midnight, local clock assumed",
            "Date only, compact format, midnight, local clock assumed",
            "Whitespace ignored",
            "Datetime object",
            "Datetime object with timezone",
            "Date object",
            "Epoch",
            "Epoch with microseconds",
            "Epoch zero",

        ]
    )
    def test_reads_autosubmit_timestamps(self, value, expected: str):
        """Test that parse_datetime correctly reads timestamps written by Autosubmit."""
        assert to_utc_iso(value, naive_tz=MADRID) == expected

    @pytest.mark.parametrize(
        "value",
        [
            None,
            " ",
            "not a valid value",
            "2026-13-04T18:00:00",
            "2026-12-32T18:00:00",
            "2026-12-04T25:00:00",
            "2026-12-04T18:61:00",
            "2026-12-04T18:00:61",
            "1788512400",
            True,
            10**30,
            object(),
        ],
        ids=[
            "None",
            "Whitespace",
            "Not a valid value",
            "Invalid month",
            "Invalid day",
            "Invalid hour",
            "Invalid minute",
            "Invalid second",
            "Epoch as string",
            "Boolean",
            "Too large epoch",
            "Object",
        ]
    )
    def test_invalid_values(self, value):
        """Test that ``parse_datetime`` and ``to_utc_iso`` return ``None`` for invalid values."""
        assert parse_datetime(value) is None
        assert to_utc_iso(value) is None
        
    def test_parse_datetime_reports_utc_datetimes(self):
        """Test that ``parse_datetime`` returns a UTC datetime object."""
        dt = parse_datetime("2026-12-04T18:00:00+01:00")
        assert dt is not None
        assert dt.tzinfo is UTC
        assert dt.hour == 17

    def test_legacy_values_read_with_server_timezone(self):
        """Test that legacy timestamps without offset are read with the server timezone."""
        dt = parse_datetime("2026-12-04 18:00:00")

        assert dt is not None
        assert dt == datetime.datetime(2026, 12, 4, 18, 0).astimezone(UTC)
