"""Budget engine — all money maths lives here. Pure Python, no LLM.

YOU WRITE THIS (week 1). Write the tests in tests/test_budget_engine.py
first, with answers you calculated by hand, then make them pass.

Rules:
- No network, no database, no LLM calls in this file. Inputs in, numbers out.
- Same input always gives the same output.
- Use whole dirhams (int) for money; only runway months may be a float.

Functions to write (names from DESIGN.md, section 9):
- calculate_runway(...)  -> how many months the money lasts
- compare_areas(...)     -> runway for each candidate area
"""
