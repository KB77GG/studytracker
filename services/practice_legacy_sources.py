"""Match pre-version web receipts to reviewed static paper sources.

This verifies the scoped exercise JSON, including its prompts, context and answer
keys. It does not identify a recording or replace a stored PracticeRound version.
The caller checks eligibility, submission era and the saved result rows separately.
"""

import hashlib
import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from practice_tables import normalize_practice_tables


@lru_cache(maxsize=1)
def _catalog():
    return json.loads(Path(__file__).with_suffix(".json").read_bytes())


def fingerprint(kind, test_id, scope, payload):
    """Hash a loaded paper before timeline alignment, redaction or review projection."""
    if (
        not isinstance(payload, dict)
        or not isinstance(test_id, str)
        or not test_id
        or payload.get("id") != test_id
        or type(scope) is not int
        or scope < 0
    ):
        raise ValueError("invalid paper identity")
    document = payload.copy()
    document.pop("generated_at", None)
    if kind == "listening_jijing":
        if scope or not document.get("groups"):
            raise ValueError("invalid listening part")
        document = normalize_practice_tables(document)
    else:
        if kind not in ("listening", "reading"):
            raise ValueError("unknown subject")
        field, maximum = ("section", 4) if kind == "listening" else ("passage", 3)
        key = field + "s"
        units = document.get(key)
        if (
            not isinstance(units, list)
            or not 1 <= len(units) <= maximum
            or scope > len(units)
            or any(
                not isinstance(unit, dict)
                or type(unit.get(field)) is not int
                or unit[field] != index
                for index, unit in enumerate(units, 1)
            )
        ):
            raise ValueError("invalid paper order")
        if scope:
            document[key] = [units[scope - 1]]
    canonical = json.dumps(
        [kind, test_id, scope, document],
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(canonical).hexdigest()


def source_matches(kind, test_id, scope, payload, submitted_at):
    """The reviewed source must already have been in effect at the recorded UTC time."""
    if (
        not isinstance(submitted_at, datetime)
        or submitted_at.tzinfo is not None
        or type(scope) is not int
        or scope < 0
    ):
        return False
    try:
        since, digest = _catalog()[kind][test_id][scope]
        return datetime.fromisoformat(since) <= submitted_at and digest == fingerprint(
            kind, test_id, scope, payload
        )
    except (LookupError, OSError, TypeError, ValueError, RecursionError, OverflowError):
        return False
