"""Normalize resident-authored project descriptions before publishing them."""

import re
from unicodedata import normalize
from uuid import UUID

TEXT_LIMITS = {
    "name": (3, 100),
    "village": (2, 80),
    "purpose": (10, 500),
    "operations": (10, 700),
    "benefit": (10, 700),
    "risk": (0, 700),
    "participation": (0, 700),
    "metric": (0, 700),
}


def _text(value: object, field: str, minimum: int, maximum: int) -> str:
    if not isinstance(value, str):
        raise ValueError(f"Enter text for {field}.")
    value = normalize("NFC", value.strip())
    if not minimum <= len(value) <= maximum or re.search(
        r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ud800-\udfff]", value
    ):
        raise ValueError(f"Use {minimum}–{maximum} characters of text for {field}.")
    return value


def _coordinate(value: object, field: str, limit: int) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not -limit <= value <= limit
    ):
        raise ValueError(f"Enter a numeric {field} between {-limit} and {limit}.")
    return float(value) if value else 0.0


def normalize_submission(
    payload: dict[str, object], category_ids: frozenset[str]
) -> dict[str, object]:
    allowed = {
        "request_id",
        "category",
        "latitude",
        "longitude",
        "milestones",
        "region",
        "country",
        *TEXT_LIMITS,
    }
    if payload.keys() - allowed:
        raise ValueError("The proposal includes fields residents cannot set.")
    request_id = payload.get("request_id")
    try:
        if not isinstance(request_id, str):
            raise ValueError
        identifier = UUID(request_id.strip())
        if identifier.version != 4:
            raise ValueError
    except ValueError:
        raise ValueError("Use a version 4 UUID for the submission reference.") from None
    category = payload.get("category")
    if not isinstance(category, str) or category.strip() not in category_ids:
        raise ValueError("Choose a category from the village directory.")
    fields: dict[str, object] = {
        "request_id": str(identifier),
        "category": category.strip(),
        "latitude": _coordinate(payload.get("latitude"), "latitude", 90),
        "longitude": _coordinate(payload.get("longitude"), "longitude", 180),
    }
    for field, (minimum, maximum) in TEXT_LIMITS.items():
        fields[field] = _text(payload.get(field, ""), field, minimum, maximum)
    # Keep the original request digest when an older draft omits optional location fields.
    for field in ("region", "country"):
        value = _text(payload.get(field, ""), field, 0, 80)
        if value:
            fields[field] = value
    milestones = payload.get("milestones", [])
    if not isinstance(milestones, list) or len(milestones) > 3:
        raise ValueError("Enter up to three milestones.")
    fields["milestones"] = [_text(milestone, "each milestone", 1, 180) for milestone in milestones]
    return fields
