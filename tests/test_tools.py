"""Unit tests for the LangChain tools in app/agent/tools.py.

Every test uses a temporary SQLite database built from tests/fixtures/ and
redirects settings.database_path with monkeypatch. No real DB or network calls.
"""

import json
from pathlib import Path
import shutil

from langchain_core.tools import BaseTool
import pytest

from app.agent.tools import calculate_runway, get_area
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
    assert get_area.name == "get_area"
    assert calculate_runway.name == "calculate_runway"
    assert get_area.description.strip() != ""
    assert calculate_runway.description.strip() != ""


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

    # Round-tripping through json.dumps/loads proves no tuples, dates, or Decimals remain
    assert json.loads(json.dumps(area_out)) == area_out
    assert json.loads(json.dumps(runway_out)) == runway_out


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
