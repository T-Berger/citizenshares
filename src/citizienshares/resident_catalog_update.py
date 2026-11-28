"""Correct five previously submitted catalog records in the existing seed transaction."""

import json
import sqlite3

STORAGE_CHECK = "resident-367daff396e245d68ad205c7a8f9dfe3"
JANZE_PRESS = "resident-f6be7e2c5cfe427b952acde704d1a033"
CONCEPTS = (
    (
        "resident-54efdb6d8453404985a6fe15607392f1",
        "Sonnenwinkel Tool Library",
        "In this fictional proposal, residents could borrow a drill, a sander or a sewing "
        "machine for the jobs that come up once a year.",
        "Residents could borrow a drill, sander or sewing machine for occasional jobs. "
        "A volunteer would run a Saturday lending desk and set damaged tools aside for inspection.",
    ),
    (
        JANZE_PRESS,
        "Presse des Trois Vergers",
        "This fictional apple-press project would let households bring a few crates from a "
        "garden tree and take home juice from their own harvest.",
        "Households could book a pressing slot for a few crates of garden apples. "
        "An operator would keep each batch separate so families could take home juice "
        "from their own harvest.",
    ),
    (
        "resident-2a350d2ca2df457ab0a9101a636d7d56",
        "Alder Quay Chill Room",
        "In this fictional proposal, small food producers would share chilled shelves while "
        "they wait for a weekly collection van.",
        "Local food producers could reserve chilled shelves for packed crates awaiting a "
        "weekly collection van. A volunteer would check temperatures and match the crates "
        "to the driver's collection list.",
    ),
    (
        "resident-9ea8dcf44f1842f6bf01105c0f628f4b",
        "Lindenmarkt Solar Canopy",
        "A fictional market in Angermünde would put solar panels above an open row of "
        "stalls. The canopy would shelter shoppers and supply daytime electricity to "
        "stalls and a shared produce fridge.",
        "A solar canopy over a row of market stalls in Angermünde would shelter shoppers "
        "and supply daytime electricity to the stalls and a shared produce fridge.",
    ),
)


def update_resident_catalog(db: sqlite3.Connection) -> None:
    for project_id, name, old_purpose, purpose in CONCEPTS:
        changes = {
            "name": name,
            "detail": purpose,
            "source": "concept",
            "location_precision": "town",
            "shape": "Approximate town location",
        }
        if project_id == JANZE_PRESS:
            changes["region"] = "Bretagne"
        updated = db.execute(
            """UPDATE projects SET record = json_patch(record, ?)
               WHERE json_extract(record, '$.source') = 'resident'
               AND json_extract(record, '$.name') IN (?, ?)
               AND json_extract(record, '$.detail') = ?
               AND project_id IN (SELECT project_id FROM resident_projects WHERE project_id = ?)""",
            (
                json.dumps(changes, ensure_ascii=False),
                name,
                name + " (demo)",
                old_purpose,
                project_id,
            ),
        )
        if updated.rowcount:
            db.execute(
                """UPDATE resident_projects SET profile = json_set(profile, '$.purpose', ?)
                   WHERE project_id = ? AND json_extract(profile, '$.purpose') = ?""",
                (purpose, project_id, old_purpose),
            )
    db.execute(
        """UPDATE projects SET position = NULL WHERE position IS NOT NULL
           AND project_id IN (SELECT project_id FROM resident_projects WHERE project_id = ?)""",
        (STORAGE_CHECK,),
    )
