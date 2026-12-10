"""Pydantic models: Area, UserProfile, Plan.

YOU WRITE THIS (week 1). Start from section 7 of DESIGN.md.

Things to decide while writing:
- Use Literal types for fixed choices (room_type, grocery_level) instead
  of plain str, so a typo like "studo" fails validation.
- Rent is a (low, high) range. Decide how runway handles that:
  return runway_min / runway_max, or pick one value and write down why.
- Every number in Area needs a source and a "last checked" date.
"""
