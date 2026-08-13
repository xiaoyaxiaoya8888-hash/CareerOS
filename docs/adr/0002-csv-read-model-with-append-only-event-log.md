# CSV stays the read model; an append-only event log is the write model

job_pool.csv and friends remain the canonical, user-visible data surface (dashboard compatibility, Excel/Sheets editing, zero migration for existing users). The engine additionally appends every state transition and decision to an append-only `events.jsonl` (Career Memory) and syncs the CSV projections from it.

**Considered options**: SQLite — rejected: would orphan the zero-dependency dashboard and the "open the CSV in Excel" workflow that the original product is built around; JSON files only — rejected: CSVs are the shared read model between agent, dashboard, and human.

**Consequences**: The CSV dialect (all fields quoted, `""` escaping, CRLF) is a hard compatibility contract, implemented once in `careeros/csvio.py` and mirrored in the Node dashboard. Events are never edited; corrections are new events.
