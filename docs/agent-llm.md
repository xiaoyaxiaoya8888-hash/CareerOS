# The Agent's LLM Client (`careeros/llm.py`, `careeros/agent.py`)

Per [ADR-0001](adr/0001-agent-native-orchestration-with-validation-engine.md)
the deterministic engine never calls an LLM — the agent does. CareerOS ships
two ways to be the agent:

1. **Any coding agent** (Claude Code, Codex CLI, Cursor) following `SKILL.md`.
2. **The built-in agent steps** (`python -m careeros agent …`), backed by an
   OpenAI-compatible chat client. Defaults point at DeepSeek; any
   OpenAI-compatible endpoint works.

Both paths produce the same artifacts, and the engine validates them
identically — the agent implementation is a detail behind a contract.

## Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `CAREOS_LLM_API_KEY` | *(required)* | Provider API key. Never read from files, never logged, never sent to the dashboard. |
| `CAREOS_LLM_BASE_URL` | `https://api.deepseek.com` | OpenAI-compatible endpoint. |
| `CAREOS_LLM_MODEL` | `deepseek-chat` | Model name sent to the provider. |
| `CAREOS_LLM_TIMEOUT` | `60` | Per-socket timeout in seconds. |
| `CAREOS_LLM_MAX_RETRIES` | `3` | Hard retry cap. There is no code path that retries forever. |

## Error model

Every failure raises `LlmError` with a machine-readable `kind`:

| kind | Cause | Retried? |
|---|---|---|
| `config` | missing key / bad env values | no |
| `auth` | HTTP 401/403 | **no** — a bad key must not burn quota |
| `rate_limit` | HTTP 429 | yes |
| `server` | HTTP 5xx | yes |
| `network` | DNS/TCP/connection failure | yes |
| `timeout` | request exceeded the timeout | yes |
| `http` | other non-2xx (e.g. 400) | **no** — fix the payload, not the retry count |
| `bad_response` | 2xx but unparseable/empty body | **no** |

Retries use exponential backoff capped at 30 s and are bounded by
`CAREOS_LLM_MAX_RETRIES` (one initial attempt plus N retries).

**Redaction:** some providers echo (fragments of) the API key in 401 error
bodies. All provider messages pass through `llm.redact()`, which masks the
configured key and any `sk-…`-shaped token before the text reaches logs or
stderr.

## The agent steps

Each step in `careeros/agent.py` follows the same shape:

```
prompt (repo templates) → LLM → structured JSON → engine validation
```

and is capped at **two LLM calls** (initial + one repair round that feeds the
engine's rejection back into the prompt). The engine has the final word:

| Step | Produces | Engine judge |
|---|---|---|
| `agent profile` | Job Profile draft | `profile.validate()` — goal kept verbatim, `confirmed_by` forced empty |
| `agent jd` | JD Analysis | `jd.load()` — requirements, kinds, must-haves |
| `agent match` | Verdicts + rationales | `matching.compute_score()` **stamps the score/tier** — any model-written score is discarded |
| `agent position` | Resume Positioning draft | `evidence.check()` runs the Fact Lock; one repair round, then the engine verdict stands (CLI exits 1) |

`complete_json()` tolerates markdown fences and prose around the JSON
object; anything unparseable is a `bad_response` error, not a silent guess.

## Structured-output reliability

- The model is asked for `response_format: {"type": "json_object"}` and a
  verbatim JSON schema extracted from `templates/`.
- The engine re-validates every field (kinds, enums, key formats), so a
  model that invents a field or a verdict value fails loudly.
- Verbatim fields (`goal_text`, `job_key`, requirement text) are re-stamped
  by the engine after parsing — the model cannot rename a requirement to
  make matching easier for itself.
