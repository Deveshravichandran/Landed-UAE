# Area data

One JSON file per area, e.g. `karama.json`, `al-nahda.json`. These files are the
single source of truth; the SQLite database is rebuilt from them.

## The data rule

Every number has a **source** and a **last checked date**. No source, no number.
Wrong numbers make the whole app useless.

Good sources: listing-site search results (note the date and the filters you used),
RTA for Nol and metro fares, prices you checked yourself in person (write
"in person, Karama, 2026-12-03").

## Refresh

Re-check every area once a month. Update the date even when the number didn't change.
