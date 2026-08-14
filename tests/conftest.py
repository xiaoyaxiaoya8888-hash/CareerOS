import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def _hermetic_llm_env(monkeypatch):
    """The offline suite must not depend on the developer's shell: strip
    every CAREOS_LLM_* variable for the duration of each test so ambient
    config can never change results (LlmClient falls back to the env in
    its constructor). Tests that exercise the env seam set it explicitly."""
    for var in list(os.environ):
        if var.startswith("CAREOS_LLM_"):
            monkeypatch.delenv(var, raising=False)
