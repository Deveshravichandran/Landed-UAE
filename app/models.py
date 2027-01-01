"""Pydantic models for Landed UAE: Area, UserProfile, Place, CostAssumptions, Plan."""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

RoomType = Literal["bed_space", "shared_room", "partition", "studio"]
GroceryLevel = Literal["low", "medium", "high"]
TransportMode = Literal["public", "cab"]
PlaceKind = Literal["restaurant", "cafe", "supermarket"]
BreakdownKey = Literal["rent", "food", "transport", "mobile", "misc"]

REQUIRED_BREAKDOWN_KEYS: frozenset[str] = frozenset(
    {"rent", "food", "transport", "mobile", "misc"}
)
REQUIRED_TRANSPORT_MODES: frozenset[str] = frozenset({"public", "cab"})


def _validate_range(value: tuple[int, int]) -> tuple[int, int]:
    """Ensure a (low, high) range has no negatives and low <= high."""
    low, high = value
    if low < 0 or high < 0:
        raise ValueError("Range values cannot be negative")
    if low > high:
        raise ValueError(f"Range low ({low}) cannot be greater than high ({high})")
    return value


class Area(BaseModel):
    """A Dubai neighbourhood with typical living costs and commute times."""

    name: str
    nearest_metro: str
    metro_lat: float | None = Field(default=None, ge=22, le=27)
    metro_lon: float | None = Field(default=None, ge=51, le=57)
    rent_monthly: dict[RoomType, tuple[int, int]]
    deposit_aed: tuple[int, int] | None = None
    meal_cost: tuple[int, int]
    grocery_level: GroceryLevel
    commute_min: dict[str, int]
    dubizzle_neighborhood_id: int | None = Field(default=None, gt=0)
    propertyfinder_location_id: int | None = Field(default=None, gt=0)
    notes: str
    sources: list[str] = Field(min_length=1)

    @field_validator("meal_cost")
    @classmethod
    def check_meal_cost(cls, value: tuple[int, int]) -> tuple[int, int]:
        return _validate_range(value)

    @field_validator("deposit_aed")
    @classmethod
    def check_deposit_aed(
        cls, value: tuple[int, int] | None
    ) -> tuple[int, int] | None:
        if value is not None:
            return _validate_range(value)
        return value

    @field_validator("rent_monthly")
    @classmethod
    def check_rent_monthly(
        cls, value: dict[RoomType, tuple[int, int]]
    ) -> dict[RoomType, tuple[int, int]]:
        for cost_range in value.values():
            _validate_range(cost_range)
        return value

    @field_validator("commute_min")
    @classmethod
    def check_commute_min(cls, value: dict[str, int]) -> dict[str, int]:
        for hub, minutes in value.items():
            if minutes < 0:
                raise ValueError(f"Commute time to {hub} cannot be negative")
        return value

    @model_validator(mode="after")
    def check_metro_coords_pair(self) -> Self:
        if (self.metro_lat is None) != (self.metro_lon is None):
            raise ValueError(
                "metro_lat and metro_lon must both be set or both be None"
            )
        return self


class UserProfile(BaseModel):
    """A newcomer's savings, timeline, and living preferences."""

    savings_aed: int = Field(ge=0)
    visa_end: date | None = None
    months_wanted: int | None = Field(default=None, ge=1)
    room_type: RoomType | None = None
    transport: TransportMode | None = None
    near_metro: bool = True
    eats_out_meals_per_day: int | None = Field(default=None, ge=0, le=3)


class Place(BaseModel):
    """A hand-picked restaurant, cafe, or supermarket in an area."""

    name: str
    area: str
    kind: PlaceKind
    typical_meal_aed: tuple[int, int] | None = None
    lat: float = Field(ge=22, le=27)
    lon: float = Field(ge=51, le=57)
    source: str = Field(min_length=1)
    notes: str | None = None

    @field_validator("typical_meal_aed")
    @classmethod
    def check_typical_meal_range(
        cls, value: tuple[int, int] | None
    ) -> tuple[int, int] | None:
        if value is not None:
            return _validate_range(value)
        return value

    @model_validator(mode="after")
    def check_meal_price(self) -> Self:
        if self.kind in ("restaurant", "cafe") and self.typical_meal_aed is None:
            raise ValueError(f"{self.kind} must have typical_meal_aed")
        return self


class CostAssumptions(BaseModel):
    """Non-rent cost inputs passed into the budget engine (never hardcoded)."""

    transport_monthly: dict[TransportMode, tuple[int, int]]
    mobile_monthly: tuple[int, int]
    misc_monthly: tuple[int, int]
    home_meal_cost: tuple[int, int]
    eat_out_buffer: float = Field(default=0.05, ge=0.0)
    sources: list[str] = Field(default_factory=list)

    @field_validator("transport_monthly")
    @classmethod
    def check_transport_monthly(
        cls, value: dict[TransportMode, tuple[int, int]]
    ) -> dict[TransportMode, tuple[int, int]]:
        missing = REQUIRED_TRANSPORT_MODES - set(value.keys())
        if missing:
            raise ValueError(
                f"transport_monthly is missing modes: {sorted(missing)}"
            )
        for cost_range in value.values():
            _validate_range(cost_range)
        return value

    @field_validator("mobile_monthly", "misc_monthly", "home_meal_cost")
    @classmethod
    def check_cost_ranges(cls, value: tuple[int, int]) -> tuple[int, int]:
        return _validate_range(value)


class RunwayOption(BaseModel):
    """Runway range for one food + transport combination."""

    eats_out_meals_per_day: int = Field(ge=0, le=3)
    transport: TransportMode
    runway_min_months: float = Field(ge=0)
    runway_max_months: float = Field(ge=0)

    @model_validator(mode="after")
    def check_runway_order(self) -> Self:
        if self.runway_min_months > self.runway_max_months:
            raise ValueError(
                f"runway_min_months ({self.runway_min_months}) cannot exceed "
                f"runway_max_months ({self.runway_max_months})"
            )
        return self


class Plan(BaseModel):
    """A full budget and living plan for one Dubai area."""

    area: str
    room_type: RoomType
    monthly_breakdown: dict[BreakdownKey, tuple[int, int]]
    runway_min_months: float = Field(ge=0)
    runway_max_months: float = Field(ge=0)
    runway_options: list[RunwayOption] = Field(default_factory=list)
    daily_budget_aed: int | None = Field(default=None, ge=0)
    stay_affordable: bool | None = None
    one_time_costs: dict[str, int]
    listing_links: list[str]
    places: list[Place]
    tips: list[str]

    @field_validator("monthly_breakdown")
    @classmethod
    def check_monthly_breakdown(
        cls, value: dict[BreakdownKey, tuple[int, int]]
    ) -> dict[BreakdownKey, tuple[int, int]]:
        missing = REQUIRED_BREAKDOWN_KEYS - set(value.keys())
        if missing:
            raise ValueError(f"monthly_breakdown is missing keys: {sorted(missing)}")
        for cost_range in value.values():
            _validate_range(cost_range)
        return value

    @field_validator("one_time_costs")
    @classmethod
    def check_one_time_costs(cls, value: dict[str, int]) -> dict[str, int]:
        for item, cost in value.items():
            if cost < 0:
                raise ValueError(f"One-time cost '{item}' cannot be negative")
        return value

    @model_validator(mode="after")
    def check_runway_order(self) -> Self:
        if self.runway_min_months > self.runway_max_months:
            raise ValueError(
                f"runway_min_months ({self.runway_min_months}) cannot exceed "
                f"runway_max_months ({self.runway_max_months})"
            )
        return self
