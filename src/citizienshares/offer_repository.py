"""Store the village catalog and immutable published offer versions in SQLite."""

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, TypeGuard
from uuid import uuid4

from .project_submission import normalize_submission
from .resident_catalog_update import update_resident_catalog

type Record = dict[str, Any]

TEXT_FIELDS = (
    "project_name",
    "offer_id",
    "issuer",
    "signatory",
    "share_class",
    "revenue_model",
    "use_of_proceeds",
    "fees",
    "missed_minimum",
    "risk",
    "voting",
    "dividends",
    "dilution",
    "transfer",
)
INTEGER_FIELDS = (
    "version",
    "unit_price_minor",
    "minimum_units",
    "minimum_raise_minor",
    "target_minor",
)


class OfferConflictError(ValueError):
    """The project's first immutable offer version already exists."""


class ProjectConflictError(ValueError):
    """The resident already used this submission reference for a different proposal."""


def positive_integer(value: object) -> TypeGuard[int]:
    # The browser reads published JSON as JavaScript numbers before calculating costs.
    return type(value) is int and 0 < value < 2**53


def has_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def share_quantity_range(offer: Record) -> tuple[int, int]:
    return offer["minimum_units"], offer["target_minor"] // offer["unit_price_minor"]


def read_offer(source: Path, project_id: str, version: int) -> Record:
    try:
        return validate_offer(json.loads(source.read_text(encoding="utf-8")), project_id, version)
    except ValueError as error:
        raise ValueError(f"{source}: {error}") from error


def validate_offer(record: object, project_id: str, version: int) -> Record:
    if not isinstance(record, dict) or record.get("project_id") != project_id:
        raise ValueError("The offer must identify its project.")
    if record.get("version") != version or record.get("currency") != "EUR":
        raise ValueError("The offer must use its assigned version and EUR currency.")
    for field in TEXT_FIELDS:
        if not has_text(record.get(field)):
            raise ValueError(f"Complete the {field.replace('_', ' ')} field.")
    for field in INTEGER_FIELDS:
        if not positive_integer(record.get(field)):
            label = field.removesuffix("_minor").replace("_", " ")
            if field.endswith("_minor"):
                raise ValueError(
                    f"Enter an amount from €0.01 to €90,071,992,547,409.91 for {label}."
                )
            raise ValueError(
                f"Enter a positive whole number for {label} within the supported range."
            )
    if record["minimum_units"] * record["unit_price_minor"] > record["target_minor"]:
        raise ValueError("The minimum investment per investor exceeds the capital target.")
    if record["minimum_raise_minor"] > record["target_minor"]:
        raise ValueError("The minimum raise to close exceeds the capital target.")
    milestones = record.get("milestones")
    if not isinstance(milestones, list) or not milestones or not all(map(has_text, milestones)):
        raise ValueError("Enter at least one milestone and give each milestone a description.")
    dates = []
    for field in ("published_on", "closes_on"):
        value = record.get(field)
        label = "publication date" if field == "published_on" else "closing date"
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError(f"Enter the {label} in YYYY-MM-DD format.")
        try:
            dates.append(date.fromisoformat(value))
        except ValueError as error:
            raise ValueError(f"Enter a valid {label}.") from error
    if dates[0] > dates[1]:
        raise ValueError("The closing date must be on or after the publication date.")
    return record


def encode_record(record: Record) -> str:
    return json.dumps(record, ensure_ascii=False, sort_keys=True, allow_nan=False)


def _store_first_offer(db: sqlite3.Connection, offer: Record) -> None:
    project_id = offer["project_id"]
    db.execute(
        "INSERT INTO offer_versions (project_id, version, record) VALUES (?, 1, ?)",
        (project_id, encode_record(offer)),
    )
    db.execute("INSERT INTO organizer_offers (project_id) VALUES (?)", (project_id,))
    db.execute("UPDATE projects SET publishes_offer = 1 WHERE project_id = ?", (project_id,))


def _publish_canopy_example(db: sqlite3.Connection, offers: Path) -> None:
    project_id = "resident-9ea8dcf44f1842f6bf01105c0f628f4b"
    owner = "DemoMaraWillow"
    title = "Lindenmarkt Solar Canopy"
    source = offers / project_id / "1.json"
    if not source.is_file():
        return
    # This release updates a previously published resident proposal on its original volume.
    # The immutable first offer also records completion across restarts.
    row = db.execute(
        """SELECT p.record FROM projects p JOIN resident_projects r USING (project_id)
           WHERE p.project_id = ? AND r.username = ? COLLATE BINARY
             AND NOT EXISTS (SELECT 1 FROM offer_versions v WHERE v.project_id = p.project_id)""",
        (project_id, owner),
    ).fetchone()
    if row is None:
        return
    project = json.loads(row[0])
    if (
        project.get("id") != project_id
        or project.get("source") != "resident"
        or project.get("submitted_by") != owner
        or project.get("name") not in (title, title + " (demo)")
    ):
        return
    offer = read_offer(source, project_id, 1)
    if offer["project_name"] != title or offer["offer_id"] != f"{project_id}-offer":
        raise ValueError(f"{source}: unexpected canopy project name or offer ID")
    project["name"] = title
    db.execute(
        "UPDATE projects SET record = ? WHERE project_id = ?", (encode_record(project), project_id)
    )
    _store_first_offer(db, offer)


class OfferRepository:
    def __init__(self, database: Path | None, catalog: Path, offers: Path) -> None:
        self._temporary: TemporaryDirectory[str] | None = None
        if database is None:
            self._temporary = TemporaryDirectory(prefix="citizenshares-")
            database = Path(self._temporary.name) / "offers.sqlite3"
        self.database = database.resolve()
        self.database.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        projects = json.loads(catalog.read_text(encoding="utf-8"))
        if not isinstance(projects, list):
            raise ValueError(f"Expected a project array in {catalog}")
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY, position INTEGER, publishes_offer INTEGER NOT NULL,
                    record TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS offer_versions (
                    project_id TEXT NOT NULL REFERENCES projects(project_id),
                    version INTEGER NOT NULL CHECK(version > 0),
                    record TEXT NOT NULL,
                    PRIMARY KEY (project_id, version)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS organizer_offers (
                    project_id TEXT PRIMARY KEY REFERENCES projects(project_id)
                )
            """)
            db.execute("""
                CREATE VIEW IF NOT EXISTS current_offers AS
                SELECT v.project_id, v.version, v.record FROM offer_versions v
                JOIN projects p USING (project_id)
                WHERE p.position IS NOT NULL AND p.publishes_offer
                  AND v.version = (SELECT MAX(version) FROM offer_versions
                                   WHERE project_id = v.project_id)
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS resident_projects (
                    publication_order INTEGER PRIMARY KEY,
                    project_id TEXT NOT NULL UNIQUE REFERENCES projects(project_id),
                    username TEXT COLLATE NOCASE NOT NULL, request_id TEXT NOT NULL,
                    request_digest TEXT NOT NULL, profile TEXT NOT NULL,
                    UNIQUE (username, request_id)
                )
            """)
            # Listed resident proposals follow the package in publication order. A NULL
            # position keeps retired residents and omitted package entries off the map.
            db.execute(
                """UPDATE projects SET position = (
                     SELECT ? + r.publication_order - 1 FROM resident_projects r
                     WHERE r.project_id = projects.project_id
                   ) WHERE position IS NOT NULL""",
                (len(projects),),
            )
            organizer_projects = {
                row[0] for row in db.execute("SELECT project_id FROM organizer_offers")
            }
            seen: set[str] = set()
            for position, project in enumerate(projects):
                project_id = project.get("id") if isinstance(project, dict) else None
                if not isinstance(project_id, str) or not re.fullmatch(
                    r"[a-zA-Z0-9_-]+", project_id
                ):
                    raise ValueError(f"Invalid project ID in {catalog}")
                if project_id in seen:
                    raise ValueError(f"Duplicate project ID {project_id} in {catalog}")
                if db.execute(
                    "SELECT 1 FROM resident_projects WHERE project_id = ?", (project_id,)
                ).fetchone():
                    raise ValueError(
                        f"Packaged project conflicts with resident project {project_id}"
                    )
                seen.add(project_id)
                if "offer_version" in project and not positive_integer(project["offer_version"]):
                    raise ValueError(f"Invalid offer_version for {project_id}")
                current_version = project.pop("offer_version", 0)
                if project.get("source") == "public_reference" and (
                    current_version or project_id in organizer_projects
                ):
                    raise ValueError(f"Public reference {project_id} cannot publish an offer")
                db.execute(
                    """INSERT INTO projects (project_id, position, publishes_offer, record)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(project_id) DO UPDATE SET
                           position = excluded.position, publishes_offer = excluded.publishes_offer,
                           record = excluded.record""",
                    (
                        project_id,
                        position,
                        bool(current_version) or project_id in organizer_projects,
                        encode_record(project),
                    ),
                )
                if project_id in organizer_projects:
                    # A later packaged example cannot supersede this organizer's publication.
                    continue
                offer_id = None
                for version in range(1, current_version + 1):
                    source = offers / project_id / f"{version}.json"
                    offer = read_offer(source, project_id, version)
                    if offer_id is not None and offer_id != offer["offer_id"]:
                        raise ValueError(f"Offer ID changed between versions for {project_id}")
                    offer_id = offer["offer_id"]
                    payload = encode_record(offer)
                    stored = db.execute(
                        "SELECT record FROM offer_versions WHERE project_id = ? AND version = ?",
                        (project_id, version),
                    ).fetchone()
                    if stored is None:
                        db.execute(
                            "INSERT INTO offer_versions (project_id, version, record) "
                            "VALUES (?, ?, ?)",
                            (project_id, version, payload),
                        )
                    elif stored[0] != payload:
                        raise ValueError(f"Published offer {project_id} version {version} changed")
            _publish_canopy_example(db, offers)
            update_resident_catalog(db)

    def has_project(self, project_id: str) -> bool:
        with closing(sqlite3.connect(self.database)) as db:
            return (
                db.execute(
                    "SELECT 1 FROM projects WHERE project_id = ? AND position IS NOT NULL",
                    (project_id,),
                ).fetchone()
                is not None
            )

    def project_detail(self, project_id: str) -> Record | None:
        with closing(sqlite3.connect(self.database)) as db:
            row = db.execute(
                """SELECT p.record, r.profile, o.version
                   FROM projects p LEFT JOIN resident_projects r USING (project_id)
                   LEFT JOIN current_offers o USING (project_id)
                   WHERE p.project_id = ? AND p.position IS NOT NULL""",
                (project_id,),
            ).fetchone()
        if row is None:
            return None
        record: Record = json.loads(row[0])
        if row[1] is not None:
            record["profile"] = json.loads(row[1])
        if row[2] is not None:
            record["offer_version"] = row[2]
        return record

    def project_author(self, project_id: str) -> str | None:
        with closing(sqlite3.connect(self.database)) as db:
            row = db.execute(
                """SELECT r.username FROM resident_projects r JOIN projects p USING (project_id)
                   WHERE r.project_id = ? AND p.position IS NOT NULL""",
                (project_id,),
            ).fetchone()
        return row[0] if row else None

    def resident_projects(self, username: str) -> list[Record]:
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute(
                """SELECT p.record FROM resident_projects r JOIN projects p USING (project_id)
                   WHERE username = ? AND p.position IS NOT NULL
                   ORDER BY r.publication_order DESC""",
                (username,),
            )
            result = []
            for (packed,) in rows:
                project = json.loads(packed)
                result.append({"id": project["id"], "name": project["name"]})
            return result

    def publish_project(
        self, username: str, payload: dict[str, object], category_ids: frozenset[str]
    ) -> Record:
        data = normalize_submission(payload, category_ids)
        digest = hashlib.sha256(encode_record(data).encode()).hexdigest()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT project_id, request_digest FROM resident_projects "
                "WHERE username = ? AND request_id = ?",
                (username, data["request_id"]),
            ).fetchone()
            if previous is not None:
                if previous[1] != digest:
                    raise ProjectConflictError(
                        "This submission reference belongs to a different proposal."
                    )
                project_id = previous[0]
            else:
                project_id = f"resident-{uuid4().hex}"
                project = {
                    "id": project_id,
                    "source": "resident",
                    "submitted_by": username,
                    "name": data["name"],
                    "category": data["category"],
                    "village": data["village"],
                    "detail": data["purpose"],
                    "shape": "Proposed site",
                    "geometry": {
                        "type": "Point",
                        "coordinates": [data["longitude"], data["latitude"]],
                    },
                }
                for field in ("region", "country"):
                    if field in data:
                        project[field] = data[field]
                profile = {
                    field: data[field]
                    for field in (
                        "purpose",
                        "operations",
                        "benefit",
                        "risk",
                        "participation",
                        "metric",
                        "milestones",
                    )
                }
                db.execute(
                    """INSERT INTO projects (project_id, position, publishes_offer, record)
                       SELECT ?, COALESCE(MAX(position), -1) + 1, 0, ? FROM projects""",
                    (project_id, encode_record(project)),
                )
                db.execute(
                    """INSERT INTO resident_projects
                       (project_id, username, request_id, request_digest, profile)
                       VALUES (?, ?, ?, ?, ?)""",
                    (project_id, username, data["request_id"], digest, encode_record(profile)),
                )
        published = self.project_detail(project_id)
        if published is None:
            raise ProjectConflictError("This submission reference belongs to an unlisted project.")
        return published

    def eligible_projects(self) -> list[Record]:
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute("""
                SELECT p.record FROM projects p WHERE p.position IS NOT NULL
                AND json_extract(p.record, '$.source') IS NOT 'public_reference'
                AND NOT EXISTS (SELECT 1 FROM offer_versions v WHERE v.project_id = p.project_id)
                ORDER BY p.position, p.project_id
            """)
            return [json.loads(row[0]) for row in rows]

    def create_offer(self, project_id: str, terms: dict[str, object]) -> Record:
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT p.record, EXISTS (SELECT 1 FROM offer_versions v
                                            WHERE v.project_id = p.project_id)
                   FROM projects p WHERE p.project_id = ? AND p.position IS NOT NULL""",
                (project_id,),
            ).fetchone()
            if row is None:
                raise ValueError("Choose a project from the current village directory.")
            project = json.loads(row[0])
            if project.get("source") == "public_reference":
                raise ValueError("This project is a public reference and cannot publish an offer.")
            if row[1]:
                raise OfferConflictError("This project already has a published offer version.")
            fields = (*TEXT_FIELDS, *INTEGER_FIELDS, "published_on", "closes_on", "milestones")
            record: Record = {field: terms.get(field) for field in fields}
            record.update(
                project_id=project_id,
                project_name=project.get("name"),
                offer_id=f"{project_id}-offer",
                currency="EUR",
                version=1,
            )
            validate_offer(record, project_id, 1)
            _store_first_offer(db, record)
        return record

    def projects(self) -> list[Record]:
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute("""
                SELECT p.record, o.version, json_extract(r.profile, '$.milestones[0]')
                FROM projects p
                LEFT JOIN current_offers o USING (project_id)
                LEFT JOIN resident_projects r USING (project_id)
                WHERE p.position IS NOT NULL
                ORDER BY p.position, p.project_id
            """)
            catalog = []
            for payload, version, first_milestone in rows:
                project = json.loads(payload)
                if first_milestone:
                    project["next_step"] = first_milestone
                if version is not None:
                    project["offer_version"] = version
                catalog.append(project)
            return catalog

    def current_offers(self) -> list[Record]:
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute("""
                SELECT o.record FROM projects p JOIN current_offers o USING (project_id)
                ORDER BY p.position, p.project_id
            """)
            return [json.loads(row[0]) for row in rows]

    def profile_projects(self, project_ids: set[str]) -> dict[str, tuple[str, Record | None]]:
        """Listed project names and current offer terms for a resident's contributions."""
        if not project_ids:
            return {}
        with closing(sqlite3.connect(self.database)) as db:
            rows = db.execute(
                """SELECT p.project_id, COALESCE(json_extract(p.record, '$.name'),
                          json_extract(o.record, '$.project_name'), p.project_id), o.record
                   FROM projects p LEFT JOIN current_offers o USING (project_id)
                   WHERE p.position IS NOT NULL
                     AND p.project_id IN (SELECT value FROM json_each(?))
                   ORDER BY p.position, p.project_id""",
                (json.dumps(sorted(project_ids)),),
            )
            return {
                project: (name, json.loads(offer) if offer else None)
                for project, name, offer in rows
            }

    def offer(self, project_id: str, version: str | None = None) -> Record | None:
        with closing(sqlite3.connect(self.database)) as db:
            if version is None:
                row = db.execute(
                    "SELECT record FROM current_offers WHERE project_id = ?", (project_id,)
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT record FROM offer_versions WHERE project_id = ? AND version = ?",
                    (project_id, version),
                ).fetchone()
        return json.loads(row[0]) if row is not None else None
