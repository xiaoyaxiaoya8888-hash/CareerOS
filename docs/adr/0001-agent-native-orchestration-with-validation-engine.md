# Agent-native orchestration with a deterministic validation engine

CareerOS keeps JobHuntBot's architecture in which the AI agent is the orchestrator (SKILL.md is the contract, the agent reasons with the LLM) and adds a deterministic Python engine (`careeros/`) that validates artifacts, computes scores, enforces the queue state machine, and runs evaluation. The agent produces; the engine verifies.

**Considered options**: (a) move all intelligence into a Python pipeline with an embedded LLM client — rejected: couples the repo to one provider, requires secrets in config, and destroys the original's agent-agnostic design; (b) keep a pure skill workflow with no code — rejected: nothing is testable, auditable, or evaluable; (c) the chosen hybrid.

**Consequences**: LLM-dependent steps (JD analysis, verdicts, positioning) remain agent-produced artifacts in the workspace; deterministic steps are reproducible by anyone with only Python 3.11+. The split between "policy" (SKILL.md) and "enforcement + audit" (engine) is intentional and documented in each module.
