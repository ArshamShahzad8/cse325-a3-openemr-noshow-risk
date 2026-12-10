"""Privacy filter applied to every payload before it is sent to the risk service.

Allowlist, not denylist: only ALLOWED_PAYLOAD_FIELDS leave the scheduler. Everything else
is stripped, including patient names, phone numbers, DOB and free text such as the
appointment comment (pc_hometext). Unknown fields are stripped too, because they may
hold free text.

The masking event is logged with FIELD NAMES ONLY. Values are never logged. A key that
does not look like a plain identifier is logged as "<non-identifier-key>", so a value
used by mistake as a key cannot leak through the log either.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

ALLOWED_PAYLOAD_FIELDS = frozenset({"eid"})

# Known sensitive OpenEMR fields (patient_data / postcalendar_events). They are listed
# only so tests and docs can name them; the allowlist above strips them anyway.
KNOWN_SENSITIVE_FIELDS = frozenset(
    {
        "fname",
        "mname",
        "lname",
        "name",
        "phone_home",
        "phone_cell",
        "phone_biz",
        "phone_contact",
        "phone",
        "DOB",
        "dob",
        "ss",
        "email",
        "street",
        "pc_hometext",
        "pc_title",
    }
)

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")


@dataclass(frozen=True)
class FilterResult:
    payload: dict
    masked_fields: list[str]  # names only, sorted


def sanitize_payload(raw: Mapping[str, object]) -> FilterResult:
    payload = {k: v for k, v in raw.items() if k in ALLOWED_PAYLOAD_FIELDS}
    masked = sorted(
        k if isinstance(k, str) and _IDENTIFIER.match(k) else "<non-identifier-key>"
        for k in raw
        if k not in ALLOWED_PAYLOAD_FIELDS
    )
    eid = payload.get("eid")
    if isinstance(eid, bool) or not isinstance(eid, int):
        # eid must be a plain integer; anything else could be free text in disguise
        payload.pop("eid", None)
        masked = sorted([*masked, "eid"])
    return FilterResult(payload=payload, masked_fields=masked)
