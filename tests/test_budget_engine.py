"""Unit tests for the budget engine (app/budget/engine.py).

Every expected answer is worked out by hand in a comment before the assertion.
"""

import pytest

from app.budget.engine import (
    calculate_budget,
    calculate_daily_budget,
    calculate_food_cost,
    calculate_monthly_breakdown,
    calculate_monthly_total,
    calculate_runway,
    calculate_runway_options,
)
from app.models import Area, CostAssumptions, RunwayOption, UserProfile


def _sample_assumptions() -> CostAssumptions:
    return CostAssumptions(
        transport_monthly={"public": (300, 400), "cab": (1200, 1800)},
        mobile_monthly=(100, 150),
        misc_monthly=(300, 500),
        home_meal_cost=(8, 12),
        eat_out_buffer=0.05,
    )


def _sample_area() -> Area:
    return Area(
        name="Al Karama",
        nearest_metro="ADCB",
        rent_monthly={"partition": (1400, 1800)},
        meal_cost=(20, 30),
        grocery_level="low",
        commute_min={"DIFC": 15},
        notes="Example area for unit tests.",
        sources=["test fixture, 2026-12-16"],
    )


def test_food_cost_two_meals_out() -> None:
    # 2 meals out, 1 meal at home, 30 days, 5% buffer on eating out:
    # Low:  (2 * 20 * 30) * 1.05 + (1 * 8 * 30)  = 1260 + 240 = 1500
    # High: (2 * 30 * 30) * 1.05 + (1 * 12 * 30) = 1890 + 360 = 2250
    result = calculate_food_cost((20, 30), 2, _sample_assumptions())
    assert result == (1500, 2250)


def test_food_cost_zero_and_three_meals_out() -> None:
    assumptions = _sample_assumptions()

    # 0 meals out, 3 meals at home:
    # Low:  0 + (3 * 8 * 30)  = 720
    # High: 0 + (3 * 12 * 30) = 1080
    assert calculate_food_cost((20, 30), 0, assumptions) == (720, 1080)

    # 3 meals out, 0 meals at home:
    # Low:  (3 * 20 * 30) * 1.05 = 1800 * 1.05 = 1890
    # High: (3 * 30 * 30) * 1.05 = 2700 * 1.05 = 2835
    assert calculate_food_cost((20, 30), 3, assumptions) == (1890, 2835)


def test_food_cost_rounds_buffer_up_cleanly() -> None:
    assumptions = CostAssumptions(
        transport_monthly={"public": (300, 400), "cab": (1200, 1800)},
        mobile_monthly=(100, 150),
        misc_monthly=(300, 500),
        home_meal_cost=(0, 0),
        eat_out_buffer=0.05,
    )

    # 1 meal out at AED 25 -> 25 * 30 = 750; 750 * 1.05 = 787.5 -> ceil = 788
    # 1 meal out at AED 14 -> 14 * 30 = 420; 420 * 1.05 = 441.0 -> exact 441
    # We use Decimal so the buffer maths is exact and doesn't depend on float rounding.
    assert calculate_food_cost((14, 25), 1, assumptions) == (441, 788)


def test_food_cost_rejects_invalid_meals_out() -> None:
    assumptions = _sample_assumptions()
    with pytest.raises(ValueError):
        calculate_food_cost((20, 30), -1, assumptions)
    with pytest.raises(ValueError):
        calculate_food_cost((20, 30), 4, assumptions)


def test_monthly_breakdown_and_total() -> None:
    # Area: partition rent (1400, 1800), meal_cost (20, 30)
    # 2 meals out + public transport:
    #   rent:      (1400, 1800)
    #   food:      (1500, 2250)
    #   transport: (300, 400)
    #   mobile:    (100, 150)
    #   misc:      (300, 500)
    # Total low:  1400 + 1500 + 300 + 100 + 300 = 3600
    # Total high: 1800 + 2250 + 400 + 150 + 500 = 5100
    breakdown = calculate_monthly_breakdown(
        area=_sample_area(),
        room_type="partition",
        eats_out_meals_per_day=2,
        transport="public",
        assumptions=_sample_assumptions(),
    )
    assert breakdown == {
        "rent": (1400, 1800),
        "food": (1500, 2250),
        "transport": (300, 400),
        "mobile": (100, 150),
        "misc": (300, 500),
    }
    assert calculate_monthly_total(breakdown) == (3600, 5100)


def test_monthly_breakdown_rejects_missing_room_type() -> None:
    with pytest.raises(ValueError):
        calculate_monthly_breakdown(
            area=_sample_area(),
            room_type="studio",
            eats_out_meals_per_day=2,
            transport="public",
            assumptions=_sample_assumptions(),
        )


def test_runway_worked_example() -> None:
    # Savings = 17,000; one-time = 500 + 500 = 1,000 -> usable = 16,000
    # Monthly total = (3600, 5100)
    # Min (high cost): 16,000 / 5,100 = 3.137... -> floored to 3.1
    # Max (low cost):  16,000 / 3,600 = 4.444... -> floored to 4.4
    result = calculate_runway(
        savings_aed=17000,
        one_time_costs={"deposit": 500, "setup": 500},
        monthly_total=(3600, 5100),
    )
    assert result == (3.1, 4.4)


def test_runway_floors_down_never_rounds_up() -> None:
    # Usable = 16,000; monthly total = (4890, 7085)
    # 16,000 / 7,085 = 2.258... -> must floor to 2.2 (NOT 2.3)
    # 16,000 / 4,890 = 3.271... -> must floor to 3.2 (NOT 3.3)
    result = calculate_runway(
        savings_aed=16000,
        one_time_costs={},
        monthly_total=(4890, 7085),
    )
    assert result == (2.2, 3.2)


def test_runway_partial_month_and_zero_floor() -> None:
    # Partial month: usable = 2,000 - 500 = 1,500; monthly = (3000, 4000)
    # 1,500 / 4,000 = 0.375 -> 0.3; 1,500 / 3,000 = 0.5 -> 0.5
    assert calculate_runway(2000, {"deposit": 500}, (3000, 4000)) == (0.3, 0.5)

    # One-time costs larger than savings: usable clamps to 0 -> (0.0, 0.0)
    assert calculate_runway(800, {"deposit": 1000}, (3000, 4000)) == (0.0, 0.0)


def test_runway_rejects_zero_monthly_cost() -> None:
    with pytest.raises(ValueError):
        calculate_runway(17000, {}, (0, 1000))


def test_runway_options_empty_when_both_preferences_given() -> None:
    profile = UserProfile(
        savings_aed=17000,
        eats_out_meals_per_day=2,
        transport="public",
    )
    options = calculate_runway_options(
        area=_sample_area(),
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    )
    assert options == []


def test_runway_options_when_food_is_none() -> None:
    # Usable = 16,000; transport fixed to "public" -> 4 options (0..3 meals out)
    # 0 meals: total (2820, 3930) -> (4.0, 5.6)
    # 1 meal:  total (3210, 4515) -> (3.5, 4.9)
    # 2 meals: total (3600, 5100) -> (3.1, 4.4)
    # 3 meals: total (3990, 5685) -> (2.8, 4.0)
    profile = UserProfile(
        savings_aed=17000,
        eats_out_meals_per_day=None,
        transport="public",
    )
    options = calculate_runway_options(
        area=_sample_area(),
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    )
    assert options == [
        RunwayOption(
            eats_out_meals_per_day=0,
            transport="public",
            runway_min_months=4.0,
            runway_max_months=5.6,
        ),
        RunwayOption(
            eats_out_meals_per_day=1,
            transport="public",
            runway_min_months=3.5,
            runway_max_months=4.9,
        ),
        RunwayOption(
            eats_out_meals_per_day=2,
            transport="public",
            runway_min_months=3.1,
            runway_max_months=4.4,
        ),
        RunwayOption(
            eats_out_meals_per_day=3,
            transport="public",
            runway_min_months=2.8,
            runway_max_months=4.0,
        ),
    ]


def test_runway_options_when_transport_is_none() -> None:
    # Usable = 16,000; 2 meals out fixed -> 2 options ("public", "cab")
    # public: total (3600, 5100) -> (3.1, 4.4)
    # cab:    total (4500, 6500) -> 16,000/6,500 = 2.46 -> 2.4; 16,000/4,500 = 3.55 -> 3.5
    profile = UserProfile(
        savings_aed=17000,
        eats_out_meals_per_day=2,
        transport=None,
    )
    options = calculate_runway_options(
        area=_sample_area(),
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    )
    assert options == [
        RunwayOption(
            eats_out_meals_per_day=2,
            transport="public",
            runway_min_months=3.1,
            runway_max_months=4.4,
        ),
        RunwayOption(
            eats_out_meals_per_day=2,
            transport="cab",
            runway_min_months=2.4,
            runway_max_months=3.5,
        ),
    ]


def test_runway_options_when_both_are_none() -> None:
    # Both None -> 4 meals * 2 transport modes = 8 combinations
    # Cheapest (0 meals + public): (4.0, 5.6)
    # Most expensive (3 meals + cab): (2.2, 3.2)
    profile = UserProfile(
        savings_aed=17000,
        eats_out_meals_per_day=None,
        transport=None,
    )
    options = calculate_runway_options(
        area=_sample_area(),
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    )
    assert len(options) == 8
    assert options[0] == RunwayOption(
        eats_out_meals_per_day=0,
        transport="public",
        runway_min_months=4.0,
        runway_max_months=5.6,
    )
    assert options[-1] == RunwayOption(
        eats_out_meals_per_day=3,
        transport="cab",
        runway_min_months=2.2,
        runway_max_months=3.2,
    )


def test_daily_budget_none_when_months_wanted_is_none() -> None:
    profile = UserProfile(
        savings_aed=17000,
        months_wanted=None,
        eats_out_meals_per_day=2,
        transport="public",
    )
    daily_budget, affordable = calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    )
    assert daily_budget is None
    assert affordable is None


def test_daily_budget_worked_example_and_affordability() -> None:
    # Usable = 17,000 - 1,000 = 16,000; months_wanted = 4 (120 days)
    # Fixed high = 1,800 (rent) + 150 (mobile) + 500 (misc) = 2,450 / month
    # Leftover over 4 months = 16,000 - (2,450 * 4) = 6,200
    # Daily budget = 6,200 // 120 = 51 AED/day
    #
    # At 2 meals out + public: cheapest food+transport = 1,500 + 300 = 1,800/mo
    #   51 * 30 = 1,530 < 1,800 -> stay_affordable = False
    two_meals_profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=2,
        transport="public",
    )
    assert calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=two_meals_profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    ) == (51, False)

    # At 0 meals out + public: cheapest food+transport = 720 + 300 = 1,020/mo
    #   51 * 30 = 1,530 >= 1,020 -> stay_affordable = True
    home_cooked_profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=0,
        transport="public",
    )
    assert calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=home_cooked_profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    ) == (51, True)


def test_daily_budget_with_one_missing_preference_respects_given_one() -> None:
    # eats_out=2 is given (food_low = 1,500), transport is None (cheapest = 300)
    # Cheapest monthly food+transport = 1,500 + 300 = 1,800
    # Usable = 16,000 -> daily_budget = 51; 51 * 30 = 1,530 < 1,800 -> False
    food_given_profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=2,
        transport=None,
    )
    assert calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=food_given_profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    ) == (51, False)

    # eats_out is None (cheapest food_low = 720), transport="cab" is given (1,200)
    # Cheapest monthly = 720 + 1,200 = 1,920; 51 * 30 = 1,530 < 1,920 -> False
    cab_given_profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=None,
        transport="cab",
    )
    assert calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=cab_given_profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    ) == (51, False)


def test_daily_budget_with_both_missing_and_cost_based_cheapest_transport() -> None:
    # Both None -> cheapest food (720) + cheapest transport (300) = 1,020
    # Usable = 16,000 -> daily_budget = 51; 51 * 30 = 1,530 >= 1,020 -> True
    both_none_profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=None,
        transport=None,
    )
    assert calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=both_none_profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    ) == (51, True)

    # Savings too low to even cover fixed costs over 4 months:
    # Usable = 10,000 - 1,000 = 9,000; fixed_high * 4 = 9,800 -> leftover = -800 -> 0
    # 0 * 30 < 1,020 -> (0, False)
    low_savings_profile = UserProfile(
        savings_aed=10000,
        months_wanted=4,
        eats_out_meals_per_day=None,
        transport=None,
    )
    assert calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=low_savings_profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    ) == (0, False)

    # Cheapest transport is picked by cost, not by hardcoding "public":
    # public=(900, 1000), cab=(200, 300), eats_out=0 (food_low = 720), transport=None
    # If "public" were hardcoded: 720 + 900 = 1,620 > 1,530 (False)
    # Comparing costs picks cab (200): 720 + 200 = 920 <= 1,530 (True)
    cheaper_cab_assumptions = CostAssumptions(
        transport_monthly={"public": (900, 1000), "cab": (200, 300)},
        mobile_monthly=(100, 150),
        misc_monthly=(300, 500),
        home_meal_cost=(8, 12),
        eat_out_buffer=0.05,
    )
    cheaper_cab_profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=0,
        transport=None,
    )
    assert calculate_daily_budget(
        area=_sample_area(),
        room_type="partition",
        profile=cheaper_cab_profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=cheaper_cab_assumptions,
    ) == (51, True)


def test_calculate_budget_with_preferences() -> None:
    # Full worked example: savings 17,000, one-time 1,000, 4 months, 2 meals out, public
    profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=2,
        transport="public",
    )
    summary = calculate_budget(
        area=_sample_area(),
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    )
    assert summary.area == "Al Karama"
    assert summary.room_type == "partition"
    assert summary.monthly_breakdown == {
        "rent": (1400, 1800),
        "food": (1500, 2250),
        "transport": (300, 400),
        "mobile": (100, 150),
        "misc": (300, 500),
    }
    assert summary.runway_min_months == 3.1
    assert summary.runway_max_months == 4.4
    assert summary.runway_options == []
    assert summary.daily_budget_aed == 51
    assert summary.stay_affordable is False


def test_calculate_budget_when_preferences_are_none() -> None:
    # Both food and transport are None:
    #   food range spans 0 meals low (720) to 3 meals high (2,835)
    #   transport range spans public low (300) to cab high (1,800)
    #   overall runway spans worst option (2.2) to best option (5.6)
    #   daily_budget = 51, stay_affordable = True (compared against 0 meals + public)
    profile = UserProfile(
        savings_aed=17000,
        months_wanted=4,
        eats_out_meals_per_day=None,
        transport=None,
    )
    summary = calculate_budget(
        area=_sample_area(),
        room_type="partition",
        profile=profile,
        one_time_costs={"deposit": 500, "setup": 500},
        assumptions=_sample_assumptions(),
    )
    assert summary.monthly_breakdown == {
        "rent": (1400, 1800),
        "food": (720, 2835),
        "transport": (300, 1800),
        "mobile": (100, 150),
        "misc": (300, 500),
    }
    assert summary.runway_min_months == 2.2
    assert summary.runway_max_months == 5.6
    assert len(summary.runway_options) == 8
    assert summary.daily_budget_aed == 51
    assert summary.stay_affordable is True
