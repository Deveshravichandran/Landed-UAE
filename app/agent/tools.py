"""LangChain tools the agent can call. Each tool is a thin wrapper around real code.

Rules:
- Never do money maths here — call app.budget.engine.calculate_budget.
- Never crash on bad user input — return a plain dict with an 'error' key so
  the agent can recover and ask the user.
- Always attach the shared-housing permit checklist in code (never leave it to
  the LLM).
"""

from typing import Any, cast

from langchain_core.tools import tool
from pydantic import ValidationError

from app.budget.engine import calculate_budget, calculate_monthly_total
from app.data import db
from app.models import Area, CostAssumptions, RoomType, UserProfile

SHARED_HOUSING_ROOM_TYPES: frozenset[str] = frozenset(
    {"bed_space", "shared_room", "partition"}
)

PERMIT_CHECKLIST: str = (
    "Ask the landlord for the Dubai Municipality permit for shared housing. "
    "If they can't show one, the place may be unpermitted, and tenants can "
    "be evicted or fined."
)

UNKNOWN_DEPOSIT_WARNING: str = (
    "Deposit unknown for this area; the runway may be a little optimistic."
)


def _build_profile(
    savings_aed: int,
    months_wanted: int | None,
    room_type: RoomType | None,
    transport: str | None,
    eats_out_meals_per_day: int | None,
) -> UserProfile:
    """Build and validate a UserProfile from raw tool inputs."""
    normalized_transport = (
        transport.strip().lower() if transport is not None else None
    )
    return UserProfile.model_validate(
        {
            "savings_aed": savings_aed,
            "months_wanted": months_wanted,
            "room_type": room_type,
            "transport": normalized_transport,
            "eats_out_meals_per_day": eats_out_meals_per_day,
        }
    )


def _plan_for_area(
    area_obj: Area,
    room_type: RoomType,
    profile: UserProfile,
    assumptions: CostAssumptions,
) -> dict[str, Any]:
    """Run the budget engine for one area and attach deposit/permit metadata.

    Shared by calculate_runway and compare_areas so the deposit rule, warnings,
    and permit checklist always stay in sync.
    """
    warnings: list[str] = []
    if area_obj.deposit_aed is not None:
        deposit_high = area_obj.deposit_aed[1]
        one_time_costs = {"deposit": deposit_high}
        deposit_note = (
            f"Used the high end of {area_obj.name}'s deposit_aed "
            f"(AED {deposit_high}) as a safe one-time deposit estimate."
        )
    else:
        one_time_costs = {"deposit": 0}
        deposit_note = (
            f"No deposit_aed data for {area_obj.name}; used AED 0 as "
            f"one-time deposit."
        )
        warnings.append(UNKNOWN_DEPOSIT_WARNING)

    summary = calculate_budget(
        area=area_obj,
        room_type=room_type,
        profile=profile,
        one_time_costs=one_time_costs,
        assumptions=assumptions,
    )
    monthly_total = calculate_monthly_total(summary.monthly_breakdown)

    result: dict[str, Any] = summary.model_dump(mode="json")
    result["monthly_total_aed"] = list(monthly_total)
    result["deposit_note"] = deposit_note
    result["warnings"] = warnings
    if room_type in SHARED_HOUSING_ROOM_TYPES:
        result["permit_checklist"] = PERMIT_CHECKLIST
    return result


@tool
def get_area(name: str) -> dict[str, Any]:
    """Look up living costs, nearest metro, commute times, and notes for one Dubai area.

    Use this tool when the user asks about a specific neighbourhood (for example,
    'Karama' or 'Al Nahda') or when you need an area's typical rents and meal
    prices before planning.

    Args:
        name: Name of the Dubai area (case-insensitive, e.g. 'Karama').

    Returns:
        A plain JSON-ready dict with the area's details, or an error dict with
        'available_areas' if the area is not in the database.
    """
    area_obj = db.get_area(name.strip())
    if area_obj is None:
        available_areas = [a.name for a in db.list_areas()]
        return {
            "error": f"Area '{name}' not found.",
            "available_areas": available_areas,
        }
    return area_obj.model_dump(mode="json")


@tool
def calculate_runway(
    area: str,
    room_type: str,
    savings_aed: int,
    months_wanted: int | None = None,
    transport: str | None = None,
    eats_out_meals_per_day: int | None = None,
) -> dict[str, Any]:
    """Calculate monthly costs, budget runway (in months), and daily spending limit.

    Always use this tool for any budget or runway calculation — never calculate
    money figures yourself. If the user did not specify transport or how often
    they eat out, leave those arguments as None so the tool returns the runway
    for every option.

    Args:
        area: Dubai area name (case-insensitive, e.g. 'Karama').
        room_type: One of 'bed_space', 'shared_room', 'partition', or 'studio'.
        savings_aed: Total savings available in whole AED (must be >= 0).
        months_wanted: Target stay length in months (>= 1), or None if not given.
        transport: 'public' (metro/bus) or 'cab', or None to show both options.
        eats_out_meals_per_day: 0 to 3 meals eaten out per day, or None to show
            all options (0, 1, 2, 3).

    Returns:
        A plain JSON-ready dict with monthly_breakdown, monthly_total_aed,
        runway_min_months, runway_max_months, runway_options, daily_budget_aed,
        stay_affordable, one_time_costs, deposit_note, warnings, and
        permit_checklist (for shared housing). Returns an error dict if the
        area, room_type, or inputs are invalid.
    """
    area_obj = db.get_area(area.strip())
    if area_obj is None:
        available_areas = [a.name for a in db.list_areas()]
        return {
            "error": f"Area '{area}' not found.",
            "available_areas": available_areas,
        }

    normalized_room_type = room_type.strip().lower()
    if normalized_room_type not in area_obj.rent_monthly:
        return {
            "error": (
                f"Area '{area_obj.name}' has no rent data for "
                f"room_type '{room_type}'."
            ),
            "available_room_types": sorted(area_obj.rent_monthly.keys()),
        }

    valid_room_type = cast(RoomType, normalized_room_type)
    try:
        profile = _build_profile(
            savings_aed=savings_aed,
            months_wanted=months_wanted,
            room_type=valid_room_type,
            transport=transport,
            eats_out_meals_per_day=eats_out_meals_per_day,
        )
    except ValidationError as exc:
        return {"error": f"Invalid input: {exc}"}

    assumptions = db.get_cost_assumptions()
    return _plan_for_area(area_obj, valid_room_type, profile, assumptions)
