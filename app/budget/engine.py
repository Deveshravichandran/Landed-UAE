"""Budget engine — all money maths lives here.

Pure Python: no LLM, no network, no database. Same inputs always produce the
same outputs. All money values are whole AED (int); only runway months are float.
"""

from decimal import Decimal
import math

from pydantic import BaseModel, Field

from app.models import (
    Area,
    BreakdownKey,
    CostAssumptions,
    RoomType,
    RunwayOption,
    TransportMode,
    UserProfile,
)

DAYS_PER_MONTH: int = 30
MEALS_PER_DAY: int = 3
ALL_MEAL_OPTIONS: tuple[int, ...] = (0, 1, 2, 3)
ALL_TRANSPORT_MODES: tuple[TransportMode, ...] = ("public", "cab")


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


def _floor_tenths(usable_savings: int, monthly_cost: int) -> float:
    """Divide usable_savings by monthly_cost, floored to 1 decimal place."""
    return ((usable_savings * 10) // monthly_cost) / 10


def calculate_runway(
    savings_aed: int,
    one_time_costs: dict[str, int],
    monthly_total: tuple[int, int],
) -> tuple[float, float]:
    """Return (runway_min_months, runway_max_months), floored to 1 decimal.

    High monthly costs give runway_min_months; low costs give runway_max_months.
    Never negative: if one-time costs exceed savings, returns (0.0, 0.0).
    """
    if savings_aed < 0:
        raise ValueError("savings_aed cannot be negative")
    if any(cost < 0 for cost in one_time_costs.values()):
        raise ValueError("one_time_costs cannot contain negative values")

    monthly_low, monthly_high = monthly_total
    if monthly_low <= 0 or monthly_high <= 0:
        raise ValueError("Monthly costs must be greater than zero")
    if monthly_low > monthly_high:
        raise ValueError(
            f"monthly_low ({monthly_low}) cannot exceed monthly_high ({monthly_high})"
        )

    usable_savings = max(0, savings_aed - sum(one_time_costs.values()))
    runway_min = _floor_tenths(usable_savings, monthly_high)
    runway_max = _floor_tenths(usable_savings, monthly_low)
    return (runway_min, runway_max)


def calculate_runway_options(
    area: Area,
    room_type: RoomType,
    profile: UserProfile,
    one_time_costs: dict[str, int],
    assumptions: CostAssumptions,
) -> list[RunwayOption]:
    """Return runway for every meal/transport option when either preference is None."""
    if (
        profile.eats_out_meals_per_day is not None
        and profile.transport is not None
    ):
        return []

    meal_choices: tuple[int, ...] = (
        (profile.eats_out_meals_per_day,)
        if profile.eats_out_meals_per_day is not None
        else ALL_MEAL_OPTIONS
    )
    transport_choices: tuple[TransportMode, ...] = (
        (profile.transport,)
        if profile.transport is not None
        else ALL_TRANSPORT_MODES
    )

    options: list[RunwayOption] = []
    for meals_out in meal_choices:
        for transport in transport_choices:
            breakdown = calculate_monthly_breakdown(
                area=area,
                room_type=room_type,
                eats_out_meals_per_day=meals_out,
                transport=transport,
                assumptions=assumptions,
            )
            monthly_total = calculate_monthly_total(breakdown)
            runway_min, runway_max = calculate_runway(
                savings_aed=profile.savings_aed,
                one_time_costs=one_time_costs,
                monthly_total=monthly_total,
            )
            options.append(
                RunwayOption(
                    eats_out_meals_per_day=meals_out,
                    transport=transport,
                    runway_min_months=runway_min,
                    runway_max_months=runway_max,
                )
            )
    return options


class BudgetSummary(BaseModel):
    """All money fields calculated by the budget engine for one area and room."""

    area: str
    room_type: RoomType
    monthly_breakdown: dict[BreakdownKey, tuple[int, int]]
    runway_min_months: float = Field(ge=0)
    runway_max_months: float = Field(ge=0)
    runway_options: list[RunwayOption]
    daily_budget_aed: int | None = Field(default=None, ge=0)
    stay_affordable: bool | None = None
    one_time_costs: dict[str, int]


def calculate_daily_budget(
    area: Area,
    room_type: RoomType,
    profile: UserProfile,
    one_time_costs: dict[str, int],
    assumptions: CostAssumptions,
) -> tuple[int | None, bool | None]:
    """Return (daily_budget_aed, stay_affordable) for food + transport per day.

    Uses the highest rent, mobile and misc costs to stay conservative.
    Returns (None, None) when profile.months_wanted is None.
    """
    if room_type not in area.rent_monthly:
        raise ValueError(
            f"Area '{area.name}' has no rent data for room_type '{room_type}'"
        )
    if any(cost < 0 for cost in one_time_costs.values()):
        raise ValueError("one_time_costs cannot contain negative values")

    if profile.months_wanted is None:
        return (None, None)

    usable_savings = max(0, profile.savings_aed - sum(one_time_costs.values()))
    fixed_high = (
        area.rent_monthly[room_type][1]
        + assumptions.mobile_monthly[1]
        + assumptions.misc_monthly[1]
    )
    total_leftover = usable_savings - (fixed_high * profile.months_wanted)
    daily_budget_aed = max(
        0, total_leftover // (profile.months_wanted * DAYS_PER_MONTH)
    )

    if profile.eats_out_meals_per_day is not None:
        cheapest_food_low = calculate_food_cost(
            area.meal_cost, profile.eats_out_meals_per_day, assumptions
        )[0]
    else:
        cheapest_food_low = min(
            calculate_food_cost(area.meal_cost, meals, assumptions)[0]
            for meals in ALL_MEAL_OPTIONS
        )

    if profile.transport is not None:
        cheapest_transport_low = assumptions.transport_monthly[profile.transport][0]
    else:
        cheapest_transport_low = min(
            cost_range[0] for cost_range in assumptions.transport_monthly.values()
        )

    cheapest_monthly = cheapest_food_low + cheapest_transport_low
    stay_affordable = (daily_budget_aed * DAYS_PER_MONTH) >= cheapest_monthly
    return (daily_budget_aed, stay_affordable)


def calculate_budget(
    area: Area,
    room_type: RoomType,
    profile: UserProfile,
    one_time_costs: dict[str, int],
    assumptions: CostAssumptions,
) -> BudgetSummary:
    """Compute the complete budget summary for one area and room type."""
    if room_type not in area.rent_monthly:
        raise ValueError(
            f"Area '{area.name}' has no rent data for room_type '{room_type}'"
        )

    runway_options = calculate_runway_options(
        area=area,
        room_type=room_type,
        profile=profile,
        one_time_costs=one_time_costs,
        assumptions=assumptions,
    )

    if profile.eats_out_meals_per_day is not None:
        food_range = calculate_food_cost(
            area.meal_cost, profile.eats_out_meals_per_day, assumptions
        )
    else:
        all_foods = [
            calculate_food_cost(area.meal_cost, meals, assumptions)
            for meals in ALL_MEAL_OPTIONS
        ]
        food_range = (min(f[0] for f in all_foods), max(f[1] for f in all_foods))

    if profile.transport is not None:
        transport_range = assumptions.transport_monthly[profile.transport]
    else:
        all_transports = list(assumptions.transport_monthly.values())
        transport_range = (
            min(t[0] for t in all_transports),
            max(t[1] for t in all_transports),
        )

    monthly_breakdown: dict[BreakdownKey, tuple[int, int]] = {
        "rent": area.rent_monthly[room_type],
        "food": food_range,
        "transport": transport_range,
        "mobile": assumptions.mobile_monthly,
        "misc": assumptions.misc_monthly,
    }

    if runway_options:
        runway_min = min(opt.runway_min_months for opt in runway_options)
        runway_max = max(opt.runway_max_months for opt in runway_options)
    else:
        monthly_total = calculate_monthly_total(monthly_breakdown)
        runway_min, runway_max = calculate_runway(
            savings_aed=profile.savings_aed,
            one_time_costs=one_time_costs,
            monthly_total=monthly_total,
        )

    daily_budget_aed, stay_affordable = calculate_daily_budget(
        area=area,
        room_type=room_type,
        profile=profile,
        one_time_costs=one_time_costs,
        assumptions=assumptions,
    )

    return BudgetSummary(
        area=area.name,
        room_type=room_type,
        monthly_breakdown=monthly_breakdown,
        runway_min_months=runway_min,
        runway_max_months=runway_max,
        runway_options=runway_options,
        daily_budget_aed=daily_budget_aed,
        stay_affordable=stay_affordable,
        one_time_costs=dict(one_time_costs),
    )
