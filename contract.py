"""Bounded synthetic mock-only consumer. Launch through sandbox.py."""
import hashlib
import contextlib
from importlib import metadata
import inspect
import json
import os
from pathlib import Path
import sys

VERSION = "1.106.5"
SOURCE_HASHES = {
    "main.py": "e83e4178cfac47a23b5fa0cb548556042c4a3b02ed8a8596cfe9a9d25d94fb2e",
    "__init__.py": "63776514534e49849bf20225e39881375b8f8d5b9727ead57feb297cabdfdbe5",
}
CASES = [{"id": "a", "mock": "alpha", "expected": "alpha"},
         {"id": "b", "mock": "beta", "expected": "other"}]


def validate(cases):
    if type(cases) is not list or not cases:
        raise ValueError("invalid cases")
    ids = set()
    for case in cases:
        if type(case) is not dict or set(case) != {"id", "mock", "expected"}:
            raise ValueError("invalid fields")
        for key in ("id", "mock", "expected"):
            value = case[key]
            if type(value) is not str or not value or len(value.encode("utf-8")) > 4096:
                raise ValueError("invalid string")
        if case["mock"].startswith(("litellm.", "Exception:")) or case["id"] in ids:
            raise ValueError("reserved mock or duplicate id")
        ids.add(case["id"])


def classify(response, expected):
    if not response.choices:
        return "missing_choice"
    return "match" if response.choices[0].message.content == expected else "mismatch"


def report(cases, helper):
    validate(cases)
    rows = []
    for case in sorted(cases, key=lambda item: item["id"]):
        response = helper(model="synthetic", messages=[], stream=False,
                          logging=None, mock_response=case["mock"])
        rows.append({"id": case["id"], "result": classify(response, case["expected"])})
    return {"cases": rows, "counts": {key: sum(row["result"] == key for row in rows)
                                     for key in ("match", "mismatch", "missing_choice")}}


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":")) + "\n"


@contextlib.contextmanager
def quiet_sdk():
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        yield


def verified_helper():
    if sys.platform != "linux" or "Seccomp:\t2" not in Path("/proc/self/status").read_text():
        raise RuntimeError("kernel containment required")
    if os.environ.get("LITELLM_MODE") != "PRODUCTION" or os.environ.get("OTEL_SDK_DISABLED") != "true":
        raise RuntimeError("isolated launcher required")
    distribution = metadata.distribution("litellm")
    if distribution.version != VERSION:
        raise RuntimeError("package version differs")
    package = Path(distribution.locate_file("litellm")).resolve()
    if not package.is_relative_to(Path(sys.prefix).resolve()):
        raise RuntimeError("package outside disposable environment")
    for filename, expected in SOURCE_HASHES.items():
        if hashlib.sha256((package / filename).read_bytes()).hexdigest() != expected:
            raise RuntimeError("package source differs from pin")
    with quiet_sdk():
        import litellm
        from litellm.main import mock_completion
    litellm.suppress_debug_info = True
    if Path(inspect.getfile(mock_completion)).resolve() != package / "main.py":
        raise RuntimeError("helper origin differs")
    expected_names = ("model", "messages", "stream", "n", "mock_response", "mock_tool_calls",
                      "mock_timeout", "logging", "custom_llm_provider", "timeout", "prompt_tokens", "kwargs")
    parameters = inspect.signature(mock_completion).parameters
    if tuple(parameters) != expected_names or parameters["stream"].default is not False:
        raise RuntimeError("helper signature differs")
    if any(getattr(litellm, key, []) for key in ("callbacks", "success_callback", "failure_callback",
                                               "input_callback")):
        raise RuntimeError("unexpected logging callbacks")
    return mock_completion


def main():
    try:
        if sys.argv[1:]:
            raise ValueError("no provider modes accepted")
        with quiet_sdk():
            helper = verified_helper()
            output = encode(report(CASES, helper))
    except Exception:
        sys.stderr.write("mock contract failed\n")
        return 2
    sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
