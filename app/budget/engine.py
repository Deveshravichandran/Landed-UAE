"""Budget engine — all money maths lives here.

Pure Python: no LLM, no network, no database. Same inputs always produce the
same outputs. All money values are whole AED (int); only runway months are float.
"""

from decimal import Decimal
import math

from app.models import (
    Area,
    BreakdownKey,
    CostAssumptions,
    RoomType,
    TransportMode,
)

DAYS_PER_MONTH: int = 30
MEALS_PER_DAY: int = 3


def calculate_food_cost(
    meal_cost: tuple[int, int],
    eats_out_meals_per_day: int,
    assumptions: CostAssumptions,
) -> tuple[int, int]:
    """Return monthly (low, high) food cost in whole AED for 30 days."""
    if not 0 <= eats_out_meals_per_day <= MEALS_PER_DAY:
        raise ValueError(
            f"eats_out_meals_per_day must be between 0 and {MEALS_PER_DAY}, "
            f"got {eats_out_meals_per_day}"
        )

    home_meals_per_day = MEALS_PER_DAY - eats_out_meals_per_day
    buffer_multiplier = Decimal("1") + Decimal(str(assumptions.eat_out_buffer))

    eat_out_low = math.ceil(
        Decimal(eats_out_meals_per_day * meal_cost[0] * DAYS_PER_MONTH)
        * buffer_multiplier
    )
    eat_out_high = math.ceil(
        Decimal(eats_out_meals_per_day * meal_cost[1] * DAYS_PER_MONTH)
        * buffer_multiplier
    )

    home_low = home_meals_per_day * assumptions.home_meal_cost[0] * DAYS_PER_MONTH
    home_high = home_meals_per_day * assumptions.home_meal_cost[1] * DAYS_PER_MONTH

    return (eat_out_low + home_low, eat_out_high + home_high)


def calculate_monthly_breakdown(
    area: Area,
    room_type: RoomType,
    eats_out_meals_per_day: int,
    transport: TransportMode,
    assumptions: CostAssumptions,
) -> dict[BreakdownKey, tuple[int, int]]:
    """Return monthly (low, high) costs per category for one area and room type."""
    if room_type not in area.rent_monthly:
        raise ValueError(
            f"Area '{area.name}' has no rent data for room_type '{room_type}'"
        )

    food = calculate_food_cost(area.meal_cost, eats_out_meals_per_day, assumptions)

    return {
        "rent": area.rent_monthly[room_type],
        "food": food,
        "transport": assumptions.transport_monthly[transport],
        "mobile": assumptions.mobile_monthly,
        "misc": assumptions.misc_monthly,
    }


def calculate_monthly_total(
    breakdown: dict[BreakdownKey, tuple[int, int]],
) -> tuple[int, int]:
    """Sum a monthly breakdown into total (low, high) monthly cost in AED."""
    low = sum(cost_range[0] for cost_range in breakdown.values())
    high = sum(cost_range[1] for cost_range in breakdown.values())
    return (low, high)
