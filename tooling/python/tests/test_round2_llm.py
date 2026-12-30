"""A status code in a path or an id is not a transient LLM failure."""
import pytest

import llm_backend


@pytest.mark.parametrize("msg, transient", [
    ("HTTP 529: overloaded", True),
    ("error 429", True),
    ("status=503.", True),
    ("upstream returned 500 Internal Server Error", True),
    ("request timed out", True),
    ("/work/agent-a04ff34615f15c529/.venv/bin/python: unknown option --bad-flag", False),
    ("no such file: /data/run-429/input.json", False),
    ("invalid value 15290 for --max-tokens", False),
    ("model claude-x-20250299 not found", False),
])
def test_status_code_is_matched_as_a_number_of_its_own(msg, transient):
    assert llm_backend._is_transient(msg) is transient
