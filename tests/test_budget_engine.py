"""Unit tests for the budget engine (app/budget/engine.py).

Every expected answer is worked out by hand in a comment before the assertion.
"""

import pytest

from app.budget.engine import (
    calculate_food_cost,
    calculate_monthly_breakdown,
    calculate_monthly_total,
)
from app.models import Area, CostAssumptions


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
