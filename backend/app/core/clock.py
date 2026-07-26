"""UTC time helpers, and the one convention they exist to document.

Every timestamp column in this schema is ``TIMESTAMP WITHOUT TIME ZONE``
holding UTC wall time. Writes pass an aware UTC datetime (Postgres drops the
offset); reads come back naive. So a value just assigned in a session is aware
while the same value re-read from the database is naive, and comparing the two
raises ``TypeError``.

Any code comparing timestamps must therefore normalize first. Use
``naive_utcnow()`` to build the comparison operand and ``as_naive_utc()`` on
anything that may have come from either side.
"""

import datetime


def utcnow() -> datetime.datetime:
    """Timezone-aware UTC now, for writing to a column."""
    return datetime.datetime.now(datetime.UTC)


def naive_utcnow() -> datetime.datetime:
    """Naive UTC now, for comparing against a value read from the database."""
    return datetime.datetime.now(datetime.UTC).replace(tzinfo=None)


def as_naive_utc(value: datetime.datetime | None) -> datetime.datetime | None:
    """Normalize a possibly-aware timestamp to naive UTC. None passes through."""
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(datetime.UTC).replace(tzinfo=None)


def as_utc(value: datetime.datetime) -> datetime.datetime:
    """Normalize a database timestamp to aware UTC for a wire response."""
    if value.tzinfo is None:
        return value.replace(tzinfo=datetime.UTC)
    return value.astimezone(datetime.UTC)
