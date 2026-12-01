"""Tests for context-retrieval strategy ablation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from miniclaudecode.evals.context_ablation import run_context_retrieval_ablation
from miniclaudecode.evals.context_retrieval import ContextRetrievalGoldCase
from miniclaudecode.memory import FileSummary, MemoryStore


class TestContextRetrievalAblation(unittest.TestCase):
    def test_compares_requested_strategies_and_external_task_outcomes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = MemoryStore(Path(tmpdir) / "memory")
            store.write_file_summary(_summary("src/context.py", ["ContextBudget"], "Context budget."))
            store.write_file_summary(_summary("src/other.py", ["Other"], "Unrelated file."))
            cases = [ContextRetrievalGoldCase("context", "fix context budget", ("src/context.py",))]

            report = run_context_retrieval_ablation(
                cases,
                store,
                strategies=("keyword", "hybrid"),
                ks=(1,),
                end_to_end_successes={"context": True},
            )

        self.assertEqual(set(report["modes"]), {"keyword", "hybrid"})
        self.assertEqual(report["modes"]["hybrid"]["retrieval"]["metrics"]["mrr"], 1.0)
        self.assertTrue(report["modes"]["hybrid"]["end_to_end"]["available"])
        self.assertEqual(report["modes"]["hybrid"]["end_to_end"]["task_success_rate"], 1.0)

    def test_rejects_unknown_strategy(self):
        case = ContextRetrievalGoldCase("context", "fix context", ("src/context.py",))
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaises(ValueError):
                run_context_retrieval_ablation([case], MemoryStore(Path(tmpdir)), strategies=("unknown",))


def _summary(path: str, symbols: list[str], summary: str) -> FileSummary:
    return FileSummary(
        path=path,
        sha256="a" * 64,
        size_bytes=1,
        updated_at="2026-12-01T00:00:00Z",
        language="python",
        symbols=symbols,
        summary=summary,
    )
