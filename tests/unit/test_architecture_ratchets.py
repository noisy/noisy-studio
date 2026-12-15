"""Ratchets: limits on the shape of the code (audit 2026-12-15, thesis 3).

Each limit starts at the value measured on 2026-12-15 and may only go down.
When a change shrinks something, lower its limit in the same commit so the
gain is kept. Raising a limit needs a reason in the commit message; a ratchet
raised more than twice in 30 days measures the wrong thing and goes away.
"""

import ast
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "src" / "noisy_studio"
DASHBOARD = REPO / "dashboard"

LISTENER_STATE_MAX_METHODS = 202
PROVIDERS_TO_LISTENER_MAX_IMPORTS = 4
HANDLE_POST_MAX_LINES = 723
APP_VUE_MAX_LINES = 528

RULE = (
    "Lower the limit when you shrink it; raising it needs a reason in the "
    "commit message (tests/unit/test_architecture_ratchets.py)."
)


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(), filename=str(path))


def _function(tree: ast.AST, name: str) -> ast.FunctionDef:
    found = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1, f"expected one {name}, found {len(found)}: update this test if it moved"
    return found[0]


def test_listener_state_does_not_grow_new_methods():
    tree = _parse(PACKAGE / "listener" / "state.py")
    (cls,) = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ListenerState"]
    methods = [node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]

    assert len(methods) <= LISTENER_STATE_MAX_METHODS, (
        f"ListenerState has {len(methods)} methods, limit {LISTENER_STATE_MAX_METHODS}. "
        "Put new behaviour in its own module behind the facade, as transcript_queue.py does. " + RULE
    )


def _imported_module(path: Path, node: ast.ImportFrom) -> str:
    if not node.level:
        return node.module or ""
    package = path.relative_to(REPO / "src").parent.parts
    base = package[: len(package) - node.level + 1]
    return ".".join([*base, *([node.module] if node.module else [])])


def _imports_listener(path: Path, node: ast.AST) -> bool:
    if isinstance(node, ast.Import):
        return any(alias.name.startswith("noisy_studio.listener") for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        module = _imported_module(path, node)
        return (
            module == "noisy_studio.listener"
            or module.startswith("noisy_studio.listener.")
            or (module == "noisy_studio" and any(alias.name == "listener" for alias in node.names))
        )
    return False


def test_providers_do_not_import_more_from_the_listener():
    sites = [
        f"{path.relative_to(REPO)}:{node.lineno}"
        for path in sorted((PACKAGE / "providers").rglob("*.py"))
        for node in ast.walk(_parse(path))
        if _imports_listener(path, node)
    ]

    assert len(sites) <= PROVIDERS_TO_LISTENER_MAX_IMPORTS, (
        f"providers import from listener in {len(sites)} places, limit "
        f"{PROVIDERS_TO_LISTENER_MAX_IMPORTS}: {sites}. Pass the value in, or move what both "
        "need out of listener. " + RULE
    )


def test_handle_post_does_not_grow():
    handler = _function(_parse(PACKAGE / "listener" / "http_api.py"), "_handle_POST")
    lines = handler.end_lineno - handler.lineno + 1

    assert lines <= HANDLE_POST_MAX_LINES, (
        f"_handle_POST in listener/http_api.py has {lines} lines, limit {HANDLE_POST_MAX_LINES}. "
        "Give a new or changed route its own function, with a test. " + RULE
    )


def test_app_vue_does_not_grow():
    lines = len((DASHBOARD / "src" / "App.vue").read_text().splitlines())

    assert lines <= APP_VUE_MAX_LINES, (
        f"dashboard/src/App.vue has {lines} lines, limit {APP_VUE_MAX_LINES}. "
        "Move the new part into a component with its own Storybook story. " + RULE
    )


# A daemon call is a path literal passed to one of these (generic type
# arguments allowed); the scan stops at a query string or template hole.
DAEMON_CALL = re.compile(
    r"""\b(?:fetch|getJson|post|postJson|speechRequest|EventSource)\s*(?:<[^();]*>)?"""
    r"""\s*\(\s*["'`](/[^"'`?$]*)"""
)


def _vite_proxied_paths() -> list[str]:
    config = (DASHBOARD / "vite.config.ts").read_text()
    block = re.search(r"const DAEMON_PATHS = \[(.*?)\];", config, re.S)
    assert block, "DAEMON_PATHS not found in dashboard/vite.config.ts: update this test if it moved"
    return re.findall(r"""["']([^"']+)["']""", re.sub(r"//[^\n]*", "", block.group(1)))


def _dashboard_daemon_calls() -> dict[str, str]:
    calls: dict[str, str] = {}
    for path in sorted((DASHBOARD / "src").rglob("*")):
        if path.suffix not in {".ts", ".vue"} or path.name.endswith((".spec.ts", ".stories.ts")):
            continue
        for match in DAEMON_CALL.finditer(path.read_text()):
            calls.setdefault(match.group(1), str(path.relative_to(REPO)))
    return calls


def test_vite_dev_proxies_every_daemon_route_the_dashboard_calls():
    proxied = _vite_proxied_paths()
    calls = _dashboard_daemon_calls()
    assert "/status" in calls, "found no dashboard calls: if the fetch helpers were renamed, update DAEMON_CALL"

    unproxied = {route: where for route, where in calls.items() if not route.startswith(tuple(proxied))}

    assert unproxied == {}, (
        "Add these routes to DAEMON_PATHS in dashboard/vite.config.ts. Without them `vite dev` never "
        "forwards the call to the daemon: a GET gets index.html with HTTP 200, a POST gets 404 "
        "(docs/local-development.md)."
    )
