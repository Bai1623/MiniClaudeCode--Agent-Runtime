"""Versioned gold data and metrics for context-retrieval evaluation."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONTEXT_RETRIEVAL_GOLD_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class ContextRetrievalGoldCase:
    id: str
    task: str
    relevant_paths: tuple[str, ...]

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> ContextRetrievalGoldCase:
        required = {"id", "task", "relevant_paths"}
        if set(value) != required:
            raise ValueError("Gold cases must contain only id, task, and relevant_paths.")
        case_id = value["id"]
        task = value["task"]
        paths = value["relevant_paths"]
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("Gold case id must be a non-empty string.")
        if not isinstance(task, str) or not task.strip():
            raise ValueError("Gold case task must be a non-empty string.")
        if not isinstance(paths, list) or not paths or not all(
            isinstance(path, str) and path.strip() for path in paths
        ):
            raise ValueError("Gold case relevant_paths must be a non-empty list of strings.")
        normalized_paths = tuple(path.replace("\\", "/") for path in paths)
        if len(set(normalized_paths)) != len(normalized_paths):
            raise ValueError("Gold case relevant_paths must not contain duplicates.")
        return cls(case_id.strip(), task.strip(), normalized_paths)


@dataclass(frozen=True)
class RetrievedContext:
    path: str
    token_count: int

    def __post_init__(self) -> None:
        if self.token_count < 0:
            raise ValueError("token_count must not be negative.")


def load_context_retrieval_gold(path: str | Path) -> list[ContextRetrievalGoldCase]:
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict) or set(value) != {"schema_version", "cases"}:
        raise ValueError("Gold dataset must contain schema_version and cases.")
    if value["schema_version"] != CONTEXT_RETRIEVAL_GOLD_SCHEMA_VERSION:
        raise ValueError("Unsupported context-retrieval gold schema version.")
    raw_cases = value["cases"]
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("Gold dataset cases must be a non-empty list.")
    cases = [ContextRetrievalGoldCase.from_dict(item) for item in raw_cases if isinstance(item, dict)]
    if len(cases) != len(raw_cases) or len({case.id for case in cases}) != len(cases):
        raise ValueError("Gold dataset case ids must be unique objects.")
    return cases


def evaluate_context_retrieval(
    cases: Sequence[ContextRetrievalGoldCase],
    retrieved: Mapping[str, Sequence[RetrievedContext]],
    ks: Sequence[int] = (1, 3, 5),
) -> dict[str, Any]:
    """Compute macro Recall@K, Precision@K, MRR, and context-token occupancy."""
    if not cases:
        raise ValueError("At least one gold case is required.")
    normalized_ks = tuple(sorted(set(ks)))
    if not normalized_ks or any(not isinstance(k, int) or k <= 0 for k in normalized_ks):
        raise ValueError("ks must contain positive integers.")

    recall: dict[int, list[float]] = {k: [] for k in normalized_ks}
    precision: dict[int, list[float]] = {k: [] for k in normalized_ks}
    tokens: dict[int, list[int]] = {k: [] for k in normalized_ks}
    reciprocal_ranks: list[float] = []
    for case in cases:
        results = list(retrieved.get(case.id, ()))
        paths = [item.path.replace("\\", "/") for item in results]
        relevant = set(case.relevant_paths)
        reciprocal_ranks.append(_reciprocal_rank(paths, relevant))
        for k in normalized_ks:
            top = paths[:k]
            hits = sum(path in relevant for path in top)
            recall[k].append(hits / len(relevant))
            precision[k].append(hits / k)
            tokens[k].append(sum(item.token_count for item in results[:k]))

    return {
        "schema_version": 1,
        "case_count": len(cases),
        "definitions": {
            "recall_at_k": "Relevant paths retrieved in top K divided by all relevant paths.",
            "precision_at_k": "Relevant paths retrieved in top K divided by K.",
            "mrr": "Mean reciprocal rank of the first relevant path.",
            "context_tokens": "Sum of locally estimated tokens for top-K retrieved contexts.",
        },
        "metrics": {
            "recall_at_k": {str(k): _mean(recall[k]) for k in normalized_ks},
            "precision_at_k": {str(k): _mean(precision[k]) for k in normalized_ks},
            "mrr": _mean(reciprocal_ranks),
            "context_tokens": {
                str(k): {"mean": _mean(tokens[k]), "total": sum(tokens[k])}
                for k in normalized_ks
            },
        },
    }


def estimate_context_tokens(text: str) -> int:
    """Use the same conservative mixed-language estimate as conversation budgeting."""
    cjk_chars = sum(1 for char in text if "\u4e00" <= char <= "\u9fff")
    return cjk_chars + math.ceil((len(text) - cjk_chars) / 4) if text else 0


def _reciprocal_rank(paths: Sequence[str], relevant: set[str]) -> float:
    for index, path in enumerate(paths, start=1):
        if path in relevant:
            return 1 / index
    return 0.0


def _mean(values: Sequence[float]) -> float:
    return round(sum(values) / len(values), 6) if values else 0.0
