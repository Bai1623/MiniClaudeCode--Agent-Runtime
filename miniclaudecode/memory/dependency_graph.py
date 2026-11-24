"""Static Python dependency graph for context expansion."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from miniclaudecode.memory.project_index import ProjectIndex


@dataclass(frozen=True)
class DependencyRelation:
    source_path: str
    target_path: str
    kind: str


class DependencyGraph:
    """Build direct import and imported-symbol call relations from Python files."""

    def __init__(self, project_root: str | Path = ".") -> None:
        self.index = ProjectIndex(project_root)

    def relations(self) -> list[DependencyRelation]:
        python_paths = [path for path in self.index.get_tracked_files() if path.suffix == ".py"]
        modules = {_module_name(path): path.as_posix() for path in python_paths}
        relations: set[DependencyRelation] = set()
        for path in python_paths:
            source_path = path.as_posix()
            try:
                tree = ast.parse((self.index.project_root / path).read_text(encoding="utf-8"))
            except (OSError, SyntaxError, UnicodeDecodeError):
                continue
            imports = _imports_for(tree, _module_name(path))
            for target_module in sorted(set(imports.values())):
                target_path = _resolve_module(target_module, modules)
                if target_path is not None and target_path != source_path:
                    relations.add(DependencyRelation(source_path, target_path, "import"))
            for alias, target_module in _called_imports(tree, imports):
                target_path = _resolve_module(target_module, modules)
                if target_path is not None and target_path != source_path:
                    relations.add(DependencyRelation(source_path, target_path, f"call:{alias}"))
        return sorted(relations, key=lambda item: (item.source_path, item.target_path, item.kind))

    def related_paths(self, paths: list[str]) -> list[str]:
        """Return direct dependencies and dependents in deterministic path order."""
        selected = set(paths)
        related: set[str] = set()
        for relation in self.relations():
            if relation.source_path in selected:
                related.add(relation.target_path)
            if relation.target_path in selected:
                related.add(relation.source_path)
        return sorted(related - selected)


def _module_name(path: Path) -> str:
    parts = list(path.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _imports_for(tree: ast.AST, current_module: str) -> dict[str, str]:
    imports: dict[str, str] = {}
    package = current_module.rpartition(".")[0]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for item in node.names:
                imports[item.asname or item.name.split(".")[0]] = item.name
        elif isinstance(node, ast.ImportFrom):
            base = _resolve_relative_module(node.module or "", package, node.level)
            for item in node.names:
                if item.name == "*":
                    continue
                imports[item.asname or item.name] = f"{base}.{item.name}" if base else item.name
    return imports


def _called_imports(tree: ast.AST, imports: dict[str, str]) -> list[tuple[str, str]]:
    called: list[tuple[str, str]] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in imports:
            called.append((node.func.id, imports[node.func.id]))
        elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
            alias = node.func.value.id
            if alias in imports:
                called.append((f"{alias}.{node.func.attr}", imports[alias]))
    return called


def _resolve_relative_module(module: str, package: str, level: int) -> str:
    if level == 0:
        return module
    parts = package.split(".") if package else []
    parent = parts[: max(0, len(parts) - level + 1)]
    return ".".join(part for part in [*parent, module] if part)


def _resolve_module(module: str, modules: dict[str, str]) -> str | None:
    candidate = module
    while candidate:
        if candidate in modules:
            return modules[candidate]
        candidate = candidate.rpartition(".")[0]
    return None
