"""Unit tests for the LangChain tools in app/agent/tools.py.

Every test uses a temporary SQLite database built from tests/fixtures/ and
redirects settings.database_path with monkeypatch. No real DB or network calls.
"""

import json
from pathlib import Path
import shutil

from langchain_core.tools import BaseTool
import pytest

from app.agent.tools import calculate_runway, compare_areas, get_area
from app.budget.engine import calculate_budget
from app.config import settings
from app.data.db import get_area as db_get_area
from app.data.db import get_cost_assumptions, rebuild_db
from app.models import UserProfile

FIXTURES_DIR = Path(__file__).parent / "fixtures"

EXPECTED_PERMIT_CHECKLIST = (
    "Ask the landlord for the Dubai Municipality permit for shared housing. "
    "If they can't show one, the place may be unpermitted, and tenants can "
    "be evicted or fined."
)


@pytest.fixture
def fake_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Build a temporary DB from tests/fixtures/ and point settings at it."""
    db_file = tmp_path / "tools_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_file))
    rebuild_db(data_dir=FIXTURES_DIR)
    return db_file


def _build_db_with_alpha_overrides(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    deposit_aed: list[int] | None = None,
    extra_rent: dict[str, list[int]] | None = None,
) -> Path:
    """Copy tests/fixtures/, tweak Fake Alpha JSON, and rebuild into tmp_path."""
    data_copy = tmp_path / "data"
    shutil.copytree(FIXTURES_DIR, data_copy)

    alpha_path = data_copy / "areas" / "fake_alpha.json"
    alpha_data = json.loads(alpha_path.read_text(encoding="utf-8"))
    if deposit_aed is not None:
        alpha_data["deposit_aed"] = deposit_aed
    if extra_rent is not None:
        alpha_data["rent_monthly"].update(extra_rent)
    alpha_path.write_text(json.dumps(alpha_data), encoding="utf-8")

    db_file = tmp_path / "custom_tools_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_file))
    rebuild_db(data_dir=data_copy)
    return db_file


def test_tools_are_langchain_tools_with_docstrings() -> None:
    assert isinstance(get_area, BaseTool)
    assert isinstance(calculate_runway, BaseTool)
    assert isinstance(compare_areas, BaseTool)
    assert get_area.name == "get_area"
    assert calculate_runway.name == "calculate_runway"
    assert compare_areas.name == "compare_areas"
    assert get_area.description.strip() != ""
    assert calculate_runway.description.strip() != ""
    assert compare_areas.description.strip() != ""


def test_get_area_returns_plain_dict(fake_db: Path) -> None:
    result = get_area.invoke({"name": "Fake Alpha"})
    lower_result = get_area.invoke({"name": "fake alpha"})

    assert type(result) is dict
    assert result == lower_result
    assert result["name"] == "Fake Alpha"
    assert result["nearest_metro"] == "Fake Station A"
    assert result["rent_monthly"]["bed_space"] == [100, 200]
    assert result["meal_cost"] == [10, 20]


def test_get_area_unknown_returns_error_and_available_areas(fake_db: Path) -> None:
    result = get_area.invoke({"name": "Atlantis"})

    assert "error" in result
    assert "Atlantis" in result["error"]
    assert result["available_areas"] == ["Fake Alpha", "Fake Beta"]


def test_calculate_runway_matches_engine_directly_with_deposit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _build_db_with_alpha_overrides(tmp_path, monkeypatch, deposit_aed=[200, 300])

    result = calculate_runway.invoke(
        {
            "area": "Fake Alpha",
            "room_type": "partition",
            "savings_aed": 5000,
            "months_wanted": 3,
            "transport": "public",
            "eats_out_meals_per_day": 1,
        }
    )

    # Compare against calling the budget engine directly with high-end deposit (300)
    area_obj = db_get_area("Fake Alpha")
    assert area_obj is not None
    assumptions = get_cost_assumptions()
    profile = UserProfile(
        savings_aed=5000,
        months_wanted=3,
        room_type="partition",
        transport="public",
        eats_out_meals_per_day=1,
    )
    expected = calculate_budget(
        area=area_obj,
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 300},
        assumptions=assumptions,
    )

    assert type(result) is dict
    assert result["area"] == expected.area
    assert result["room_type"] == expected.room_type
    assert result["monthly_breakdown"] == expected.model_dump(mode="json")["monthly_breakdown"]
    assert result["runway_min_months"] == expected.runway_min_months
    assert result["runway_max_months"] == expected.runway_max_months
    assert result["daily_budget_aed"] == expected.daily_budget_aed
    assert result["stay_affordable"] == expected.stay_affordable
    assert result["one_time_costs"] == {"deposit": 300}
    assert "300" in result["deposit_note"]
    assert "high" in result["deposit_note"].lower()
    assert result["warnings"] == []


def test_calculate_runway_with_months_wanted_returns_daily_budget(
    fake_db: Path,
) -> None:
    result = calculate_runway.invoke(
        {
            "area": "Fake Alpha",
            "room_type": "bed_space",
            "savings_aed": 6000,
            "months_wanted": 3,
        }
    )

    area_obj = db_get_area("Fake Alpha")
    assert area_obj is not None
    expected = calculate_budget(
        area=area_obj,
        room_type="bed_space",
        profile=UserProfile(
            savings_aed=6000,
            months_wanted=3,
            room_type="bed_space",
        ),
        one_time_costs={"deposit": 0},
        assumptions=get_cost_assumptions(),
    )

    assert result["daily_budget_aed"] is not None
    assert type(result["daily_budget_aed"]) is int
    assert result["daily_budget_aed"] == expected.daily_budget_aed
    assert type(result["stay_affordable"]) is bool
    assert result["stay_affordable"] == expected.stay_affordable


def test_tool_outputs_are_plain_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _build_db_with_alpha_overrides(tmp_path, monkeypatch, deposit_aed=[200, 300])

    area_out = get_area.invoke({"name": "Fake Alpha"})
    runway_out = calculate_runway.invoke(
        {
            "area": "Fake Alpha",
            "room_type": "partition",
            "savings_aed": 5000,
            "months_wanted": 3,
        }
    )
    compare_out = compare_areas.invoke(
        {
            "room_type": "bed_space",
            "savings_aed": 5000,
            "months_wanted": 3,
            "work_hub": "Fake Hub",
        }
    )

    # Round-tripping through json.dumps/loads proves no tuples, dates, or Decimals remain
    assert json.loads(json.dumps(area_out)) == area_out
    assert json.loads(json.dumps(runway_out)) == runway_out
    assert json.loads(json.dumps(compare_out)) == compare_out


def test_calculate_runway_missing_deposit_uses_zero_and_warns(fake_db: Path) -> None:
    result = calculate_runway.invoke(
        {
            "area": "Fake Alpha",
            "room_type": "bed_space",
            "savings_aed": 5000,
            "months_wanted": 3,
            "transport": "public",
            "eats_out_meals_per_day": 1,
        }
    )

    area_obj = db_get_area("Fake Alpha")
    assert area_obj is not None
    assert area_obj.deposit_aed is None
    expected = calculate_budget(
        area=area_obj,
        room_type="bed_space",
        profile=UserProfile(
            savings_aed=5000,
            months_wanted=3,
            room_type="bed_space",
            transport="public",
            eats_out_meals_per_day=1,
        ),
        one_time_costs={"deposit": 0},
        assumptions=get_cost_assumptions(),
    )

    assert result["one_time_costs"] == {"deposit": 0}
    assert result["runway_min_months"] == expected.runway_min_months
    assert result["runway_max_months"] == expected.runway_max_months
    assert len(result["warnings"]) == 1
    assert "deposit" in result["warnings"][0].lower()
    assert "optimistic" in result["warnings"][0].lower()


def test_calculate_runway_with_defaults_returns_all_options(fake_db: Path) -> None:
    result = calculate_runway.invoke(
        {
            "area": "Fake Alpha",
            "room_type": "bed_space",
            "savings_aed": 5000,
        }
    )

    area_obj = db_get_area("Fake Alpha")
    assert area_obj is not None
    expected = calculate_budget(
        area=area_obj,
        room_type="bed_space",
        profile=UserProfile(savings_aed=5000, room_type="bed_space"),
        one_time_costs={"deposit": 0},
        assumptions=get_cost_assumptions(),
    )

    assert len(result["runway_options"]) == 8
    assert result["runway_min_months"] == expected.runway_min_months
    assert result["runway_max_months"] == expected.runway_max_months
    assert result["daily_budget_aed"] is None
    assert result["stay_affordable"] is None


@pytest.mark.parametrize("room_type", ["bed_space", "shared_room", "partition"])
def test_calculate_runway_includes_permit_checklist_for_shared_housing(
    fake_db: Path, room_type: str
) -> None:
    result = calculate_runway.invoke(
        {
            "area": "Fake Alpha",
            "room_type": room_type,
            "savings_aed": 5000,
        }
    )

    assert result["permit_checklist"] == EXPECTED_PERMIT_CHECKLIST


def test_calculate_runway_omits_permit_checklist_for_studio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _build_db_with_alpha_overrides(
        tmp_path, monkeypatch, extra_rent={"studio": [900, 1100]}
    )

    result = calculate_runway.invoke(
        {
            "area": "Fake Alpha",
            "room_type": "studio",
            "savings_aed": 10000,
        }
    )

    assert "error" not in result
    assert "permit_checklist" not in result


def test_calculate_runway_unknown_area_returns_error(fake_db: Path) -> None:
    result = calculate_runway.invoke(
        {
            "area": "Atlantis",
            "room_type": "bed_space",
            "savings_aed": 5000,
        }
    )

    assert "error" in result
    assert "Atlantis" in result["error"]
    assert result["available_areas"] == ["Fake Alpha", "Fake Beta"]


@pytest.mark.parametrize("bad_room_type", ["partition", "studio", "penthouse"])
def test_calculate_runway_unavailable_room_type_returns_error(
    fake_db: Path, bad_room_type: str
) -> None:
    # Fake Beta only has bed_space and shared_room
    result = calculate_runway.invoke(
        {
            "area": "Fake Beta",
            "room_type": bad_room_type,
            "savings_aed": 5000,
        }
    )

    assert "error" in result
    assert bad_room_type in result["error"]
    assert result["available_room_types"] == ["bed_space", "shared_room"]


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"savings_aed": -100},
        {"savings_aed": 5000, "months_wanted": 0},
        {"savings_aed": 5000, "transport": "helicopter"},
        {"savings_aed": 5000, "eats_out_meals_per_day": 5},
    ],
)
def test_calculate_runway_invalid_profile_input_returns_error(
    fake_db: Path, bad_kwargs: dict[str, object]
) -> None:
    payload = {"area": "Fake Alpha", "room_type": "bed_space", **bad_kwargs}

    result = calculate_runway.invoke(payload)

    assert "error" in result


def test_compare_areas_ranks_by_runway_min_and_matches_calculate_runway(
    fake_db: Path,
) -> None:
    result = compare_areas.invoke(
        {
            "room_type": "bed_space",
            "savings_aed": 5000,
            "months_wanted": 3,
            "transport": "public",
            "eats_out_meals_per_day": 1,
        }
    )

    # Fake Alpha has lower rent and meal cost than Fake Beta, so it ranks first
    assert [item["area"] for item in result["areas"]] == ["Fake Alpha", "Fake Beta"]
    assert result["areas"][0]["runway_min_months"] > result["areas"][1]["runway_min_months"]
    assert result["skipped"] == []
    assert result["permit_checklist"] == EXPECTED_PERMIT_CHECKLIST

    for item in result["areas"]:
        # Compact output: no full breakdown, runway_options, or repeated checklist
        assert "monthly_breakdown" not in item
        assert "runway_options" not in item
        assert "permit_checklist" not in item

        single = calculate_runway.invoke(
            {
                "area": item["area"],
                "room_type": "bed_space",
                "savings_aed": 5000,
                "months_wanted": 3,
                "transport": "public",
                "eats_out_meals_per_day": 1,
            }
        )
        assert item["runway_min_months"] == single["runway_min_months"]
        assert item["runway_max_months"] == single["runway_max_months"]
        assert item["monthly_total_aed"] == single["monthly_total_aed"]
        assert item["daily_budget_aed"] == single["daily_budget_aed"]
        assert item["warnings"] == single["warnings"]


def test_compare_areas_skips_areas_without_room_type(fake_db: Path) -> None:
    # Fake Alpha has partition; Fake Beta does not
    result = compare_areas.invoke(
        {
            "room_type": "partition",
            "savings_aed": 5000,
        }
    )

    assert [item["area"] for item in result["areas"]] == ["Fake Alpha"]
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["area"] == "Fake Beta"
    assert "partition" in result["skipped"][0]["reason"].lower()


def test_compare_areas_work_hub_case_insensitive_and_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_copy = tmp_path / "data"
    shutil.copytree(FIXTURES_DIR, data_copy)

    # Remove Fake Hub from Fake Beta so one area knows the hub and one doesn't
    beta_path = data_copy / "areas" / "fake_beta.json"
    beta_data = json.loads(beta_path.read_text(encoding="utf-8"))
    beta_data["commute_min"] = {}
    beta_path.write_text(json.dumps(beta_data), encoding="utf-8")

    db_file = tmp_path / "hub_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_file))
    rebuild_db(data_dir=data_copy)

    result = compare_areas.invoke(
        {
            "room_type": "bed_space",
            "savings_aed": 5000,
            "work_hub": "fake hub",  # lowercase to test case-insensitive match
        }
    )

    commute_by_area = {item["area"]: item["commute_min"] for item in result["areas"]}
    assert commute_by_area == {"Fake Alpha": 20, "Fake Beta": "unknown"}

    no_hub_result = compare_areas.invoke(
        {
            "room_type": "bed_space",
            "savings_aed": 5000,
        }
    )
    assert all(item["commute_min"] is None for item in no_hub_result["areas"])


def test_compare_areas_tie_breaks_by_runway_max_then_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_copy = tmp_path / "data"
    shutil.copytree(FIXTURES_DIR, data_copy)

    # All three areas share the same high cost -> identical runway_min_months (2.9).
    # Fake Zebra has a lower min rent -> higher runway_max_months (beats alphabetical).
    # Fake Alpha and Fake Beta tie on both min and max -> sorted alphabetically.
    def _write_area(filename: str, name: str, bed_space_range: list[int]) -> None:
        area_json = {
            "name": name,
            "nearest_metro": "Test Metro",
            "rent_monthly": {"bed_space": bed_space_range},
            "deposit_aed": [100, 100],
            "meal_cost": [10, 20],
            "grocery_level": "low",
            "commute_min": {"Fake Hub": 20},
            "notes": "FAKE TIE TEST DATA",
            "sources": ["FAKE FIXTURE, 2026-01-01"],
        }
        (data_copy / "areas" / filename).write_text(
            json.dumps(area_json), encoding="utf-8"
        )

    _write_area("fake_alpha.json", "Fake Alpha", [200, 300])
    _write_area("fake_beta.json", "Fake Beta", [200, 300])
    _write_area("fake_zebra.json", "Fake Zebra", [100, 300])

    db_file = tmp_path / "tie_test.db"
    monkeypatch.setattr(settings, "database_path", str(db_file))
    rebuild_db(data_dir=data_copy)

    result = compare_areas.invoke(
        {
            "room_type": "bed_space",
            "savings_aed": 5100,
            "transport": "public",
            "eats_out_meals_per_day": 0,
        }
    )

    areas = result["areas"]
    assert [item["area"] for item in areas] == [
        "Fake Zebra",
        "Fake Alpha",
        "Fake Beta",
    ]
    assert areas[0]["runway_min_months"] == areas[1]["runway_min_months"]
    assert areas[1]["runway_min_months"] == areas[2]["runway_min_months"]
    assert areas[0]["runway_max_months"] > areas[1]["runway_max_months"]
    assert areas[1]["runway_max_months"] == areas[2]["runway_max_months"]


def test_compare_areas_omits_permit_checklist_for_studio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _build_db_with_alpha_overrides(
        tmp_path, monkeypatch, extra_rent={"studio": [900, 1100]}
    )

    result = compare_areas.invoke(
        {
            "room_type": "studio",
            "savings_aed": 10000,
        }
    )

    assert "error" not in result
    assert "permit_checklist" not in result
    assert [item["area"] for item in result["areas"]] == ["Fake Alpha"]
    assert [item["area"] for item in result["skipped"]] == ["Fake Beta"]


@pytest.mark.parametrize("bad_room_type", ["studio", "penthouse"])
def test_compare_areas_no_matching_areas_returns_error(
    fake_db: Path, bad_room_type: str
) -> None:
    result = compare_areas.invoke(
        {
            "room_type": bad_room_type,
            "savings_aed": 5000,
        }
    )

    assert "error" in result
    assert bad_room_type in result["error"]
    assert result["available_room_types"] == ["bed_space", "partition", "shared_room"]


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"savings_aed": -100},
        {"savings_aed": 5000, "months_wanted": 0},
        {"savings_aed": 5000, "transport": "helicopter"},
        {"savings_aed": 5000, "eats_out_meals_per_day": 5},
    ],
)
def test_compare_areas_invalid_profile_input_returns_error(
    fake_db: Path, bad_kwargs: dict[str, object]
) -> None:
    payload = {"room_type": "bed_space", **bad_kwargs}

    result = compare_areas.invoke(payload)

    assert "error" in result
