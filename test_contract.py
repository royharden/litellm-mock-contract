"""SDK happy path, fail-closed inputs, deterministic output, and mutant rejection."""
import copy
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace
import unittest

c = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("contract.py"))))


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helper = staticmethod(c.verified_helper())

    def test_actual_mock_and_repeatability(self):
        expected = {"cases": [{"id": "a", "result": "match"}, {"id": "b", "result": "mismatch"}],
                    "counts": {"match": 1, "mismatch": 1, "missing_choice": 0}}
        for cases in (c.CASES, list(reversed(c.CASES)), c.CASES):
            self.assertEqual(c.encode(c.report(cases, self.helper)), c.encode(expected))
        self.assertEqual(self.helper(model="synthetic", messages=[], stream=False,
                                     logging=None, mock_response="alpha").choices[0].message.content, "alpha")

    def test_missing_choice_is_only_stubbed_error_path(self):
        calls = []

        def empty(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[])

        result = c.report(c.CASES, empty)
        self.assertEqual(result["counts"], {"match": 0, "mismatch": 0, "missing_choice": 2})
        self.assertEqual(len(calls), 2)

    def test_process_output_is_exact_and_repeatable(self):
        expected = (b'{"cases":[{"id":"a","result":"match"},{"id":"b","result":"mismatch"}],'
                    b'"counts":{"match":1,"mismatch":1,"missing_choice":0}}\n')
        for _ in range(2):
            result = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("contract.py"))],
                                    capture_output=True)
            self.assertEqual(result.returncode, 0, "isolated CLI failed")
            self.assertTrue(result.stdout == expected, "CLI output differs from exact schema bytes")
            self.assertTrue(result.stderr == b"", "CLI emitted unexpected diagnostic output")

    def test_invalid_batch_rejected_before_any_call(self):
        invalid = [None, {}, [], [c.CASES[0], c.CASES[0]]]
        for key, value in (("mock", None), ("mock", ""), ("mock", "x" * 4097),
                           ("mock", "é" * 2049), ("mock", "litellm.RateLimitError"),
                           ("mock", "litellm.ContextWindowExceededError"),
                           ("mock", "litellm.InternalServerError"),
                           ("mock", "Exception: content_filter_policy"),
                           ("mock", "Exception: mock_streaming_error"),
                           ("expected", 1), ("id", ""), ("model", "openai/gpt")):
            case = dict(c.CASES[0], **{key: value})
            invalid.append([c.CASES[1], case])
        missing = copy.deepcopy(c.CASES)
        del missing[1]["mock"]
        invalid.append(missing)
        for cases in invalid:
            with self.subTest(cases=invalid.index(cases)):
                calls = []
                with self.assertRaises(ValueError):
                    c.report(cases, lambda **kwargs: calls.append(kwargs))
                self.assertEqual(calls, [])

    def test_always_match_mutant_killed(self):
        namespace = c.report.__globals__
        original = namespace["classify"]
        namespace["classify"] = lambda response, expected: "match"
        try:
            mutant = c.report(c.CASES, self.helper)
            with self.assertRaises(AssertionError):
                self.assertEqual(mutant["counts"], {"match": 1, "mismatch": 1, "missing_choice": 0})
        finally:
            namespace["classify"] = original


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ContractTests)
    outcome = unittest.TextTestRunner(verbosity=0).run(suite)
    if outcome.wasSuccessful():
        print("5 contract tests passed; always-match mutant killed; kernel probes passed")
    raise SystemExit(not outcome.wasSuccessful())
