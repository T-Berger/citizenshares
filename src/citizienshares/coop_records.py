"""Field validation and workspace participant lookup for private cooperative records."""

import re
from datetime import UTC, datetime

CANDIDATES = """
SELECT u.id,u.username FROM users u
WHERE u.id IN (
    SELECT manager FROM coop_projects WHERE id=?
    UNION ALL SELECT user_id FROM coop_members WHERE project=?
)
"""


def fields(data: dict[str, object], limits: dict[str, tuple[int, int]]) -> dict[str, str]:
    if data.keys() != limits.keys():
        raise ValueError("Please send exactly the fields shown on the form.")
    fields = {}
    for key, (minimum, maximum) in limits.items():
        value = data[key]
        label = key.replace("_", " ")
        if not isinstance(value, str) or re.search(
            r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value
        ):
            raise ValueError(f"Enter valid text for {label}.")
        value = value.strip()
        if not minimum <= len(value) <= maximum:
            raise ValueError(f"Use {minimum}–{maximum} characters for {label}.")
        fields[key] = value
    return fields


def timestamp(now: int) -> str:
    return datetime.fromtimestamp(now, UTC).isoformat().replace("+00:00", "Z")
