"""Tools the agent can call. Each one is a thin wrapper around real code.

YOU WRITE THIS (week 2). From DESIGN.md section 9:
- calculate_runway     -> calls app.budget.engine
- get_area             -> reads one area from SQLite
- compare_areas        -> calls app.budget.engine for several areas
- search_places        -> OpenStreetMap Overpass (cache the results)
- build_listing_links  -> pre-filtered search URLs (no scraping)

Keep each tool small: check inputs, call the real function, return
plain data the LLM can explain.
"""
