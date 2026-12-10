"""JSON-lines event log with a field whitelist.

Only the fields in ALLOWED_FIELDS can be written, so names, phone numbers, keys or free text
cannot end up in the log by accident. Unknown fields raise ValueError.
"""

from __future__ import annotations

import json
import re
import threading
from datetime import UTC, datetime
from pathlib import Path

ALLOWED_FIELDS = frozenset(
    {
        "event",
        "request_id",
        "eid",
        "score",
        "band",
        "source",
        "model_version",
        "latency_ms",
        "fallback_used",
        "error_type",  # exception class name only, never the message
        "masked_fields",  # names of fields stripped by the privacy filter, never values
        "cutoff",  # retention cut-off timestamp (RQ-10)
        "deleted_count",  # number of rows removed by the retention job (RQ-10)
    }
)

_lock = threading.Lock()
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


def safe_field_name(key: object) -> str:
    """A field NAME that is safe to log. A key that is not a plain identifier could be a
    value used as a key (e.g. a phone number), so it is replaced by a placeholder."""
    return key if isinstance(key, str) and _IDENTIFIER.match(key) else "<non-identifier-key>"


def log_event(log_dir: str | Path, filename: str = "events.jsonl", **fields: object) -> dict:
    unknown = set(fields) - ALLOWED_FIELDS
    if unknown:
        raise ValueError(f"Fields not allowed in log: {sorted(unknown)}")
    masked = fields.get("masked_fields")
    if masked is not None and not (
        isinstance(masked, list) and all(isinstance(n, str) for n in masked)
    ):
        raise ValueError("masked_fields must be a list of field names")
    record = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), **fields}
    path = Path(log_dir)
    path.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, separators=(",", ":"))
    with _lock, open(path / filename, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")
    return record
