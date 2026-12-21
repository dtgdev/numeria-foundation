"""Name-based call graph: which functions can reach a Canon write
(Canon Write Access Hardening §5.1 item 3; the Phase 0 inventory method).

Approximate by design: a call ``x.publish(...)`` links to *every*
function named ``publish``. It over-reports (name collisions) and never
under-reports a direct call chain, so the static test treats every hit as
"may write Canon" and lists the verified false positives by name.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from pathlib import Path

#: Calls that write Canon through the integrity path.
SINKS = frozenset({"open_canon_write", "studio_canon_write", "CanonWrite", "update_record_file", "rewrite_record"})

#: Functions that write files into knowledge/ directly, outside CanonWrite
#: (Phase 0 inventory: G3/G4 bypasses and media files; A-2 moves them onto
#: CanonWrite). Name-based analysis can't see a path's destination, so these
#: are listed explicitly and treated as sinks too.
DIRECT_KNOWLEDGE_WRITERS = frozenset(
    {
        "packages/numeria-forge/src/numeria_forge/production/release.py:release_book",
        "packages/numeria-forge/src/numeria_forge/commands/animation.py:edit_command",
        "apps/studio/backend/app/services/artwork_authoring_service.py:ArtworkAuthoringService.attach_asset",
    }
)


def _sources(root: Path) -> list[Path]:
    return [
        root / "apps/studio/backend/app",
        root / "packages/numeria-forge/src/numeria_forge",
    ]


class CallGraph:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.defs: dict[str, list[str]] = defaultdict(list)
        self.calls: dict[str, set[str]] = {}
        self.reach: dict[str, str] = {}
        sinks: dict[str, set[str]] = {}
        for base in _sources(root):
            for path in sorted(base.rglob("*.py")):
                rel = path.relative_to(root).as_posix()
                try:
                    tree = ast.parse(path.read_text(encoding="utf-8"))
                except SyntaxError:
                    continue
                self._visit(rel, tree, [], sinks)
        for qualname, found in sinks.items():
            if found:
                self.reach[qualname] = "sink:" + ",".join(sorted(found))
        for qualname in DIRECT_KNOWLEDGE_WRITERS:
            if qualname in self.calls:
                self.reach[qualname] = "sink:direct-knowledge-write"
        changed = True
        while changed:
            changed = False
            for qualname, names in self.calls.items():
                if qualname in self.reach:
                    continue
                for name in sorted(names):
                    target = next((t for t in self.defs.get(name, []) if t in self.reach and t != qualname), None)
                    if target:
                        self.reach[qualname] = target
                        changed = True
                        break

    def _visit(self, module: str, node: ast.AST, stack: list[str], sinks: dict[str, set[str]]) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qualname = f"{module}:{'.'.join([*stack, child.name])}"
                self.defs[child.name].append(qualname)
                names: set[str] = set()
                found: set[str] = set()
                for inner in ast.walk(child):
                    if isinstance(inner, ast.Call):
                        func = inner.func
                        name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else None
                        if name:
                            names.add(name)
                            if name in SINKS:
                                found.add(name)
                self.calls[qualname] = names
                sinks[qualname] = found
                self._visit(module, child, [*stack, child.name], sinks)
            elif isinstance(child, ast.ClassDef):
                self._visit(module, child, [*stack, child.name], sinks)
            else:
                self._visit(module, child, stack, sinks)

    def chain(self, qualname: str) -> list[str]:
        out = [qualname]
        seen = {qualname}
        while qualname in self.reach and not self.reach[qualname].startswith("sink:"):
            qualname = self.reach[qualname]
            if qualname in seen:
                break
            seen.add(qualname)
            out.append(qualname)
        if qualname in self.reach:
            out.append(self.reach[qualname])
        return out
