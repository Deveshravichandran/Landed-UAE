"""Unit tests for the Pydantic models in app/models.py."""

from typing import Any

import pytest
from pydantic import ValidationError

from app.models import (
    Area,
    CostAssumptions,
    Place,
    Plan,
    RunwayOption,
    UserProfile,
)


def _sample_area_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name": "Al Karama",
        "nearest_metro": "ADCB",
        "rent_monthly": {
            "bed_space": (600, 900),
            "partition": (900, 1200),
            "shared_room": (1500, 2200),
            "studio": (3500, 4500),
        },
        "meal_cost": (15, 25),
        "grocery_level": "low",
        "commute_min": {"Internet City": 30, "DIFC": 15},
        "notes": "Lively, walkable, lots of budget food.",
        "sources": ["in person, Karama, 2026-12-10"],
    }
    data.update(overrides)
    return data


def _sample_place_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name": "Ravi Restaurant",
        "area": "Al Karama",
        "kind": "restaurant",
        "typical_meal_aed": (25, 50),
        "lat": 25.242,
        "lon": 55.304,
        "source": "in person, Karama, 2026-12-10",
    }
    data.update(overrides)
    return data


def _sample_plan_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "area": "Al Karama",
        "room_type": "partition",
        "monthly_breakdown": {
            "rent": (900, 1200),
            "food": (600, 900),
            "transport": (200, 350),
            "mobile": (50, 100),
            "misc": (200, 300),
        },
        "runway_min_months": 4.2,
        "runway_max_months": 6.1,
        "runway_options": [
            RunwayOption(
                eats_out_meals_per_day=2,
                transport="public",
                runway_min_months=4.2,
                runway_max_months=6.1,
            )
        ],
        "daily_budget_aed": 45,
        "one_time_costs": {"deposit": 500},
        "listing_links": ["https://example.com/search"],
        "places": [Place(**_sample_place_data())],
        "tips": ["Ask the landlord for the Dubai Municipality permit."],
    }
    data.update(overrides)
    return data


def test_place_rejects_swapped_coordinates() -> None:
    with pytest.raises(ValidationError):
        Place(**_sample_place_data(lat=55.304, lon=25.242))


def test_restaurant_without_meal_price_fails() -> None:
    with pytest.raises(ValidationError):
        Place(**_sample_place_data(kind="restaurant", typical_meal_aed=None))


def test_supermarket_without_meal_price_passes() -> None:
    place = Place(**_sample_place_data(kind="supermarket", typical_meal_aed=None))
    assert place.typical_meal_aed is None


def test_place_accepts_valid_meal_range() -> None:
    place = Place(**_sample_place_data(typical_meal_aed=(25, 50)))
    assert place.typical_meal_aed == (25, 50)
    assert place.notes is None


def test_place_rejects_backwards_meal_range() -> None:
    with pytest.raises(ValidationError):
        Place(**_sample_place_data(typical_meal_aed=(50, 25)))


def test_place_accepts_optional_notes() -> None:
    place = Place(**_sample_place_data(notes="menu excludes VAT"))
    assert place.notes == "menu excludes VAT"


def test_partition_is_allowed() -> None:
    area = Area(**_sample_area_data())
    profile = UserProfile(savings_aed=17000, room_type="partition")
    plan = Plan(**_sample_plan_data(room_type="partition"))

    assert "partition" in area.rent_monthly
    assert profile.room_type == "partition"
    assert plan.room_type == "partition"


def test_unknown_room_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        UserProfile(savings_aed=17000, room_type="penthouse")  # type: ignore[arg-type]

    with pytest.raises(ValidationError):
        Area(**_sample_area_data(rent_monthly={"studo": (3000, 4000)}))

    with pytest.raises(ValidationError):
        Plan(**_sample_plan_data(room_type="villa"))


def test_backwards_ranges_are_rejected() -> None:
    with pytest.raises(ValidationError):
        Area(**_sample_area_data(meal_cost=(30, 15)))

    with pytest.raises(ValidationError):
        Area(**_sample_area_data(rent_monthly={"partition": (1200, 900)}))

    with pytest.raises(ValidationError):
        Area(**_sample_area_data(deposit_aed=(500, 300)))

    with pytest.raises(ValidationError):
        Area(**_sample_area_data(deposit_aed=(-100, 300)))

    bad_breakdown = _sample_plan_data()["monthly_breakdown"]
    bad_breakdown["rent"] = (1200, 900)
    with pytest.raises(ValidationError):
        Plan(**_sample_plan_data(monthly_breakdown=bad_breakdown))

    with pytest.raises(ValidationError):
        Plan(**_sample_plan_data(runway_min_months=6.0, runway_max_months=4.0))


def test_area_deposit_is_optional_and_validated() -> None:
    without_deposit = Area(**_sample_area_data())
    with_deposit = Area(**_sample_area_data(deposit_aed=(300, 500)))

    assert without_deposit.deposit_aed is None
    assert with_deposit.deposit_aed == (300, 500)


def test_area_listing_ids_optional_and_positive_only() -> None:
    without_ids = Area(**_sample_area_data())
    with_ids = Area(
        **_sample_area_data(
            dubizzle_neighborhood_id=97,
            propertyfinder_location_id=19,
        )
    )

    assert without_ids.dubizzle_neighborhood_id is None
    assert without_ids.propertyfinder_location_id is None
    assert with_ids.dubizzle_neighborhood_id == 97
    assert with_ids.propertyfinder_location_id == 19

    for bad_id in (0, -1):
        with pytest.raises(ValidationError):
            Area(**_sample_area_data(dubizzle_neighborhood_id=bad_id))
        with pytest.raises(ValidationError):
            Area(**_sample_area_data(propertyfinder_location_id=bad_id))


def test_area_metro_coords_optional_paired_and_in_uae_bounds() -> None:
    without_coords = Area(**_sample_area_data())
    with_coords = Area(
        **_sample_area_data(metro_lat=25.244475, metro_lon=55.298151)
    )

    assert without_coords.metro_lat is None
    assert without_coords.metro_lon is None
    assert with_coords.metro_lat == 25.244475
    assert with_coords.metro_lon == 55.298151

    # Setting only one coordinate is rejected
    with pytest.raises(ValidationError):
        Area(**_sample_area_data(metro_lat=25.244475))
    with pytest.raises(ValidationError):
        Area(**_sample_area_data(metro_lon=55.298151))

    # Swapped lat/lon (out of UAE bounds) is rejected
    with pytest.raises(ValidationError):
        Area(**_sample_area_data(metro_lat=55.298151, metro_lon=25.244475))


def test_eats_out_above_three_is_rejected() -> None:
    with pytest.raises(ValidationError):
        UserProfile(savings_aed=17000, eats_out_meals_per_day=4)


def test_profile_with_only_savings() -> None:
    profile = UserProfile(savings_aed=17000)

    assert profile.savings_aed == 17000
    assert profile.visa_end is None
    assert profile.months_wanted is None
    assert profile.room_type is None
    assert profile.transport is None
    assert profile.eats_out_meals_per_day is None
    assert profile.near_metro is True


def test_plan_monthly_breakdown_requires_fixed_keys() -> None:
    missing_misc = {
        k: v
        for k, v in _sample_plan_data()["monthly_breakdown"].items()
        if k != "misc"
    }
    with pytest.raises(ValidationError):
        Plan(**_sample_plan_data(monthly_breakdown=missing_misc))

    extra_key = {**_sample_plan_data()["monthly_breakdown"], "wifi": (100, 200)}
    with pytest.raises(ValidationError):
        Plan(**_sample_plan_data(monthly_breakdown=extra_key))


def test_negative_commute_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Area(**_sample_area_data(commute_min={"DIFC": -5}))


def _sample_cost_assumptions_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "transport_monthly": {"public": (300, 400), "cab": (1200, 1800)},
        "mobile_monthly": (100, 150),
        "misc_monthly": (300, 500),
        "home_meal_cost": (8, 12),
    }
    data.update(overrides)
    return data


def test_cost_assumptions_valid_and_default_buffer() -> None:
    assumptions = CostAssumptions(**_sample_cost_assumptions_data())
    assert assumptions.eat_out_buffer == 0.05


def test_cost_assumptions_requires_both_transport_modes() -> None:
    with pytest.raises(ValidationError):
        CostAssumptions(
            **_sample_cost_assumptions_data(
                transport_monthly={"public": (300, 400)}
            )
        )


def test_cost_assumptions_rejects_bad_ranges_and_negative_buffer() -> None:
    with pytest.raises(ValidationError):
        CostAssumptions(**_sample_cost_assumptions_data(mobile_monthly=(200, 100)))

    with pytest.raises(ValidationError):
        CostAssumptions(**_sample_cost_assumptions_data(eat_out_buffer=-0.05))


def test_plan_allows_optional_daily_budget_and_stay_affordable() -> None:
    plan = Plan(
        **_sample_plan_data(daily_budget_aed=None, stay_affordable=None)
    )
    assert plan.daily_budget_aed is None
    assert plan.stay_affordable is None

    unaffordable = Plan(
        **_sample_plan_data(daily_budget_aed=20, stay_affordable=False)
    )
    assert unaffordable.stay_affordable is False
