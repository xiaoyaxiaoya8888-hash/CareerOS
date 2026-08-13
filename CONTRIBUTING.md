# Contributing to CareerOS

Thanks for contributing! CareerOS is an agent-driven workflow with a
deterministic engine — contributions can touch either side, but they must
respect the architecture decisions in [docs/adr/](docs/adr/).

## Ground rules

- **The engine is the source of truth.** Scores, transitions, and Fact Lock
  checks must stay deterministic and reproducible — no LLM calls, no network,
  no randomness in `careeros/` (ADR-0001, ADR-0003). The one carve-out:
  `careeros/llm.py` + `careeros/agent.py` are the *agent* half living in the
  same package (opt-in, env-configured). They must keep the hard retry cap,
  typed errors, key redaction, and the "engine validates every draft" rule
  documented in `docs/agent-llm.md`.
- **No real data, ever.** Demos, fixtures, and eval datasets are synthetic
  only: fictional people, companies, and postings (ADR-0006). Never commit a
  real resume, contact detail, credential, or personal fact — check with
  `git diff --cached` before pushing.
- **No benchmark claims.** Eval numbers are reproducible outputs of
  `python -m careeros eval all` on the synthetic golden sets. Document
  changes to the datasets in `datasets/eval/README.md`; don't quote numbers
  in prose that the reader can't regenerate.
- **Safety boundaries are non-negotiable.** Nothing that bypasses CAPTCHA,
  Cloudflare, login, or 2FA; nothing that auto-submits an application. The
  Confirmation Gate (ADR-0005) stays enforced by the engine.

## Development loop

```bash
pip install -e .                        # engine, zero runtime dependencies
python -m pytest                        # unit tests (tests/)
python demo/build_demo.py               # regenerate the synthetic demo
python -m careeros demo                 # end-to-end validation of the demo
python datasets/eval/build_datasets.py  # rebuild eval golden/system sets
python -m careeros eval all             # all four evaluation suites
node --check dashboard/server.js        # dashboard syntax (Node.js, no deps)
```

Every PR runs the same steps in CI (`.github/workflows/ci.yml`).

## What goes where

- `careeros/` — the deterministic engine: validation, scoring, stage
  machine, memory, eval. Pure Python 3.11+ stdlib. New behavior needs tests
  in `tests/`. (`llm.py` + `agent.py` are the opt-in LLM agent steps — see
  the carve-out above.)
- `tests/test_llm.py` + `tests/test_agent.py` — offline tests only
  (scripted transports/responses). Real-API tests stay out of the default
  suite and are gated behind `CAREOS_LLM_API_KEY`.
- `SKILL.md` — the agent workflow contract. Engine commands documented here
  must exist with exactly the documented behavior.
- `templates/` + `references/` — agent-facing materials; keep the domain
  terms aligned with `CONTEXT.md` (e.g. the stage is `NeedsUser`, one word).
- `dashboard/` — the CSV read model + local server. Zero npm dependencies;
  CSV writes must honor the documented dialect (every field quoted, CRLF —
  ADR-0002).
- `demo/` + `datasets/` — synthetic data and its deterministic generators.
  Change the demo story via `demo/build_demo.py`, never by hand-editing the
  generated files.

## Pull requests

1. Keep changes scoped to one of the areas above; describe what problem the
   change solves and why the design fits the existing architecture.
2. If you change the domain model, update `CONTEXT.md`; if you change a
   hard-to-reverse design decision, propose an ADR.
3. Run the full development loop above and paste the relevant output.

## Questions

Open an issue. For safety-boundary questions, read
`references/safety-and-boundaries.md` first.
