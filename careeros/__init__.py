"""CareerOS — deterministic engine for the AI career agent workflow.

The engine does not call any LLM. It validates artifacts produced by the
agent, computes explainable scores, enforces the pipeline state machine,
appends career memory, and evaluates agent output quality against golden
sets. See docs/adr/0001 for why the split exists.

Modules:
    csvio       the dashboard CSV dialect (quoted, CRLF) — one place
    models      shared dataclasses and their validators
    profile     Job Profile scaffolding/validation with provenance
    evidence    Evidence Bank and the deterministic half of the Fact Lock
    jd          JD Analysis validation + keyword extraction + eval scoring
    matching    explainable Match Score computation + gap aggregation
    positioning Resume Positioning Fact Lock checks
    queue       pipeline stage machine + batch review + CSV sync
    memory      append-only event log, funnel stats, strategy reports
    eval        golden-set evaluation harness
    demo        synthetic demo workspace generation/validation
"""

__version__ = "0.2.0"
