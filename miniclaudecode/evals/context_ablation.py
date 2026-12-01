"""Reproducible ablation for context-retrieval strategies."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from miniclaudecode.evals.context_retrieval import (
    ContextRetrievalGoldCase,
    RetrievedContext,
    estimate_context_tokens,
    evaluate_context_retrieval,
)
from miniclaudecode.memory.context_builder import ContextBuilder
from miniclaudecode.memory.store import MemoryStore

ABLATION_STRATEGIES = ("keyword", "hybrid", "hybrid_graph")


def run_context_retrieval_ablation(
    cases: Sequence[ContextRetrievalGoldCase],
    store: MemoryStore,
    *,
    strategies: Sequence[str] = ABLATION_STRATEGIES,
    ks: Sequence[int] = (1, 3, 5),
    end_to_end_successes: Mapping[str, bool] | None = None,
) -> dict[str, Any]:
    """Compare retrieval strategies on one gold dataset and optional task outcomes."""
    requested = tuple(strategies)
    if not requested or any(strategy not in ABLATION_STRATEGIES for strategy in requested):
        raise ValueError("strategies must use known context-retrieval ablation modes.")

    modes: dict[str, dict[str, Any]] = {}
    for strategy in requested:
        builder = ContextBuilder(store, retrieval_strategy=strategy)
        retrieved = {
            case.id: [
                RetrievedContext(
                    item.path,
                    estimate_context_tokens(
                        f"{item.path}\n{item.language}\n{' '.join(item.symbols)}\n{item.summary}"
                    ),
                )
                for item in builder.build(case.task).file_summaries
            ]
            for case in cases
        }
        metrics = evaluate_context_retrieval(cases, retrieved, ks=ks)
        modes[strategy] = {
            "retrieval": metrics,
            "end_to_end": _end_to_end_association(cases, retrieved, end_to_end_successes),
        }

    return {
        "schema_version": 1,
        "experiment": "context_retrieval_ablation",
        "strategies": list(requested),
        "case_count": len(cases),
        "modes": modes,
        "notes": [
            "End-to-end association is reported only when externally observed task outcomes are supplied.",
            "Association is descriptive and does not establish retrieval as the causal factor.",
        ],
    }


def _end_to_end_association(
    cases: Sequence[ContextRetrievalGoldCase],
    retrieved: Mapping[str, Sequence[RetrievedContext]],
    outcomes: Mapping[str, bool] | None,
) -> dict[str, Any]:
    if outcomes is None:
        return {"available": False, "reason": "No externally observed task outcomes supplied."}
    observed = [case for case in cases if case.id in outcomes]
    if not observed:
        return {"available": False, "reason": "No gold cases matched supplied task outcomes."}
    complete = []
    successful = []
    for case in observed:
        paths = {item.path.replace("\\", "/") for item in retrieved.get(case.id, ())}
        complete.append(set(case.relevant_paths) <= paths)
        successful.append(bool(outcomes[case.id]))
    return {
        "available": True,
        "observed_cases": len(observed),
        "task_success_rate": round(sum(successful) / len(successful), 6),
        "success_rate_when_context_complete": _conditional_rate(successful, complete, True),
        "success_rate_when_context_incomplete": _conditional_rate(successful, complete, False),
    }


def _conditional_rate(successful: list[bool], complete: list[bool], target: bool) -> float | None:
    values = [success for success, is_complete in zip(successful, complete) if is_complete == target]
    return round(sum(values) / len(values), 6) if values else None
