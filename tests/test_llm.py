"""Offline tests for careeros/llm.py — fake transports, zero network.

Every error kind, the retry cap, and the redaction rules are exercised
with scripted transports. Real-API behavior is covered separately under
tests/ai_api/ (gated behind CAREOS_LLM_API_KEY).
"""

import json
import threading
import urllib.error

import pytest

from careeros import llm
from careeros.llm import ChatResult, LlmClient, LlmError, redact


def _ok(text="hello", model="fake-model", usage=None):
    body = {"choices": [{"message": {"role": "assistant", "content": text}}],
            "model": model, "usage": usage or {"total_tokens": 7}}
    return 200, json.dumps(body).encode()


def _err(status, message="boom"):
    body = json.dumps({"error": {"message": message}}).encode()
    return status, body


class ScriptedTransport:
    """Returns scripted (status, body) in order; records every call."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []
        self.payloads = []

    def __call__(self, payload, url, headers, timeout):
        self.calls.append((payload, url, headers, timeout))
        self.payloads.append(json.loads(payload))
        if not self.script:
            return _ok("unscripted")
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item  # scripted network failure / timeout
        status, body = item
        if isinstance(body, Exception):
            raise body
        return status, body


def make_client(transport, **kw):
    kw.setdefault("api_key", "sk-test-123456")
    kw.setdefault("model", "fake-model")
    return LlmClient(base_url="https://fake.local", transport=transport, **kw)


class TestChatHappyPath:
    def test_returns_text_model_usage(self):
        t = ScriptedTransport(_ok("答案是 42", model="deepseek-chat",
                                   usage={"total_tokens": 5}))
        c = make_client(t)
        r = c.chat([{"role": "user", "content": "hi"}])
        assert isinstance(r, ChatResult)
        assert r.text == "答案是 42"
        assert r.model == "deepseek-chat"
        assert r.usage["total_tokens"] == 5

    def test_request_shape(self):
        t = ScriptedTransport(_ok())
        c = make_client(t)
        c.chat([{"role": "user", "content": "x"}], json_mode=True,
               temperature=0.2, max_tokens=100, system="sys")
        payload = t.payloads[0]
        assert payload["model"] == "fake-model"
        assert payload["stream"] is False
        assert payload["response_format"] == {"type": "json_object"}
        assert payload["temperature"] == 0.2
        assert payload["max_tokens"] == 100
        assert payload["messages"][0]["role"] == "system"
        url, headers, _timeout = t.calls[0][1], t.calls[0][2], t.calls[0][3]
        assert url == "https://fake.local/chat/completions"
        assert headers["Authorization"] == "Bearer sk-test-123456"


class TestErrorClassification:
    @pytest.mark.parametrize("status,kind", [
        (401, "auth"), (403, "auth"), (400, "http"),
        (404, "http"), (422, "http"),
    ])
    def test_status_to_kind(self, status, kind):
        t = ScriptedTransport(_err(status, "nope"))
        c = make_client(t, max_retries=2)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == kind
        assert ei.value.status == status
        assert ei.value.attempts == 1  # non-retriable kinds: exactly one call
        assert len(t.calls) == 1

    def test_bad_key_body_is_redacted(self):
        # Providers can echo (fragments of) the key in 401 bodies; our
        # error message must never carry a credential-looking token.
        secret = "sk-fake0123456789abcdef0123456789"
        t = ScriptedTransport(_err(401, f"Authentication Fails, Your api "
                                       f"key: {secret} is invalid"))
        c = make_client(t, api_key=secret)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert secret not in str(ei.value)
        assert "sk-" not in str(ei.value)

    def test_malformed_200_body(self):
        t = ScriptedTransport((200, b"<html>not json</html>"))
        c = make_client(t)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "bad_response"
        assert len(t.calls) == 1  # never retried

    def test_empty_choices(self):
        t = ScriptedTransport((200, json.dumps({"choices": []}).encode()))
        c = make_client(t)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "bad_response"

    def test_empty_content(self):
        t = ScriptedTransport((200, json.dumps(
            {"choices": [{"message": {"content": "  "}}]}).encode()))
        c = make_client(t)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "bad_response"

    def test_network_error(self, monkeypatch):
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        t = ScriptedTransport(OSError("connection refused"), OSError("again"),
                              _ok())
        c = make_client(t, max_retries=2)
        r = c.chat([{"role": "user", "content": "x"}])
        assert r.text == "hello"  # recovered within the retry budget

    def test_network_error_exhausts_budget(self, monkeypatch):
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        t = ScriptedTransport(*[OSError("down")] * 4)
        c = make_client(t, max_retries=2)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "network"
        assert ei.value.attempts == 3  # 1 initial + 2 retries, hard cap
        assert len(t.calls) == 3  # never retries beyond the cap

    def test_timeout(self, monkeypatch):
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        t = ScriptedTransport(TimeoutError("too slow"), TimeoutError("again"))
        c = make_client(t, max_retries=1)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "timeout"
        assert ei.value.attempts == 2

    def test_urlerror_wrapping_timeout_is_timeout_kind(self, monkeypatch):
        # urllib wraps handshake/connect timeouts in URLError (an OSError);
        # the wrapped reason must decide the kind (regression: real-API
        # handshake timeout was misclassified as network).
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        wrapped = urllib.error.URLError(TimeoutError("handshake timed out"))
        t = ScriptedTransport(wrapped, TimeoutError("again"))
        c = make_client(t, max_retries=1)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "timeout"
        assert ei.value.attempts == 2

    def test_network_message_has_no_double_prefix(self, monkeypatch):
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        t = ScriptedTransport(*[OSError("<urlopen error timed out>")] * 2)
        c = make_client(t, max_retries=1)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert str(ei.value).count("network error") == 0  # kind prefix only
        assert str(ei.value) == "network: <urlopen error timed out>"

    def test_429_then_success(self, monkeypatch):
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        t = ScriptedTransport(_err(429, "slow down"), _ok("recovered"))
        c = make_client(t, max_retries=2)
        assert c.chat([{"role": "user", "content": "x"}]).text == "recovered"
        assert len(t.calls) == 2

    def test_5xx_exhausts_budget(self, monkeypatch):
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        t = ScriptedTransport(_err(500), _err(502))
        c = make_client(t, max_retries=1)
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "server"
        assert ei.value.attempts == 2

    def test_no_infinite_retry(self, monkeypatch):
        monkeypatch.setattr(llm.time, "sleep", lambda s: None)
        # 20 failures, max_retries=3 -> exactly 4 transport calls.
        t = ScriptedTransport(*[_err(500)] * 20)
        c = make_client(t, max_retries=3)
        with pytest.raises(LlmError):
            c.chat([{"role": "user", "content": "x"}])
        assert len(t.calls) == 4


class TestConfig:
    def test_missing_key(self):
        c = LlmClient(base_url="https://fake.local", transport=ScriptedTransport(),
                      api_key="")
        with pytest.raises(LlmError) as ei:
            c.chat([{"role": "user", "content": "x"}])
        assert ei.value.kind == "config"
        assert "CAREOS_LLM_API_KEY" in str(ei.value)

    def test_empty_messages(self):
        c = make_client(ScriptedTransport())
        with pytest.raises(LlmError) as ei:
            c.chat([])
        assert ei.value.kind == "config"

    def test_constructor_falls_back_to_env(self, monkeypatch):
        # LlmClient() reads config_from_env() as its default source; with
        # no explicit arguments the ambient environment wins. Pinned here
        # deterministically (the suite itself strips CAREOS_LLM_* — see
        # conftest.py — so this test is the only place the fallback runs).
        monkeypatch.setenv("CAREOS_LLM_API_KEY", "sk-env-key")
        monkeypatch.setenv("CAREOS_LLM_BASE_URL", "https://api.example.com/v1/")
        monkeypatch.setenv("CAREOS_LLM_MODEL", "m1")
        c = LlmClient(transport=ScriptedTransport())
        assert c.api_key == "sk-env-key"
        assert c.base_url == "https://api.example.com/v1"
        assert c.model == "m1"

    def test_env_config(self):
        cfg = llm.config_from_env({
            "CAREOS_LLM_BASE_URL": "https://api.example.com/v1/",
            "CAREOS_LLM_API_KEY": "sk-env-key",
            "CAREOS_LLM_MODEL": "m1",
            "CAREOS_LLM_TIMEOUT": "12.5",
            "CAREOS_LLM_MAX_RETRIES": "2",
        })
        assert cfg["base_url"] == "https://api.example.com/v1"
        assert cfg["timeout"] == 12.5
        assert cfg["max_retries"] == 2

    def test_bad_env_values(self):
        with pytest.raises(LlmError) as ei:
            llm.config_from_env({"CAREOS_LLM_TIMEOUT": "fast"})
        assert ei.value.kind == "config"


class TestJsonParsing:
    def test_plain_object(self):
        t = ScriptedTransport(_ok('{"a": 1}'))
        assert make_client(t).complete_json([{"role": "user", "content": "x"}]) == {"a": 1}

    def test_fenced_json(self):
        t = ScriptedTransport(_ok('```json\n{"a": 1}\n```'))
        assert make_client(t).complete_json([{"role": "user", "content": "x"}]) == {"a": 1}

    def test_prose_wrapped_json(self):
        t = ScriptedTransport(_ok('好的，结果如下：\n{"a": 1}\n希望对你有帮助'))
        assert make_client(t).complete_json([{"role": "user", "content": "x"}]) == {"a": 1}

    def test_unbalanced_tail(self):
        t = ScriptedTransport(_ok('{"a": {"b": 1}} extra }'))
        assert make_client(t).complete_json([{"role": "user", "content": "x"}]) == {"a": {"b": 1}}

    def test_no_json(self):
        t = ScriptedTransport(_ok("完全不是 JSON"))
        with pytest.raises(LlmError) as ei:
            make_client(t).complete_json([{"role": "user", "content": "x"}])
        assert ei.value.kind == "bad_response"

    def test_array_rejected(self):
        t = ScriptedTransport(_ok('[1, 2, 3]'))
        with pytest.raises(LlmError) as ei:
            make_client(t).complete_json([{"role": "user", "content": "x"}])
        assert ei.value.kind == "bad_response"


class TestRedaction:
    def test_masks_api_key_and_sk_tokens(self):
        secret = "sk-fake0123456789abcdef0123456789"
        text = f"failed with {secret} and sk-abc123xyz"
        out = redact(text, api_key=secret)
        assert secret not in out
        assert "sk-abc123xyz" not in out
        assert "<redacted>" in out and "<redacted-key>" in out

    def test_plain_text_passes_through(self):
        assert redact("no secrets here") == "no secrets here"


class TestConcurrency:
    def test_parallel_chats(self):
        # The client is stateless; N threads must each get their own
        # request and result without cross-talk.
        transport = ScriptedTransport(*[_ok(f"reply-{i}") for i in range(20)])
        c = make_client(transport, max_retries=0)
        results = {}
        errors = []

        def work(i):
            try:
                results[i] = c.chat([{"role": "user", "content": f"q{i}"}]).text
            except Exception as e:  # noqa: BLE001 - collected for assert below
                errors.append(e)

        threads = [threading.Thread(target=work, args=(i,)) for i in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors
        assert results == {i: f"reply-{i}" for i in range(20)}
        assert len(transport.calls) == 20
