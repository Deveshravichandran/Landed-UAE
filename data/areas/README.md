# Area data

One JSON file per area, e.g. `karama.json`, `al-nahda.json`. These files are the
single source of truth; the SQLite database is rebuilt from them.

## The data rule

Every number has a **source** and a **last checked date**. No source, no number.
Wrong numbers make the whole app useless.

Good sources: listing-site search results (note the date and the filters you used),
RTA for Nol and metro fares, prices you checked yourself in person (write
"in person, Karama, 2026-12-03").

## JSON format (`Area` model)

Each file in `data/areas/*.json` holds one JSON object matching `Area` in
`app/models.py`:

| Field | Type | Rules |
|---|---|---|
| `name` | string | Unique area name (e.g. `"Al Karama"`). |
| `nearest_metro` | string | Nearest metro station name. |
| `rent_monthly` | object | Keys from `"bed_space"`, `"shared_room"`, `"partition"`, `"studio"`. Values are `[low, high]` whole AED (`low <= high`, non-negative). Bills are included for shared types; studios exclude electricity. |
| `deposit_aed` | `[int, int]` or `null` | Optional one-time deposit range `[low, high]` in whole AED (`low <= high`, non-negative). |
| `meal_cost` | `[int, int]` | Typical cheap eat-out meal `[low, high]` in whole AED. |
| `grocery_level` | string | One of `"low"`, `"medium"`, `"high"`. |
| `commute_min` | object | Hub name to commute time in minutes (non-negative `int`). |
| `notes` | string | Short plain-English notes about living in the area. |
| `sources` | list of strings | At least one source with date checked. |

> Note: JSON uses arrays like `[100, 200]`; Pydantic converts them into Python
> tuples `(100, 200)` when loading.

### Example (FAKE DATA — do not use as real prices)

```json
{
  "name": "Exampleville (FAKE)",
  "nearest_metro": "Example Station",
  "rent_monthly": {
    "bed_space": [100, 200],
    "partition": [300, 400],
    "shared_room": [500, 600]
  },
  "meal_cost": [10, 20],
  "grocery_level": "medium",
  "commute_min": {
    "Fake Hub": 25
  },
  "notes": "FAKE EXAMPLE ONLY — made-up numbers to show the JSON shape.",
  "sources": [
    "FAKE EXAMPLE — not real prices, 2026-01-01"
  ]
}
```

## Related data files

- `data/places/*.json` — one JSON file per area, each containing a JSON list of
  `Place` objects. Every place's `area` must match a loaded area's `name` (typos
  fail loudly instead of loading silently).
- `data/cost_assumptions.json` — one JSON object matching `CostAssumptions`
  (monthly transport, mobile, misc, home meal cost, and eat-out buffer).

## Rebuild the SQLite database

After adding or editing any JSON file, rebuild the SQLite database in one command
(with `.venv` activated):

```powershell
python -m app.data.db
```

This validates every JSON file with Pydantic and replaces the SQLite tables from
scratch.

## Refresh

Re-check every area once a month. Update the date even when the number didn't change.
