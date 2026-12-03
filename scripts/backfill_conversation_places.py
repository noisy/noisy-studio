"""Fill in where saved Claude conversations started and which repositories they entered.

The daemon keeps a conversation's project from where its session started
(see src/noisy_studio/listener/workspace.py), but conversations saved before
that only know their LATEST directory - exactly the drifted one. Their Claude
transcripts still record every directory, so this reads them once: the
earliest directory is the start, the rest are the repositories entered.

Run it while the daemon is stopped (it rewrites conversations.json, which a
running daemon would overwrite), after the old daemon freed its port and
before the new one starts. It backs the file up first, writes atomically,
never overwrites a project that is already set, and prints counts only.

    uv run python scripts/backfill_conversation_places.py \
        --config ~/.config/noisy-studio-dev --port 7765
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import shutil
import socket
import sys
import time
from pathlib import Path

from noisy_studio.listener.conversations import MAX_REPOS
from noisy_studio.listener.workspace import resolve

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
CWD = re.compile(r'"cwd":"((?:[^"\\]|\\.)*)"')
TIMESTAMP = re.compile(r'"timestamp":"([^"]+)"')


def daemon_listening(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def transcript_dirs(path: str) -> tuple[str, list[str]]:
    """(first timestamp, directories in the order the session was in them)."""
    first, dirs = "", []
    with open(path, encoding="utf-8", errors="replace") as transcript:
        for line in transcript:
            if not first and (stamp := TIMESTAMP.search(line)):
                first = stamp.group(1)
            if (found := CWD.search(line)):
                directory = json.loads(f'"{found.group(1)}"')
                if not dirs or dirs[-1] != directory:
                    dirs.append(directory)
    return first, dirs


def session_dirs(row: dict, projects: str) -> list[str]:
    """Every directory of every transcript of this conversation, earliest session first."""
    ids = {match for value in [row.get("key", ""), *row.get("aliases", [])] for match in UUID.findall(str(value))}
    transcripts = sorted(
        transcript_dirs(path)
        for session in ids
        for path in glob.glob(str(Path(projects) / "*" / f"{session}.jsonl"))
    )
    return [directory for _, dirs in transcripts for directory in dirs]


def fill(row: dict, dirs: list[str]) -> None:
    start = dirs[0] if dirs else (row.get("start_cwd") or row.get("cwd") or "")
    row["start_cwd"] = start
    place = resolve(start) if start else None
    if place is not None:
        row["project"] = place.name
    repos = list(row.get("repos") or [])
    for directory in dict.fromkeys([*dirs, row.get("cwd") or ""]):
        found = resolve(directory) if directory else None
        if found is not None and found.root and all(repo["root"] != found.root for repo in repos):
            repos.append({"name": found.name, "root": found.root})
    row["repos"] = repos[-MAX_REPOS:]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default="~/.config/noisy-studio-dev")
    parser.add_argument("--port", type=int, default=7765, help="the daemon's HTTP port; must be free")
    parser.add_argument("--transcripts", default="~/.claude*/projects", help="glob of Claude's projects folders")
    args = parser.parse_args()

    if daemon_listening(args.port):
        print(f"A daemon is running on :{args.port}; stop it first (it would overwrite the result).")
        return 1
    registry = Path(args.config).expanduser() / "conversations.json"
    data = json.loads(registry.read_text())
    backup = registry.with_name(f"conversations.json.before-places-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.copy2(registry, backup)

    counts = {"conversations": 0, "already set": 0, "from transcripts": 0, "from the saved directory": 0,
              "with a project": 0, "repositories": 0}
    projects = str(Path(args.transcripts).expanduser())
    for row in data.get("conversations", []):
        counts["conversations"] += 1
        if row.get("project"):
            counts["already set"] += 1
            continue
        dirs = session_dirs(row, projects) if row.get("harness") == "claude" else []
        fill(row, dirs)
        counts["from transcripts" if dirs else "from the saved directory"] += 1
        counts["with a project"] += bool(row.get("project"))
        counts["repositories"] += len(row["repos"])

    temporary = registry.with_suffix(".tmp")
    temporary.write_text(json.dumps(data))
    temporary.replace(registry)
    print(json.dumps(counts))
    print(f"Backup: {backup.name} (next to conversations.json)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
