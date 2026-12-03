"""Where a conversation works: its project and the repositories it entered.

There is no project setup. A conversation's project is where its session
STARTED: the git repository of that directory (a linked worktree belongs to
its main repository), or outside git the directory's name. It is resolved
once and kept. It used to follow the latest directory, so a thread started
in ~/Developer/acme jumped to "api-service" as soon as its agent entered
that repository - and a worktree deleted after a merge would have renamed
the group after the leaf folder.

Every repository the session enters is kept as well, one entry per worktree,
in the order first seen. Names come from git, once per directory, off the
request path; a directory that cannot be told right now (deleted, git timed
out) is not guessed at but asked again on a later event. The branch is read
from the worktree's HEAD on every poll - a file read, no git process - so a
switched branch shows at once. Paths stay in the daemon: what the dashboard
gets is names and branches.
"""

from __future__ import annotations

import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Callable

if TYPE_CHECKING:
    from noisy_studio.listener.conversations import Conversation, ConversationRegistry

GIT_TIMEOUT_SECONDS = 1.0
RESOLVE_WORKERS = 2  # a restart resolves every listed directory at once
UNKNOWN = object()  # git could not answer (timeout, no git): ask again later


@dataclass(frozen=True)
class Place:
    name: str  # the repository's name, or outside git the folder's name
    root: str | None  # the worktree's top directory; None outside git


def _git(cwd: str, *args: str) -> str | None | object:
    """Git's answer, None when git says no (not a repository), UNKNOWN when
    there was no answer at all."""
    try:
        done = subprocess.run(
            ["git", "-C", cwd, *args], capture_output=True, text=True,
            timeout=GIT_TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN
    return done.stdout.strip() if done.returncode == 0 else None


def resolve(cwd: str, git: Callable[..., str | None | object] = _git) -> Place | None:
    """The place a directory belongs to, or None when that cannot be told now."""
    if not cwd or not os.path.isdir(cwd):
        return None
    answer = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir", "--show-toplevel")
    if answer is UNKNOWN:
        return None
    if answer is None:
        return Place(name=Path(cwd).name or cwd, root=None)
    common, _, root = str(answer).partition("\n")
    common_dir = Path(common)
    # A normal checkout's common dir is <repo>/.git; a bare repo has no .git.
    repo = common_dir.parent if common_dir.name == ".git" else common_dir
    return Place(name=repo.name.removesuffix(".git"), root=root.strip() or None)


def read_branch(root: str) -> str | None:
    """The branch checked out in a worktree, from its HEAD; None when detached
    or unreadable. A linked worktree's .git is a file naming its git dir."""
    dot_git = Path(root) / ".git"
    try:
        if dot_git.is_file():
            pointer = dot_git.read_text().strip()
            if not pointer.startswith("gitdir:"):
                return None
            git_dir = Path(pointer.removeprefix("gitdir:").strip())
            if not git_dir.is_absolute():
                git_dir = Path(root) / git_dir
        else:
            git_dir = dot_git
        head = (git_dir / "HEAD").read_text().strip()
    except OSError:
        return None
    prefix = "ref: refs/heads/"
    return head.removeprefix(prefix) if head.startswith(prefix) else None


class PlaceTracker:
    """Resolves a conversation's directories in the background and files the
    answers in the registry: the project once, from where it started, and
    each repository it enters."""

    def __init__(self, resolver: Callable[[str], Place | None] = resolve,
                 run: Callable[[Callable[[], None]], object] | None = None) -> None:
        self._resolver = resolver
        self._run = run or ThreadPoolExecutor(max_workers=RESOLVE_WORKERS).submit
        self._places: dict[str, Place] = {}  # a directory's place does not change
        self._waiting: dict[str, list[str]] = {}  # directory being resolved -> conversations
        self._lock = threading.Lock()

    def track(self, registry: ConversationRegistry, key: str) -> None:
        conversation = registry.get(key)
        if conversation is None:
            return
        for directory in dict.fromkeys(d for d in (conversation.start_cwd, conversation.cwd) if d):
            with self._lock:
                place = self._places.get(directory)
                first = False
                if place is None:
                    waiting = self._waiting.setdefault(directory, [])
                    first = not waiting
                    if key not in waiting:
                        waiting.append(key)
            if place is not None:
                self._file(registry, key, directory, place)
            elif first:
                self._run(lambda directory=directory: self._resolve(registry, directory))

    def describe(self, conversation: Conversation) -> dict:
        """What the dashboard shows: the project, the repositories in the
        order first seen with their branches, and the one it is in now."""
        current = self._places.get(conversation.cwd)
        repos = [
            {"repo": repo["name"], "branch": read_branch(repo["root"]),
             "current": current is not None and repo["root"] == current.root}
            for repo in conversation.repos
        ]
        return {
            "project": conversation.project or None,
            "branch": next((repo["branch"] for repo in repos if repo["current"]), None),
            "repos": repos,
        }

    def _resolve(self, registry: ConversationRegistry, directory: str) -> None:
        place = self._resolver(directory)
        with self._lock:
            keys = self._waiting.pop(directory, [])
            if place is not None:
                self._places[directory] = place
        if place is None:
            return  # cannot be told now: the next event asks again
        for key in keys:
            self._file(registry, key, directory, place)

    @staticmethod
    def _file(registry: ConversationRegistry, key: str, directory: str, place: Place) -> None:
        conversation = registry.get(key)
        if conversation is None:
            return
        if directory == conversation.start_cwd:
            registry.set_project(key, place.name)
        if place.root:
            registry.add_repo(key, place.name, place.root)
