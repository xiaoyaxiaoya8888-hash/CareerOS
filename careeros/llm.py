"""OpenAI-compatible chat client for the agent side of CareerOS.

ADR-0001 splits the system: the deterministic engine (this package) never
calls an LLM — the agent does, through this client. Defaults point at
DeepSeek (the reference provider for local testing); any OpenAI-compatible
endpoint works via CAREOS_LLM_BASE_URL. Stdlib only, per ADR-0003.

Config (environment variables — never files, never git):
    CAREOS_LLM_API_KEY     required unless a transport is injected
    CAREOS_LLM_BASE_URL    default https://api.deepseek.com
    CAREOS_LLM_MODEL       default deepseek-chat
    CAREOS_LLM_TIMEOUT     per-socket timeout in seconds, default 60
    CAREOS_LLM_MAX_RETRIES hard retry cap, default 3 (no infinite retry)

Errors are LlmError with a machine-readable .kind:
    config        no API key configured
    auth          401/403 — never retried (a bad key must not burn quota)
    rate_limit    429 — retried
    server        5xx — retried
    network       DNS/TCP/connection failure — retried
    timeout       request exceeded the timeout — retried
    http          other non-2xx (e.g. 400 bad payload) — never retried
    bad_response  2xx but unparseable/empty body — never retried

Provider error bodies are redacted before they reach logs: some providers
echo a (masked) key fragment in 401 messages, and we never let a raw
credential-looking token through.

Retry policy: retriable kinds get at most max_retries additional attempts,
exponential backoff capped at 30s. The cap is structural — there is no
code path that retries forever.

The client is stateless and safe for concurrent use (each request gets its
own connection); concurrency is the caller's business.
"""

from __future__ import annotations

import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-chat"

_RETRIABLE_KINDS = {"rate_limit", "server", "network", "timeout"}
_MAX_BACKOFF = 30.0
_SK_RE = re.compile(r"sk-[A-Za-z0-9_\-]{4,}")

# transport(payload: bytes, url: str, headers: dict, timeout: float)
#   -> (status: int, body: bytes). Raises socket.timeout for timeouts and
#   OSError for network failures. Injectable so tests can fault-inject
#   without touching the network (codebase-design: accept dependencies).
Transport = Callable[[bytes, str, dict, float], tuple[int, bytes]]


class LlmError(Exception):
    """A chat request failed. `kind` drives retry and reporting decisions."""

    def __init__(self, kind: str, message: str, status: int | None = None,
                 attempts: int = 1):
        super().__init__(message)
        self.kind = kind
        self.status = status
        self.attempts = attempts

    @property
    def retriable(self) -> bool:
        return self.kind in _RETRIABLE_KINDS

    def __str__(self) -> str:
        # Logs should say what went wrong without help: "auth: bad key".
        return f"{self.kind}: {self.args[0]}"


@dataclass
class ChatResult:
    text: str
    model: str
    usage: dict = None  # type: ignore[assignment]

    def __post_init__(self):
        if self.usage is None:
            self.usage = {}


def config_from_env(env: Mapping[str, str] | None = None) -> dict:
    env = os.environ if env is None else env
    base_url = env.get("CAREOS_LLM_BASE_URL", DEFAULT_BASE_URL).rstrip("/")
    try:
        timeout = float(env.get("CAREOS_LLM_TIMEOUT", "60"))
        max_retries = int(env.get("CAREOS_LLM_MAX_RETRIES", "3"))
    except ValueError as e:
        raise LlmError("config", f"bad CAREOS_LLM_TIMEOUT/MAX_RETRIES: {e}")
    if timeout <= 0 or max_retries < 0:
        raise LlmError("config", "CAREOS_LLM_TIMEOUT must be > 0 and "
                                 "CAREOS_LLM_MAX_RETRIES >= 0")
    return {
        "base_url": base_url,
        "api_key": env.get("CAREOS_LLM_API_KEY", ""),
        "model": env.get("CAREOS_LLM_MODEL", DEFAULT_MODEL),
        "timeout": timeout,
        "max_retries": max_retries,
    }


def redact(text: str, api_key: str = "") -> str:
    """Mask the configured key and any sk- token in a provider message."""
    if api_key:
        text = text.replace(api_key, "<redacted>")
    return _SK_RE.sub("<redacted-key>", text)


def _http_transport(payload: bytes, url: str, headers: dict,
                    timeout: float) -> tuple[int, bytes]:
    """Default transport: urllib POST. Per-socket timeout, stdlib only."""
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except TimeoutError as e:
        raise TimeoutError(f"timed out after {timeout}s") from e
    except urllib.error.URLError:
        # Keep the URLError type so the caller can classify a wrapped
        # timeout via .reason instead of lumping it into network errors.
        raise
    except OSError as e:
        # The caller prefixes the kind ("network:"); don't double the text.
        raise OSError(str(e)) from e


class LlmClient:
    """Minimal OpenAI-compatible chat client with a hard retry cap."""

    def __init__(self, base_url: str = "", api_key: str = "",
                 model: str = "", timeout: float | None = None,
                 max_retries: int | None = None,
                 transport: Transport | None = None):
        cfg = config_from_env()
        self.base_url = (base_url or cfg["base_url"]).rstrip("/")
        self.api_key = api_key or cfg["api_key"]
        self.model = model or cfg["model"]
        self.timeout = cfg["timeout"] if timeout is None else timeout
        self.max_retries = cfg["max_retries"] if max_retries is None else max_retries
        self.transport = transport or _http_transport

    def _error_body(self, body: bytes) -> str:
        try:
            data = json.loads(body)
            msg = data.get("error", {}).get("message", "") or str(data)
        except (json.JSONDecodeError, AttributeError):
            msg = body.decode("utf-8", errors="replace")[:300]
        return redact(str(msg), self.api_key)

    def _classify(self, status: int, body: bytes) -> LlmError:
        """Non-2xx status -> typed LlmError with a redacted message."""
        msg = self._error_body(body)
        if status in (401, 403):
            return LlmError("auth", f"authentication rejected (HTTP {status}): {msg}",
                            status=status)
        if status == 429:
            return LlmError("rate_limit", f"rate limited (HTTP 429): {msg}",
                            status=status)
        if status >= 500:
            return LlmError("server", f"provider error (HTTP {status}): {msg}",
                            status=status)
        return LlmError("http", f"request rejected (HTTP {status}): {msg}",
                        status=status)

    def _once(self, payload: dict) -> ChatResult:
        url = self.base_url + "/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            status, raw = self.transport(body, url, headers, self.timeout)
        except TimeoutError as e:
            raise LlmError("timeout", f"request timed out: {e}") from e
        except urllib.error.URLError as e:
            # urllib wraps handshake/connect timeouts in URLError, so the
            # wrapped reason decides the kind (URLError is an OSError and
            # must be handled before the generic branch).
            reason = e.reason
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise LlmError("timeout", f"request timed out: {reason}") from e
            raise LlmError("network", f"{e}") from e
        except OSError as e:
            raise LlmError("network", f"{e}") from e
        if status != 200:
            raise self._classify(status, raw)
        return self._parse_ok(raw)

    def _parse_ok(self, raw: bytes) -> ChatResult:
        try:
            data = json.loads(raw)
            choices = data.get("choices") or []
            content = choices[0].get("message", {}).get("content")
        except (json.JSONDecodeError, IndexError, AttributeError) as e:
            raise LlmError("bad_response",
                           f"provider returned an unparseable 200 body: "
                           f"{redact(raw.decode('utf-8', errors='replace')[:200], self.api_key)}"
                           ) from e
        if not isinstance(content, str) or not content.strip():
            raise LlmError("bad_response", "provider returned empty message content")
        return ChatResult(
            text=content,
            model=str(data.get("model", "")),
            usage=dict(data.get("usage") or {}),
        )

    def chat(self, messages: list[dict], *, json_mode: bool = False,
             temperature: float | None = None, max_tokens: int | None = None,
             system: str = "") -> ChatResult:
        """One chat completion with the retry policy.

        Raises LlmError (kind in the docstring table). Never retries auth/
        http/bad_response errors; retriable kinds stop after max_retries.
        """
        if not self.api_key:
            raise LlmError("config", "no API key — set CAREOS_LLM_API_KEY")
        if not messages:
            raise LlmError("config", "messages must not be empty")
        payload: dict[str, Any] = {"model": self.model, "messages": messages,
                                   "stream": False}
        if system:
            payload["messages"] = [{"role": "system", "content": system}] + list(messages)
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        attempts = 0
        last: LlmError | None = None
        while attempts <= self.max_retries:
            attempts += 1
            try:
                return self._once(payload)
            except LlmError as e:
                last = e
                if not e.retriable or attempts > self.max_retries:
                    break
                backoff = min(2.0 ** (attempts - 1), _MAX_BACKOFF)
                time.sleep(backoff)
        assert last is not None
        last.attempts = attempts
        raise last

    def complete_json(self, messages: list[dict], **kwargs) -> dict:
        """Chat in JSON mode and parse the response into a dict.

        Tolerates markdown fences and prose around the JSON object; raises
        LlmError(kind='bad_response') when no JSON object can be found.
        """
        result = self.chat(messages, json_mode=True, **kwargs)
        text = result.text.strip()
        # Strip ```json ... ``` fences if the model wrapped its answer.
        fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
        if fence:
            text = fence.group(1)
        for start in ("{", "["):
            i = text.find(start)
            if i >= 0:
                text = text[i:]
                break
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            # Last resort: take the outermost balanced {...} slice.
            i, depth, end = -1, 0, -1
            for pos, ch in enumerate(text):
                if ch == "{":
                    if i < 0:
                        i = pos
                    depth += 1
                elif ch == "}" and i >= 0:
                    depth -= 1
                    if depth == 0:
                        end = pos
                        break
            if i >= 0 and end > i:
                try:
                    value = json.loads(text[i:end + 1])
                except json.JSONDecodeError as e:
                    raise LlmError("bad_response",
                                   f"model output is not valid JSON: {e}") from e
            else:
                raise LlmError("bad_response", "model output contains no JSON object")
        if not isinstance(value, dict):
            raise LlmError("bad_response",
                           f"expected a JSON object, got {type(value).__name__}")
        return value


def get_client() -> LlmClient:
    """Build a client from the environment (raises LlmError('config')
    when CAREOS_LLM_API_KEY is missing)."""
    return LlmClient()
