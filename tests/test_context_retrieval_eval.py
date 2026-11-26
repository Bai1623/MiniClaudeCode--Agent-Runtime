"""Tests for versioned context-retrieval gold metrics."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from miniclaudecode.evals import (
    ContextRetrievalGoldCase,
    RetrievedContext,
    estimate_context_tokens,
    evaluate_context_retrieval,
    load_context_retrieval_gold,
)


class TestContextRetrievalEval(unittest.TestCase):
    def test_metrics_include_recall_precision_mrr_and_token_occupancy(self):
        cases = [
            ContextRetrievalGoldCase("one", "task one", ("a.py", "b.py")),
            ContextRetrievalGoldCase("two", "task two", ("c.py",)),
        ]
        report = evaluate_context_retrieval(
            cases,
            {
                "one": [RetrievedContext("a.py", 4), RetrievedContext("x.py", 6)],
                "two": [RetrievedContext("x.py", 3), RetrievedContext("c.py", 5)],
            },
            ks=(1, 2),
        )

        self.assertEqual(report["metrics"]["recall_at_k"], {"1": 0.25, "2": 0.75})
        self.assertEqual(report["metrics"]["precision_at_k"], {"1": 0.5, "2": 0.5})
        self.assertEqual(report["metrics"]["mrr"], 0.75)
        self.assertEqual(report["metrics"]["context_tokens"]["2"], {"mean": 9.0, "total": 18})

    def test_loader_validates_versioned_gold_dataset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "gold.json"
            path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "cases": [{"id": "case", "task": "Task", "relevant_paths": ["src/a.py"]}],
                    }
                ),
                encoding="utf-8",
            )

            cases = load_context_retrieval_gold(path)

        self.assertEqual(cases[0].relevant_paths, ("src/a.py",))

    def test_estimate_context_tokens_counts_cjk_conservatively(self):
        self.assertEqual(estimate_context_tokens("abcd"), 1)
        self.assertEqual(estimate_context_tokens("上下文"), 3)

    def test_invalid_k_is_rejected(self):
        case = ContextRetrievalGoldCase("case", "Task", ("a.py",))
        with self.assertRaises(ValueError):
            evaluate_context_retrieval([case], {}, ks=(0,))


if __name__ == "__main__":
    unittest.main()
