"""Unit tests for SQLite loading and queries in app/data/db.py."""

from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3

import pytest
from pydantic import ValidationError

from app.config import settings
import app.data.db as db_module
from app.data.db import (
    get_area,
    get_cost_assumptions,
    get_places_for_area,
    list_areas,
    rebuild_db,
)
from app.models import Area, CostAssumptions, Place

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def _copy_fixtures(dest: Path) -> Path:
    """Copy tests/fixtures into a temp folder so a test can safely edit files."""
    shutil.copytree(FIXTURES_DIR, dest)
    return dest


def test_rebuild_and_list_areas(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"

    counts = rebuild_db(data_dir=FIXTURES_DIR, db_path=db_file)
    areas = list_areas(db_path=db_file)

    assert counts == {"areas": 2, "places": 3}
    assert [area.name for area in areas] == ["Fake Alpha", "Fake Beta"]
    assert all(isinstance(area, Area) for area in areas)
    assert areas[0].rent_monthly["bed_space"] == (100, 200)
    assert areas[0].meal_cost == (10, 20)


def test_get_area_exact_case_insensitive_and_missing(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    rebuild_db(data_dir=FIXTURES_DIR, db_path=db_file)

    exact = get_area("Fake Alpha", db_path=db_file)
    lower = get_area("fake alpha", db_path=db_file)
    missing = get_area("Does Not Exist", db_path=db_file)

    assert exact is not None
    assert exact.name == "Fake Alpha"
    assert lower == exact
    assert missing is None


def test_get_places_for_area(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    rebuild_db(data_dir=FIXTURES_DIR, db_path=db_file)

    alpha_places = get_places_for_area("Fake Alpha", db_path=db_file)
    beta_places = get_places_for_area("fake beta", db_path=db_file)
    empty = get_places_for_area("No Such Area", db_path=db_file)

    assert [place.name for place in alpha_places] == ["Fake Biryani House", "Fake Mart"]
    assert all(isinstance(place, Place) for place in alpha_places)
    assert alpha_places[0].typical_meal_aed == (10, 20)
    assert alpha_places[1].typical_meal_aed is None
    assert [place.name for place in beta_places] == ["Fake Karak Cafe"]
    assert empty == []


def test_get_cost_assumptions(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"
    rebuild_db(data_dir=FIXTURES_DIR, db_path=db_file)

    assumptions = get_cost_assumptions(db_path=db_file)

    assert isinstance(assumptions, CostAssumptions)
    assert assumptions.transport_monthly == {"public": (100, 200), "cab": (500, 900)}
    assert assumptions.mobile_monthly == (50, 100)
    assert assumptions.misc_monthly == (100, 200)
    assert assumptions.home_meal_cost == (5, 10)
    assert assumptions.eat_out_buffer == 0.05


def test_rebuild_replaces_old_data(tmp_path: Path) -> None:
    data_copy = _copy_fixtures(tmp_path / "data")
    db_file = tmp_path / "test.db"

    rebuild_db(data_dir=data_copy, db_path=db_file)
    assert len(list_areas(db_path=db_file)) == 2

    (data_copy / "areas" / "fake_beta.json").unlink()
    (data_copy / "places" / "fake_beta.json").unlink()

    counts = rebuild_db(data_dir=data_copy, db_path=db_file)

    assert counts == {"areas": 1, "places": 2}
    assert [area.name for area in list_areas(db_path=db_file)] == ["Fake Alpha"]
    assert get_places_for_area("Fake Beta", db_path=db_file) == []


def test_place_with_unknown_area_is_rejected(tmp_path: Path) -> None:
    data_copy = _copy_fixtures(tmp_path / "data")
    db_file = tmp_path / "test.db"

    bad_place = [
        {
            "name": "Typo Diner",
            "area": "Karma",
            "kind": "restaurant",
            "typical_meal_aed": [10, 20],
            "lat": 25.0,
            "lon": 55.0,
            "source": "FAKE FIXTURE, 2026-01-01",
            "notes": None,
        }
    ]
    (data_copy / "places" / "typo.json").write_text(
        json.dumps(bad_place), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="Karma"):
        rebuild_db(data_dir=data_copy, db_path=db_file)

    assert not db_file.exists()


def test_invalid_area_json_rejected_without_corrupting_existing_db(
    tmp_path: Path,
) -> None:
    data_copy = _copy_fixtures(tmp_path / "data")
    db_file = tmp_path / "test.db"

    # First build succeeds
    rebuild_db(data_dir=data_copy, db_path=db_file)

    # Break one area file: low > high in meal_cost
    broken_area = json.loads(
        (data_copy / "areas" / "fake_alpha.json").read_text(encoding="utf-8")
    )
    broken_area["meal_cost"] = [50, 10]
    (data_copy / "areas" / "fake_alpha.json").write_text(
        json.dumps(broken_area), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="fake_alpha.json") as exc_info:
        rebuild_db(data_dir=data_copy, db_path=db_file)
    assert isinstance(exc_info.value.__cause__, ValidationError)

    # Previous valid DB contents are still intact
    assert [area.name for area in list_areas(db_path=db_file)] == [
        "Fake Alpha",
        "Fake Beta",
    ]


def test_invalid_places_json_includes_filename(tmp_path: Path) -> None:
    data_copy = _copy_fixtures(tmp_path / "data")
    db_file = tmp_path / "test.db"

    # Restaurant missing typical_meal_aed fails Place validation
    bad_places = [
        {
            "name": "No Price Cafe",
            "area": "Fake Alpha",
            "kind": "cafe",
            "typical_meal_aed": None,
            "lat": 25.0,
            "lon": 55.0,
            "source": "FAKE FIXTURE, 2026-01-01",
        }
    ]
    (data_copy / "places" / "broken_places.json").write_text(
        json.dumps(bad_places), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="broken_places.json") as exc_info:
        rebuild_db(data_dir=data_copy, db_path=db_file)
    assert isinstance(exc_info.value.__cause__, ValidationError)


def test_invalid_cost_assumptions_json_includes_filename(tmp_path: Path) -> None:
    data_copy = _copy_fixtures(tmp_path / "data")
    db_file = tmp_path / "test.db"

    bad_assumptions = json.loads(
        (data_copy / "cost_assumptions.json").read_text(encoding="utf-8")
    )
    bad_assumptions["mobile_monthly"] = [200, 50]  # low > high
    (data_copy / "cost_assumptions.json").write_text(
        json.dumps(bad_assumptions), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="cost_assumptions.json") as exc_info:
        rebuild_db(data_dir=data_copy, db_path=db_file)
    assert isinstance(exc_info.value.__cause__, ValidationError)


def test_rebuild_drops_and_recreates_outdated_schema(tmp_path: Path) -> None:
    db_file = tmp_path / "test.db"

    # Create a database with an outdated areas table schema
    with closing(sqlite3.connect(db_file)) as conn:
        conn.execute(
            "CREATE TABLE areas (name TEXT PRIMARY KEY, old_unused_column TEXT)"
        )
        conn.commit()

    rebuild_db(data_dir=FIXTURES_DIR, db_path=db_file)

    with closing(sqlite3.connect(db_file)) as conn:
        columns = [
            row[1] for row in conn.execute("PRAGMA table_info(areas)").fetchall()
        ]

    assert columns == ["name", "data"]
    assert [area.name for area in list_areas(db_path=db_file)] == [
        "Fake Alpha",
        "Fake Beta",
    ]


def test_failed_insert_leaves_existing_db_intact_and_cleans_temp_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "test.db"
    rebuild_db(data_dir=FIXTURES_DIR, db_path=db_file)

    def fail_after_creating_tables(
        temp_db: Path,
        areas: list[Area],
        places: list[Place],
        assumptions: CostAssumptions,
    ) -> None:
        with closing(sqlite3.connect(temp_db)) as conn:
            conn.executescript(db_module.SCHEMA_SQL)
        raise sqlite3.OperationalError("simulated insert failure")

    monkeypatch.setattr(db_module, "_write_database", fail_after_creating_tables)

    with pytest.raises(sqlite3.OperationalError, match="simulated insert failure"):
        rebuild_db(data_dir=FIXTURES_DIR, db_path=db_file)

    # Original database is untouched (not replaced with empty tables)
    assert [area.name for area in list_areas(db_path=db_file)] == [
        "Fake Alpha",
        "Fake Beta",
    ]
    assert len(get_places_for_area("Fake Alpha", db_path=db_file)) == 2
    assert get_cost_assumptions(db_path=db_file).eat_out_buffer == 0.05

    # Temporary file was cleaned up
    assert list(tmp_path.glob("*.tmp")) == []


def test_default_db_path_uses_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_db = tmp_path / "from_settings.db"
    monkeypatch.setattr(settings, "database_path", str(settings_db))

    rebuild_db(data_dir=FIXTURES_DIR)

    assert settings_db.is_file()
    assert [area.name for area in list_areas()] == ["Fake Alpha", "Fake Beta"]


def test_query_missing_database_raises_file_not_found(tmp_path: Path) -> None:
    missing_db = tmp_path / "does_not_exist.db"

    with pytest.raises(FileNotFoundError, match="python -m app.data.db"):
        list_areas(db_path=missing_db)

    assert not missing_db.exists()
