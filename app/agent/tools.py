"""LangChain tools the agent can call. Each tool is a thin wrapper around real code.

Rules:
- Never do money maths here — call app.budget.engine.calculate_budget.
- Never crash on bad user input — return a plain dict with an 'error' key so
  the agent can recover and ask the user.
- Always attach the shared-housing permit checklist in code (never leave it to
  the LLM).
"""

from typing import Any, cast
from urllib.parse import urlencode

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

DUBIZZLE_SHARED_BASE_URL: str = (
    "https://dubai.dubizzle.com/en/property-for-rent/rooms-for-rent-flatmates/"
)

PROPERTYFINDER_SEARCH_BASE_URL: str = (
    "https://www.propertyfinder.ae/en/search"
)

SHARED_HOUSING_LISTING_NOTE: str = (
    "This app only links to search pages and cannot check whether a specific "
    "listing is permitted."
)

STUDIO_YEARLY_RENT_NOTE: str = (
    "Many studios are listed with yearly rent; try the yearly filter on the "
    "site too."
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


def _lookup_commute(
    commute_min: dict[str, int], work_hub: str | None
) -> int | str | None:
    """Return commute minutes for work_hub (case-insensitive), 'unknown', or None."""
    if work_hub is None or not work_hub.strip():
        return None
    target = work_hub.strip().lower()
    for hub, minutes in commute_min.items():
        if hub.strip().lower() == target:
            return minutes
    return "unknown"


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


@tool
def compare_areas(
    room_type: str,
    savings_aed: int,
    months_wanted: int | None = None,
    transport: str | None = None,
    eats_out_meals_per_day: int | None = None,
    work_hub: str | None = None,
) -> dict[str, Any]:
    """Compare all Dubai areas for a given room type and budget, ranked safest first.

    Use this tool when the user wants to see which neighbourhoods stretch their
    savings the furthest before picking one to inspect in detail with
    calculate_runway. Areas are ranked by runway_min_months (highest first),
    with ties broken by runway_max_months (highest first) and then area name.

    Args:
        room_type: One of 'bed_space', 'shared_room', 'partition', or 'studio'.
        savings_aed: Total savings available in whole AED (must be >= 0).
        months_wanted: Target stay length in months (>= 1), or None if not given.
        transport: 'public' (metro/bus) or 'cab', or None to show both options.
        eats_out_meals_per_day: 0 to 3 meals eaten out per day, or None to show
            all options (0, 1, 2, 3).
        work_hub: Optional job hub name (e.g. 'DIFC', 'Internet City'), matched
            case-insensitively to show commute minutes (or 'unknown').

    Returns:
        A compact plain JSON-ready dict with ranked 'areas', 'skipped' areas
        that lack rent data for room_type, and 'permit_checklist' once at the
        top level for shared housing. Returns an error dict if inputs are
        invalid or no area supports room_type.
    """
    try:
        base_profile = _build_profile(
            savings_aed=savings_aed,
            months_wanted=months_wanted,
            room_type=None,
            transport=transport,
            eats_out_meals_per_day=eats_out_meals_per_day,
        )
    except ValidationError as exc:
        return {"error": f"Invalid input: {exc}"}

    normalized_room_type = room_type.strip().lower()
    areas = db.list_areas()
    assumptions = db.get_cost_assumptions()

    ranked: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    permit_checklist: str | None = None

    for area_obj in areas:
        if normalized_room_type not in area_obj.rent_monthly:
            skipped.append(
                {
                    "area": area_obj.name,
                    "reason": f"No rent data for room_type '{room_type}'.",
                }
            )
            continue

        valid_room_type = cast(RoomType, normalized_room_type)
        area_profile = base_profile.model_copy(update={"room_type": valid_room_type})
        plan = _plan_for_area(area_obj, valid_room_type, area_profile, assumptions)
        if permit_checklist is None and "permit_checklist" in plan:
            permit_checklist = plan["permit_checklist"]

        ranked.append(
            {
                "area": plan["area"],
                "runway_min_months": plan["runway_min_months"],
                "runway_max_months": plan["runway_max_months"],
                "monthly_total_aed": plan["monthly_total_aed"],
                "daily_budget_aed": plan["daily_budget_aed"],
                "commute_min": _lookup_commute(area_obj.commute_min, work_hub),
                "warnings": plan["warnings"],
            }
        )

    if not ranked:
        available_room_types = sorted(
            {rt for area_obj in areas for rt in area_obj.rent_monthly.keys()}
        )
        return {
            "error": f"No area has rent data for room_type '{room_type}'.",
            "available_room_types": available_room_types,
        }

    ranked.sort(
        key=lambda item: (
            -item["runway_min_months"],
            -item["runway_max_months"],
            item["area"],
        )
    )

    cleaned_hub = work_hub.strip() if work_hub and work_hub.strip() else None
    result: dict[str, Any] = {
        "room_type": normalized_room_type,
        "work_hub": cleaned_hub,
        "areas": ranked,
        "skipped": skipped,
    }
    if permit_checklist is not None:
        result["permit_checklist"] = permit_checklist
    return result


@tool
def build_listing_links(
    area: str,
    room_type: str,
    max_rent_aed: int | None = None,
) -> dict[str, Any]:
    """Build pre-filtered listing search URLs for one Dubai area and room type.

    Use this tool after picking an area and room type to give the user
    ready-to-open search links on Dubizzle (for bed_space, shared_room,
    partition) or Property Finder (for studio). Never scrape listing sites or
    invent location IDs.

    Args:
        area: Dubai area name (case-insensitive, e.g. 'Karama').
        room_type: One of 'bed_space', 'shared_room', 'partition', or 'studio'.
        max_rent_aed: Maximum monthly rent in whole AED (> 0), or None to use
            the high end of the area's rent range for room_type.

    Returns:
        A plain JSON-ready dict with 'links', 'max_rent_aed', 'warnings',
        'notes', and 'permit_checklist' (for shared housing). Returns an error
        dict if the area, room_type, or max_rent_aed is invalid.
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

    if max_rent_aed is not None:
        if max_rent_aed <= 0:
            return {
                "error": (
                    f"max_rent_aed must be a positive whole number, "
                    f"got {max_rent_aed}."
                )
            }
        resolved_max_rent = max_rent_aed
    else:
        resolved_max_rent = area_obj.rent_monthly[valid_room_type][1]

    links: list[dict[str, str]] = []
    warnings: list[str] = []
    notes: list[str] = []

    if valid_room_type in SHARED_HOUSING_ROOM_TYPES:
        notes.append(SHARED_HOUSING_LISTING_NOTE)
        if area_obj.dubizzle_neighborhood_id is not None:
            query = urlencode(
                {
                    "price__gte": 0,
                    "price__lte": resolved_max_rent,
                    "neighborhood": area_obj.dubizzle_neighborhood_id,
                }
            )
            links.append(
                {
                    "site": "Dubizzle",
                    "url": f"{DUBIZZLE_SHARED_BASE_URL}?{query}",
                }
            )
        else:
            warnings.append(
                f"No Dubizzle neighborhood ID on file for {area_obj.name}; "
                "cannot build a Dubizzle search link."
            )
    elif valid_room_type == "studio":
        notes.append(STUDIO_YEARLY_RENT_NOTE)
        if area_obj.propertyfinder_location_id is not None:
            query = urlencode(
                {
                    "l": area_obj.propertyfinder_location_id,
                    "c": 2,
                    "t": 1,
                    "bdr[]": 0,
                    "pt": resolved_max_rent,
                    "fu": 0,
                    "rp": "m",
                    "ob": "mr",
                }
            )
            links.append(
                {
                    "site": "Property Finder",
                    "url": f"{PROPERTYFINDER_SEARCH_BASE_URL}?{query}",
                }
            )
        else:
            warnings.append(
                f"No Property Finder location ID on file for {area_obj.name}; "
                "cannot build a Property Finder search link."
            )
    else:
        warnings.append(
            f"No listing site set up for room type '{valid_room_type}' yet."
        )

    result: dict[str, Any] = {
        "area": area_obj.name,
        "room_type": valid_room_type,
        "max_rent_aed": resolved_max_rent,
        "links": links,
        "warnings": warnings,
        "notes": notes,
    }
    if valid_room_type in SHARED_HOUSING_ROOM_TYPES:
        result["permit_checklist"] = PERMIT_CHECKLIST
    return result
