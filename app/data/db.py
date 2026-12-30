"""Loads JSON data files into SQLite and reads them back as Pydantic models.

The JSON files under data/ are the single source of truth:
- data/areas/*.json         (one Area per file)
- data/places/*.json        (a JSON list of Place objects per file)
- data/cost_assumptions.json (one CostAssumptions object)

Rebuild the SQLite database in one command:
    python -m app.data.db
"""

from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile

from pydantic import ValidationError

from app.config import settings
from app.models import Area, CostAssumptions, Place

DEFAULT_DATA_DIR = Path("data")

SCHEMA_SQL = """
CREATE TABLE areas (
    name TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE places (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    area TEXT NOT NULL,
    name TEXT NOT NULL,
    data TEXT NOT NULL,
    FOREIGN KEY (area) REFERENCES areas(name)
);

CREATE TABLE cost_assumptions (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL
);
"""


def _resolve_db_path(db_path: Path | str | None) -> Path:
    """Return the explicit db_path if given, otherwise settings.database_path."""
    if db_path is None:
        return Path(settings.database_path)
    return Path(db_path)


def _load_areas_from_dir(areas_dir: Path) -> list[Area]:
    """Read and validate every *.json file in areas_dir as an Area."""
    if not areas_dir.is_dir():
        raise FileNotFoundError(f"Areas directory not found: {areas_dir}")

    json_files = sorted(areas_dir.glob("*.json"))
    if not json_files:
        raise ValueError(f"No area JSON files found in: {areas_dir}")

    areas: list[Area] = []
    seen_names: set[str] = set()
    for path in json_files:
        try:
            area = Area.model_validate_json(path.read_text(encoding="utf-8"))
        except ValidationError as exc:
            raise ValueError(f"Invalid area file '{path.name}': {exc}") from exc
        key = area.name.lower()
        if key in seen_names:
            raise ValueError(f"Duplicate area name '{area.name}' in {path.name}")
        seen_names.add(key)
        areas.append(area)
    return areas


def _load_places_from_dir(places_dir: Path, valid_area_names: set[str]) -> list[Place]:
    """Read and validate every *.json file in places_dir as a list of Places.

    Rejects any place whose area is not in valid_area_names.
    """
    if not places_dir.is_dir():
        return []

    places: list[Place] = []
    for path in sorted(places_dir.glob("*.json")):
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Invalid JSON in places file '{path.name}': {exc}"
            ) from exc
        if not isinstance(raw, list):
            raise ValueError(
                f"Expected a JSON list of places in '{path.name}', "
                f"got {type(raw).__name__}"
            )
        for index, item in enumerate(raw):
            try:
                place = Place.model_validate(item)
            except ValidationError as exc:
                raise ValueError(
                    f"Invalid place #{index + 1} in '{path.name}': {exc}"
                ) from exc
            if place.area not in valid_area_names:
                raise ValueError(
                    f"Place '{place.name}' in {path.name} has unknown area "
                    f"'{place.area}'. Known areas: {sorted(valid_area_names)}"
                )
            places.append(place)
    return places


def _load_cost_assumptions_file(path: Path) -> CostAssumptions:
    """Read and validate cost_assumptions.json as CostAssumptions."""
    if not path.is_file():
        raise FileNotFoundError(f"Cost assumptions file not found: {path}")
    try:
        return CostAssumptions.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise ValueError(
            f"Invalid cost assumptions file '{path.name}': {exc}"
        ) from exc


def _write_database(
    db_file: Path,
    areas: list[Area],
    places: list[Place],
    assumptions: CostAssumptions,
) -> None:
    """Create the current schema and insert all validated records into db_file."""
    with closing(sqlite3.connect(db_file)) as conn:
        conn.executescript(SCHEMA_SQL)
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            conn.executemany(
                "INSERT INTO areas (name, data) VALUES (?, ?)",
                [(area.name, area.model_dump_json()) for area in areas],
            )
            conn.executemany(
                "INSERT INTO places (area, name, data) VALUES (?, ?, ?)",
                [(place.area, place.name, place.model_dump_json()) for place in places],
            )
            conn.execute(
                "INSERT INTO cost_assumptions (id, data) VALUES (1, ?)",
                (assumptions.model_dump_json(),),
            )


def rebuild_db(
    data_dir: Path | str = DEFAULT_DATA_DIR,
    db_path: Path | str | None = None,
) -> dict[str, int]:
    """Validate all JSON files in data_dir and atomically rebuild the SQLite DB.

    Builds into a temporary file next to the real DB and swaps it in with
    os.replace only after all inserts succeed.
    """
    root = Path(data_dir)
    areas = _load_areas_from_dir(root / "areas")
    valid_area_names = {area.name for area in areas}
    places = _load_places_from_dir(root / "places", valid_area_names)
    assumptions = _load_cost_assumptions_file(root / "cost_assumptions.json")

    resolved_db = _resolve_db_path(db_path)
    resolved_db.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        dir=resolved_db.parent,
        prefix=f".{resolved_db.stem}_",
        suffix=".tmp",
        delete=False,
    ) as tmp:
        temp_db = Path(tmp.name)

    try:
        _write_database(temp_db, areas, places, assumptions)
        os.replace(temp_db, resolved_db)
    except Exception:
        temp_db.unlink(missing_ok=True)
        raise

    return {"areas": len(areas), "places": len(places)}


def _connect_existing(db_path: Path | str | None) -> sqlite3.Connection:
    """Open an existing SQLite database, failing clearly if it has not been built."""
    resolved_db = _resolve_db_path(db_path)
    if not resolved_db.is_file():
        raise FileNotFoundError(
            f"Database not found at '{resolved_db}'. "
            "Run 'python -m app.data.db' to build it from JSON."
        )
    return sqlite3.connect(resolved_db)


def get_area(name: str, db_path: Path | str | None = None) -> Area | None:
    """Return one Area by name (case-insensitive), or None if not found."""
    with closing(_connect_existing(db_path)) as conn:
        row = conn.execute(
            "SELECT data FROM areas WHERE LOWER(name) = LOWER(?)",
            (name,),
        ).fetchone()
    if row is None:
        return None
    return Area.model_validate_json(row[0])


def list_areas(db_path: Path | str | None = None) -> list[Area]:
    """Return all Areas in the database, sorted alphabetically by name."""
    with closing(_connect_existing(db_path)) as conn:
        rows = conn.execute("SELECT data FROM areas ORDER BY name").fetchall()
    return [Area.model_validate_json(row[0]) for row in rows]


def get_places_for_area(
    area_name: str,
    db_path: Path | str | None = None,
) -> list[Place]:
    """Return all Places for an area (case-insensitive), sorted by name."""
    with closing(_connect_existing(db_path)) as conn:
        rows = conn.execute(
            "SELECT data FROM places WHERE LOWER(area) = LOWER(?) ORDER BY name",
            (area_name,),
        ).fetchall()
    return [Place.model_validate_json(row[0]) for row in rows]


def get_cost_assumptions(db_path: Path | str | None = None) -> CostAssumptions:
    """Return the CostAssumptions stored in the database."""
    with closing(_connect_existing(db_path)) as conn:
        row = conn.execute(
            "SELECT data FROM cost_assumptions WHERE id = 1"
        ).fetchone()
    if row is None:
        raise LookupError(
            "No cost assumptions found in database. Run 'python -m app.data.db' first."
        )
    return CostAssumptions.model_validate_json(row[0])


if __name__ == "__main__":
    counts = rebuild_db()
    print(
        f"Rebuilt {settings.database_path}: "
        f"{counts['areas']} areas, {counts['places']} places, cost assumptions loaded."
    )
