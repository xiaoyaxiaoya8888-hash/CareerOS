# A strict pipeline stage machine with a user-only Confirmation Gate

Job Leads move through Pending → Review → Approved → Filling → AwaitingSubmit → Submitted, and the engine rejects any transition outside the legal table. `Submitted` is reachable only from `AwaitingSubmit`, and only with actor = user and an explicit confirmation flag — the Confirmation Gate. Skipped / Blocked / NeedsUser are legal exits at every pre-submit stage; Offer / Rejected are post-submission outcomes.

**Considered options**: soft advisory statuses — rejected: nothing is auditable, and "submitted" becomes meaningless; agent-gated-only confirmation — rejected: trust in the agent cannot be machine-verified after the fact.

**Consequences**: The policy ("the agent must ask, and wait, before final submit") lives in SKILL.md; the machine-verifiable part (transition legality, actor, timestamp) lives in the engine and the event log. A CSV hand-edited by a human is repaired by `careeros queue sync` rather than trusted blindly.
