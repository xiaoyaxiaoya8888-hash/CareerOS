# Fact Lock is enforced by deterministic checks plus golden-set evaluation

The Fact Lock invariant is enforced in two layers: (1) deterministic checks in the engine — every Claim must carry Evidence Links, and any entity (company, school) or quantified metric in a Claim must appear in the linked Evidence or the Candidate Profile; (2) golden-set evaluation — datasets with planted hallucinations measure how well the agent-side reasoning (the part no heuristic can verify, like "does this rephrase change the meaning") performs.

**Considered options**: an LLM-only fact-checker — rejected: it is the same model class that produced the text, so it cannot be the only guard (circular, and it silently drifts); regex-only heuristics — rejected: brittle for free text and gives a false sense of coverage; the two-layer design gives both a hard floor and a measured ceiling.

**Consequences**: The engine can prove a positioning *does not* violate the lock (hard floor) and the eval suite measures how reliably the agent avoids violations on a known set. Neither layer is presented as a guarantee about arbitrary real-world text — the README says so.
