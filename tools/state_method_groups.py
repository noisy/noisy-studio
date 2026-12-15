"""Group ListenerState methods by what they share, and map fix commits onto them.

Run with ``uv run --frozen python tools/state_method_groups.py`` for the
groups, or add ``--fixes "90 days ago"`` to map every ``fix`` commit that
touched ``listener/state.py`` since then onto those groups (audit, thesis 6).

Two methods are in one group when they use the same ``self`` field or one
names the other. ``_lock`` is ignored: nearly every method takes it, so it
says nothing about what a method is about. ``__init__`` assigns every field,
so it joins no group. The largest group is called the core.

A commit's removed lines are placed in its parent's file and its added lines
in its own file. Only code counts: blank lines, comments and docstrings are
skipped. A code line then counts for:

- the method it is in;
- in ``__init__``, the group of the field it assigns;
- at module level, every method that uses the name it defines and every
  field ``__init__`` sets from it (a constant such as ``MIN_END_SILENCE_MS``
  belongs to the setter that clamps with it). Imports count for nothing.

Method and field names are then looked up in the groups of the current file.
A method that no longer exists is reported with the group it had then.
"""
from __future__ import annotations

import argparse
import ast
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

PATH = "src/noisy_studio/listener/state.py"
OLD_PATHS = ("src/noisy_coding/listener/state.py",)
CLASS = "ListenerState"
IGNORED_FIELDS = frozenset({"_lock"})
CORE = "core"
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


@dataclass
class Shape:
    """One version of the class: its groups and what each line belongs to."""

    lines: list[str] = field(default_factory=list)
    methods: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    fields: set[str] = field(default_factory=set)  # self fields that some method uses
    lock_users: set[str] = field(default_factory=set)
    group_of: dict[str, str] = field(default_factory=dict)  # method or field -> group label
    groups: dict[str, list[str]] = field(default_factory=dict)  # label -> methods
    init_fields: dict[int, set[str]] = field(default_factory=dict)  # __init__ line -> fields it assigns
    statements: list[tuple[int, int, str]] = field(default_factory=list)  # class members and module statements
    module_names: dict[int, set[str]] = field(default_factory=dict)  # module statement start -> names defined
    users_of: dict[str, set[str]] = field(default_factory=dict)  # module name -> methods and fields using it
    init_only: set[str] = field(default_factory=set)  # fields __init__ sets that no method uses
    prose: set[int] = field(default_factory=set)  # docstring lines

    def owner(self, line: int) -> tuple[int, int, str] | None:
        """The statement a code line belongs to; None for blank lines, comments and docstrings."""
        text = self.lines[line - 1].strip() if 0 < line <= len(self.lines) else ""
        if not text or text.startswith("#") or line in self.prose:
            return None
        return next(((s, e, w) for s, e, w in self.statements if s <= line <= e), None)

    def members(self, line: int) -> set[str]:
        """Method and field names a changed line counts for; ``module:<names>`` when no method uses them."""
        found = self.owner(line)
        if found is None:
            return set()
        start, _end, what = found
        if what == "__init__":
            return {f"field:{name}" for name in self.init_fields.get(line, set())}
        if what.startswith("method:"):
            return {what}
        if what == "module":
            names = self.module_names.get(start)
            if names is None:
                return {"import"}
            users = set().union(*(self.users_of.get(name, set()) for name in names)) if names else set()
            return users or {"module:" + ",".join(sorted(names))}
        return {what}


class _Finder:
    def __init__(self) -> None:
        self.parent: list[int] = []
        self.index: dict[str, int] = {}

    def node(self, name: str) -> int:
        if name not in self.index:
            self.index[name] = len(self.parent)
            self.parent.append(len(self.parent))
        return self.index[name]

    def root(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def join(self, a: str, b: str) -> None:
        self.parent[self.root(self.node(a))] = self.root(self.node(b))


def _self_names(node: ast.AST) -> set[str]:
    return {n.attr for n in ast.walk(node)
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "self"}


def _span(node: ast.stmt) -> tuple[int, int]:
    decorators = getattr(node, "decorator_list", [])
    return min([node.lineno, *(d.lineno for d in decorators)]), node.end_lineno or node.lineno


def _defined(node: ast.stmt) -> set[str] | None:
    """Names a module statement defines; None for an import."""
    if isinstance(node, ast.Import | ast.ImportFrom):
        return None
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return {node.name}
    if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        return {n.id for target in targets for n in ast.walk(target) if isinstance(n, ast.Name)}
    return set()


def _docstring_lines(tree: ast.AST) -> set[int]:
    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                lines.update(range(first.lineno, (first.end_lineno or first.lineno) + 1))
    return lines


def analyse(source: str) -> Shape:
    tree = ast.parse(source)
    body = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == CLASS)
    shape = Shape(lines=source.splitlines(), prose=_docstring_lines(tree))
    functions = [n for n in body.body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]
    used = {f.name: set() for f in functions}
    for function in functions:
        start, end = _span(function)
        shape.methods.setdefault(function.name, []).append((start, end))
        shape.statements.append((start, end, "__init__" if function.name == "__init__" else f"method:{function.name}"))
        used[function.name] |= _self_names(function)
        if function.name != "__init__":
            for name in {n.id for n in ast.walk(function) if isinstance(n, ast.Name)}:
                shape.users_of.setdefault(name, set()).add(f"method:{function.name}")
    for node in body.body:
        if node not in functions:
            shape.statements.append((*_span(node), "class"))
    for node in tree.body:
        if node is not body:
            start, end = _span(node)
            shape.statements.append((start, end, "module"))
            shape.module_names[start] = _defined(node)
    shape.statements.sort()
    methods = set(used) - {"__init__"}
    shape.fields = set().union(*(used[m] for m in methods)) - set(used)
    shape.lock_users = {m for m in methods if "_lock" in used[m]}
    finder = _Finder()
    for method in methods:
        finder.node(method)
        for name in used[method] - IGNORED_FIELDS:
            finder.join(method, name)
    members: dict[int, list[str]] = {}
    for method in methods:
        members.setdefault(finder.root(finder.index[method]), []).append(method)
    largest = max(members, key=lambda root: len(members[root]))
    for root, group in members.items():
        fields = {f for f in shape.fields - IGNORED_FIELDS if finder.root(finder.index[f]) == root}
        label = CORE if root == largest else ("fields " + ", ".join(sorted(fields)) if fields
                                              else "method " + ", ".join(sorted(group)))
        shape.groups[label] = sorted(group)
        for name in [*group, *fields]:
            shape.group_of[name] = label
    init = next(f for f in functions if f.name == "__init__")
    for node in ast.walk(init):
        if isinstance(node, ast.Assign | ast.AnnAssign | ast.AugAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            assigned = set().union(*(_self_names(t) for t in targets))
            for line in range(node.lineno, (node.end_lineno or node.lineno) + 1):
                shape.init_fields.setdefault(line, set()).update(assigned)
            if node.value is not None:
                for name in {n.id for n in ast.walk(node.value) if isinstance(n, ast.Name)}:
                    shape.users_of.setdefault(name, set()).update(f"field:{f}" for f in assigned)
    shape.init_only = set().union(*shape.init_fields.values()) - shape.fields
    return shape


def git(*args: str) -> str:
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def file_at(revision: str) -> str | None:
    for path in (PATH, *OLD_PATHS):
        try:
            return git("show", f"{revision}:{path}")
        except subprocess.CalledProcessError:
            continue
    return None


def changed_lines(sha: str) -> tuple[list[int], list[int]]:
    """Removed lines (parent numbering) and added lines (commit numbering)."""
    diff = git("show", "--format=", "-U0", sha, "--", PATH, *OLD_PATHS)
    removed: list[int] = []
    added: list[int] = []
    for line in diff.splitlines():
        match = HUNK.match(line)
        if match:
            old_start, old_count, new_start, new_count = (int(v) if v is not None else 1 for v in match.groups())
            removed += range(old_start, old_start + old_count)
            added += range(new_start, new_start + new_count)
    return removed, added


def fix_commits(since: str) -> list[tuple[str, str, str]]:
    log = git("log", f"--since={since}", "--format=%H%x09%ad%x09%s", "--date=short", "--", PATH, *OLD_PATHS)
    rows = [line.split("\t", 2) for line in log.splitlines() if line]
    return [(sha, date, subject) for sha, date, subject in rows if re.match(r"fix(\(|:|!)", subject)]


def classify(names: set[str], head: Shape, then: Shape) -> tuple[set[str], set[str], set[str]]:
    """Groups at HEAD; names HEAD no longer has (with their group then); the rest."""
    groups, gone, other = set(), set(), set()
    for item in names:
        what, _, name = item.partition(":")
        if what in ("method", "field") and name in head.group_of:
            groups.add(head.group_of[name])
        elif what == "field" and name in head.init_only:
            other.add(f"field {name} (set by __init__, used only outside the class)")
        elif what in ("method", "field"):
            gone.add(f"{what} {name} (then {then.group_of.get(name, 'in no group')})")
        else:
            other.add(item)
    return groups, gone, other


def report_groups(head: Shape) -> None:
    methods = [m for m in head.methods if m != "__init__"]
    small = {label: members for label, members in head.groups.items() if label != CORE}
    pairs = sum(len(m) == 2 for m in small.values())
    print(f"{len(methods)} methods without __init__; {len(head.fields)} fields used by them (with _lock); "
          f"{len(head.lock_users)} use _lock; {len(head.groups)} groups; core {len(head.groups[CORE])}; "
          f"outside the core {sum(map(len, small.values()))} methods, of which {pairs} pairs and "
          f"{sum(len(m) == 1 for m in small.values())} singles")
    for label, members in sorted(head.groups.items(), key=lambda item: (-len(item[1]), item[0])):
        print(f"  [{len(members):3}] {label}: " + (f"{len(members)} methods" if label == CORE else ", ".join(members)))


def report_fixes(head: Shape, since: str) -> None:
    commits = fix_commits(since)
    small_hits = pair_hits = 0
    print(f"\n{len(commits)} fix commits touching {PATH} since {since!r}:")
    for sha, date, subject in commits:
        removed, added = changed_lines(sha)
        before_source, after_source = file_at(f"{sha}^"), file_at(sha)
        before = analyse(before_source) if before_source else Shape()
        after = analyse(after_source) if after_source else Shape()
        names = set().union(*(before.members(n) for n in removed), *(after.members(n) for n in added))
        groups, gone, other = classify(names, head, after if after_source else before)
        small = sorted(g for g in groups if g != CORE)
        small_hits += bool(small)
        pair_hits += any(len(head.groups[g]) == 2 for g in small)
        print(f"- {sha[:8]} {date} {subject}")
        print(f"    core: {'yes' if CORE in groups else 'no'}; outside the core: {small or 'none'}"
              + (f"; gone at HEAD: {sorted(gone)}" if gone else "")
              + (f"; elsewhere: {sorted(other)}" if other else ""))
    print(f"\ncommits touching a group outside the core: {small_hits} of {len(commits)}")
    print(f"commits touching a getter/setter pair: {pair_hits} of {len(commits)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fixes", metavar="SINCE", help='map fix commits since this git date, e.g. "90 days ago"')
    args = parser.parse_args()
    head = analyse(Path(PATH).read_text(encoding="utf-8"))
    report_groups(head)
    if args.fixes:
        report_fixes(head, args.fixes)


if __name__ == "__main__":
    main()
