# Design Doc: Landed UAE

**Status:** Draft v0.3 · **Owner:** Devesh Ravichandran · **Last updated:** 12 Dec 2026

Edit this file as you learn. Every decision has a reason; if the reason changes, update it.

## 1. Problem

People who move to the UAE to look for work often arrive on a visit visa, living off savings with no income. They have to decide fast: where to live, what to spend, and how long the money will last. Today the answers are spread across Dubizzle, Google Maps, Facebook groups and guesswork.

**One-line pitch:** "Tell it your savings, your visa dates and what matters to you. It tells you where to live, what you can spend, and how many months you can last."

## 2. Target user

**Primary:** a job seeker who has just arrived in Dubai on a visit visa (60–90 days), with savings of AED 8,000–30,000 and no income.

**Example persona:** Devesh, 22, AI graduate from India. AED 17,000 in savings, a 2-month visa, wants to be near the metro, eats out, needs to last 4 months.

## 3. Goals and non-goals (MVP)

### Must have

1. **Budget runway:** savings + monthly costs -> how many months the money lasts, with a monthly breakdown and a **daily spending number** (e.g. "you can spend AED 45 a day on food and transport").
2. **Area comparison:** 6–8 Dubai areas (Karama, Al Nahda, Al Qusais, Al Barsha, Deira, Bur Dubai, Discovery Gardens, International City) with typical costs by room type, and commute times to job hubs (e.g. Internet City, DIFC).
3. **Accommodation search links:** pre-filtered links to listing sites for the chosen area, budget and room type. Room types: bed space, shared room, **partition** and studio. Partitions are suggested like any other option; the user decides. Partition, bed space and shared room results always carry a short permit checklist: "Ask the landlord for the Dubai Municipality permit for shared housing. If they can't show one, the place may be unpermitted, and tenants can be evicted or fined." (The app links to listing sites and can't check a specific listing's permit itself.)
4. **Nearby food:** restaurants and cafes near the chosen area in two groups — **budget-friendly** (fits the daily food budget) and **treat yourself** (a bit above it) — plus supermarkets, nearest metro station and bus stop. Each place gets two links: **"Walk there (2GIS)"** first, because most users walk and 2GIS walking routes use pedestrian crossings, and **"Open in Google Maps"** as a backup. Plans include a safety line: "Cross only at marked crossings. Jaywalking fines start at AED 400." Places can carry short **local notes** (e.g. "fish priced as per size; ask first").
5. **A chat agent** that understands plain requests, asks for missing details, and explains the plan in simple language.

**User preferences captured:** savings, months to stay, room type (bed space, shared room, partition, studio), transport (metro/bus or cabs), how often they eat out. **No guessing:** if the user doesn't specify `transport` or `eats_out_meals_per_day` (`None`), the plan shows the runway for each option (0, 1, 2 or 3 meals out; public transport or cab) so the user can choose.

### Should have (if time allows)

- "What if" questions: "What if I cook breakfast?", "What if I move to Al Nahda?"

### Not in the MVP (on purpose)

- Scraping listing websites (against their terms; we link to their search pages instead).
- Checking whether a specific listing has a permit (we only link to listing sites).
- Our own maps or routing. We give 2GIS and Google Maps links that open in the user's map app.
- Payments, user accounts, a mobile app.

## 4. How it works (user flow)

1. User says: "I have AED 17,000, my visa ends 20 Jan, I want to stay 3 months near a metro, I eat out a lot."
2. The agent extracts a structured profile (budget, dates, preferences).
3. The agent calls the budget engine for each candidate area, giving the runway per area.
4. The agent picks the best 2–3 areas and calls places search (OpenStreetMap) for food and supermarkets.
5. The agent builds listing links and directions links.
6. The agent replies with a plan: area choice, monthly breakdown, runway, links, and money-saving tips.

## 5. Architecture

**Key design rule: the LLM never does the maths.** All money calculations happen in the budget engine (plain Python, unit-tested). The LLM only understands the request, calls tools and explains results. This stops hallucinated numbers.

**One agent, five tools — a mostly fixed workflow.** The main path is fixed: understand the message -> calculate -> find places -> build links -> explain. The LLM makes decisions only where flexibility is needed: understanding the message, asking for missing details, choosing what to try when nothing fits the budget (e.g. a cheaper room type or another area), and handling follow-up questions. Fixed steps are reliable and testable; agent steps make it feel like a conversation, not a form.

```
            ┌────────────────────┐
  User ──►  │ Chainlit UI (chat) │
            └─────────┬──────────┘
                      │ HTTP (JSON)
            ┌─────────▼──────────┐
            │  FastAPI backend   │
            └─────────┬──────────┘
                      │
            ┌─────────▼──────────┐      ┌───────────────────────┐
            │  LangGraph agent   │─────►│ LLM (Gemini API;      │
            │     (planner)      │◄─────│ Ollama for local dev) │
            └──┬──────┬──────┬───┘      └───────────────────────┘
               │      │      │  tools
     ┌─────────▼┐ ┌───▼─────┐ ┌▼───────────────────┐
     │ Budget   │ │ Area    │ │ Places + links     │
     │ engine   │ │ data    │ │ (OpenStreetMap,    │
     │ (pure    │ │ (SQLite │ │ 2GIS/Maps links,   │
     │ Python)  │ │ + JSON) │ │ listing URLs)      │
     └──────────┘ └─────────┘ └────────────────────┘
```

## 6. Tech stack and why

| Part | Choice | Why | Rejected alternative (and why) |
|---|---|---|---|
| Language | Python 3.11 | I know it; best AI ecosystem | — |
| Agent | LangGraph | Stateful, explicit tool-calling graph; in demand for AI roles; I want to learn it | Plain LangChain agent (less control over steps); CrewAI (multi-agent is overkill here) |
| LLM | Gemini API (free tier), swappable | Reliable tool calling; free to start; I've used it before | Local Llama 3 only (weaker tool calling, slow on my laptop); kept Ollama for offline dev |
| Backend | FastAPI | Standard for Python APIs; async; auto docs; on my learning list | Flask (older style, less typing support) |
| Frontend | Chainlit | Pure Python; built for LLM chat apps; shows agent steps live; more polished than Streamlit; free | Streamlit (used in all my past projects; wanted something more production-like); React (would need to learn it first; possible v2 on the same FastAPI backend) |
| Data | SQLite + JSON seed files, Pydantic models | Small, hand-curated dataset; zero setup; easy to version in Git | Postgres (overkill for 8 areas) |
| Places | OpenStreetMap (Overpass API) | Free, no API key or billing card; keeps the project at AED 0 | Google Places (better data but needs a billing account); scraping (against terms) |
| Directions | 2GIS links (walking, main) + Google Maps URLs (backup) | Free, no API key. 2GIS walking routes follow pedestrian crossings, which matters because jaywalking in the UAE carries fines from AED 400 and much more after an accident. Google Maps as a backup because everyone has it. | Google Maps only (ignores crossings for walkers); 2GIS Routing API or Google Directions API (need keys or cost money; links are enough) |
| Listings | Pre-filtered search URLs to listing sites | Legal and always up to date | Scraping (against terms) |
| Testing | pytest | Standard; budget engine must be 100% correct | — |
| Tracing | LangSmith (free dev tier) | See every agent step; debug tool calls | Print statements |
| Deploy | Docker + Render (or AWS App Runner) | One container; free or cheap tier; I have AWS experience | Kubernetes (overkill) |

## 7. Data model (first version)

```python
class Area(BaseModel):
    name: str                                # "Al Karama"
    nearest_metro: str                       # "ADCB"
    rent_monthly: dict[str, tuple[int, int]] # {"bed_space": (600, 900), "room": (1500, 2200), "studio": (3500, 4500)}
    meal_cost: tuple[int, int]               # typical cheap meal, AED
    grocery_level: str                       # "low" | "medium" | "high"
    commute_min: dict[str, int]              # {"Internet City": 30, "DIFC": 15}
    notes: str
    sources: list[str]                       # where each number came from + date checked


class UserProfile(BaseModel):
    savings_aed: int
    visa_end: date | None = None
    months_wanted: int | None = None
    room_type: str | None = None             # "bed_space" | "shared_room" | "partition" | "studio"
    transport: str | None = None             # "public" (metro/bus) | "cab"; None -> show both
    near_metro: bool = True
    eats_out_meals_per_day: int | None = None  # 0–3 when given; None -> show all options


class Place(BaseModel):                      # hand-picked, per area
    name: str
    area: str
    kind: str                                # "restaurant" | "cafe" | "supermarket"
    typical_meal_aed: tuple[int, int] | None # (low, high) per person, e.g. (25, 50); None for supermarkets
    lat: float
    lon: float
    source: str                              # where the price came from + date checked (bills beat menus)
    notes: str | None = None                 # local tips, e.g. "menu excludes VAT", "fish priced as per size"


class RunwayOption(BaseModel):
    eats_out_meals_per_day: int              # 0–3
    transport: str                           # "public" | "cab"
    runway_min_months: float
    runway_max_months: float


class Plan(BaseModel):
    area: str
    room_type: str                                 # "bed_space" | "shared_room" | "partition" | "studio"
    monthly_breakdown: dict[str, tuple[int, int]]  # fixed keys: rent, food, transport, mobile, misc as (low, high)
    runway_min_months: float                       # worst case (highest costs)
    runway_max_months: float                       # best case (lowest costs)
    runway_options: list[RunwayOption]             # populated when food or transport is None
    daily_budget_aed: int                          # safe estimate (food + transport/day, using highest rent)
    one_time_costs: dict[str, int]                 # deposit, setup
    listing_links: list[str]
    places: list[Place]
    tips: list[str]
```

**Data rule:** every number in the area data has a source and a "last checked" date. Wrong numbers would make the whole app useless.

**Food prices:** OpenStreetMap shows where places are, but not their prices. So each area gets a small hand-picked list of 5–10 food places with a typical meal price (checked in person or from menus, with the date). OpenStreetMap is used for locations of supermarkets, metro stations and bus stops.

**Real prices beat menu prices:** record what was actually paid (a bill is the best source). Some menus show prices without the 5% VAT, and seafood can cost more than the menu says. So the budget engine adds **at least a 5% buffer** to menu-based food prices. First check: Shetty Lunch Home, Karama, bill of 2026-12-10 was 7% above menu prices.

## 8. Evaluation (how I'll know it works)

1. **Budget engine:** unit tests with hand-calculated answers (must be 100% correct).
2. **Agent test set:** 20 realistic personas (different budgets, visas, preferences). For each, check that:
   - the right tools were called,
   - numbers in the reply match the budget engine exactly,
   - recommendations respect the budget and preferences,
   - every partition, bed space and shared room suggestion includes the permit checklist.
3. **Real users:** 10–15 newcomers in Karama try it; ask "Was this useful? What was wrong or missing?"
4. **Metric to report:** for example, "Plans matched hand-calculated budgets in 20/20 test cases; 12 of 15 real users said they'd use it."

## 9. Milestones (about 3 weeks, 2–3 hours a day)

### Week 1: foundations

- [x] Create GitHub repo, folder structure, README, this DESIGN.md
- [x] Pydantic models with validation + tests (`app/models.py`, `tests/test_models.py`)
- [ ] Build the budget engine + pytest tests
- [ ] Collect area data for 8 areas (with sources) into JSON, load into SQLite

### Week 2: the agent

- [ ] LangGraph agent with tools: `calculate_runway`, `get_area`, `compare_areas`, `search_places`, `build_listing_links`
- [ ] FastAPI endpoint `/plan` and `/chat`
- [ ] Chainlit chat UI

### Week 3: quality and launch

- [ ] 20-persona evaluation script; fix failures
- [ ] Docker + deploy; live link
- [ ] README with architecture diagram, demo GIF, results
- [ ] Test with real newcomers; write up findings
- [ ] LinkedIn post about the build

## 10. Risks

| Risk | Mitigation |
|---|---|
| Cost data goes out of date | Source + date on every number; refresh monthly |
| LLM invents numbers | All maths in the budget engine; the evaluation checks the numbers match |
| Free-tier rate limits (LLM, hosting) | Cache results; keep usage low; Ollama for local testing |
| Scope creep | Stick to the MVP list above; new ideas go to a "Later" list |
| 2GIS walking-link format not yet confirmed | In Week 2, build a walking route on 2gis.ae, copy its URL and copy that format; test that links open in walking mode |

## 11. Decision log

Record each important decision here as you go (date, decision, why).

- **2026-11-27:** The LLM does no maths; a deterministic budget engine does. *Reason:* money numbers must be exact.
- **2026-11-27:** No scraping of listing sites; generate search links instead. *Reason:* legal and always current.
- **2026-11-27:** Chainlit instead of Streamlit for the UI. *Reason:* Python-only, built for agent chat, more polished, and different from my past projects.
- **2026-11-27:** Keep FastAPI as a separate backend. *Reason:* a React frontend can be added later without rewriting the logic.
- **2026-11-27:** OpenStreetMap instead of Google Places. *Reason:* free with no billing card; the whole project costs AED 0.
- **2026-12-08:** One agent with five tools, not multi-agent. *Reason:* the steps depend on each other; more agents would mean more LLM calls, slower replies, faster free-tier limits and more places to break.
- **2026-12-08:** Mostly fixed workflow, with the LLM deciding only where flexibility is needed. *Reason:* fixed steps are reliable and testable; the agent adds plain-language input, follow-up questions and recovery when nothing fits.
- **2026-12-10:** Partitions are included as a room type, with a permit checklist on every partition, bed space and shared room suggestion. *Reason:* many newcomers live in partitions, and Dubai's rules ban only unpermitted ones; the app gives the real options and the risks, and the user decides. (Replaces the 2026-12-08 decision to exclude partitions.)
- **2026-12-10:** `transport` and `eats_out_meals_per_day` default to `None` instead of guessing. When left as `None`, the plan shows the runway for each option (0, 1, 2 or 3 meals out; public transport or cab). *Reason:* don't guess how people eat or travel; show the trade-offs clearly and let the user choose.
- **2026-12-10:** `Plan` uses ranges for both `monthly_breakdown` (`(low, high)`) and runway (`runway_min_months`, `runway_max_months`). *Reason:* area rents and meal costs are ranges, so the monthly breakdown and runway stay consistent and honest.
- **2026-12-10:** `daily_budget_aed` stays a single number calculated using the highest rent. *Reason:* one daily spending limit is easy to follow, and basing it on the highest rent makes it a safe, conservative estimate.
- **2026-12-08:** Hand-picked food places with sourced prices. *Reason:* OpenStreetMap has no price data.
- **2026-12-10:** 2GIS is the main walking link; Google Maps is the backup. *Reason:* most users walk; Google Maps doesn't route walkers through crossings, and jaywalking in the UAE carries fines from AED 400, and jail plus AED 5,000–10,000 if it causes an accident. Links only, so it still costs AED 0.
- **2026-12-10:** `Place.typical_meal_aed` becomes a `(low, high)` range. *Reason:* real menus give a range (AED 25–50 at Shetty Lunch Home), consistent with rents and runway.
- **2026-12-10:** Food budgets use what people actually pay, with at least a 5% buffer on menu prices. *Reason:* some menus exclude VAT and seafood prices change; a real bill came to 7% above the menu.
- **2026-12-10:** `Place` gets an optional `notes` field for local tips. *Reason:* facts only locals know (VAT not in menu prices, fish priced by size) help budgeting; taste notes are labelled as one visit.
- **2026-12-08:** Job seekers first; visa deadline, flight-home reserve and tourists moved to Later. *Reason:* keep the MVP focused.
- **2026-12-16:** Runway months are floored (rounded down) to 1 decimal place instead of standard rounding. *Reason:* never overstate how long savings will last (e.g. `2.26` shows `2.2`, not `2.3`).
- **2026-12-16:** `Plan.daily_budget_aed` is optional (`None` when `months_wanted` is `None`), paired with `stay_affordable: bool | None`. *Reason:* without a target stay length, the agent should ask the user instead of guessing; when a target length is given, `stay_affordable` tells the agent whether even the cheapest food + transport fits.
- **2026-12-16:** Non-rent prices (transport, mobile, misc, home cooking, eat-out buffer) are passed into the budget engine via a `CostAssumptions` model instead of being hardcoded. *Reason:* keeps sourced prices separated from calculation logic and makes unit tests simple and explicit.
- **2026-12-30:** We don't model electricity. Bed spaces, partitions and shared rooms include bills; studios and 1 BHKs don't, and electricity varies too much with usage (especially AC). *Reason:* avoid guessing bills—don't suggest studios/1 BHKs by default, and when they come up, always note "electricity not included".

## 12. Later ideas (not now)

- Visa deadline awareness ("your visa ends in 41 days; renewal costs about AED X")
- Flight-home reserve (money kept aside for the ticket home)
- Tourists and short stays
- Spending log (v2): users log daily spending and the runway updates. Needs user accounts.
- Arabic language support
- Abu Dhabi and Sharjah areas
- Shared plans for roommates
- Partnerships with legal co-living operators
