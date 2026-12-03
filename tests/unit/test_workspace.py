import subprocess

import pytest

from noisy_studio.harness.base import Capabilities, Observation
from noisy_studio.harness.claude_hooks.adapter import ClaudeHooks
from noisy_studio.listener.conversations import ConversationRegistry
from noisy_studio.listener.workspace import UNKNOWN, Place, PlaceTracker, read_branch, resolve

EVENTS = Capabilities("none", None, "events", False, False)


def _repo(path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(path)], check=True)
    subprocess.run(["git", "-C", str(path), "-c", "user.name=t", "-c", "user.email=t@t",
                    "commit", "-q", "--allow-empty", "-m", "init"], check=True)


def _worktree(repo, path, branch):
    subprocess.run(["git", "-C", str(repo), "worktree", "add", "-q", "-b", branch, str(path)], check=True)


def _now_in(registry, key, cwd):
    registry.apply("fake", Observation(key, cwd=str(cwd)), EVENTS)


def test_a_directory_belongs_to_its_repository(tmp_path):
    repo = tmp_path / "noisy-studio"
    _repo(repo)
    (repo / "dashboard").mkdir()

    assert resolve(str(repo / "dashboard")) == Place(name="noisy-studio", root=str(repo.resolve()))


def test_a_linked_worktree_belongs_to_its_main_repository(tmp_path):
    repo = tmp_path / "api-service"
    _repo(repo)
    worktree = tmp_path / "elsewhere" / "ABC-1"
    _worktree(repo, worktree, "ABC-1")

    assert resolve(str(worktree)) == Place(name="api-service", root=str(worktree.resolve()))


def test_outside_git_a_directory_is_its_folder(tmp_path):
    folder = tmp_path / "acme"
    folder.mkdir()

    assert resolve(str(folder)) == Place(name="acme", root=None)


@pytest.mark.parametrize("why, exists, git_answer", [
    ("the directory is gone (a worktree removed after its merge)", False, None),
    ("git did not answer in time", True, UNKNOWN),
])
def test_a_directory_that_cannot_be_told_now_is_not_guessed(tmp_path, why, exists, git_answer):
    directory = tmp_path / "feature-x"
    if exists:
        directory.mkdir()

    assert resolve(str(directory), git=lambda *args: git_answer) is None


def test_the_branch_is_read_from_the_worktree_and_follows_a_switch(tmp_path):
    repo = tmp_path / "api-service"
    _repo(repo)
    worktree = tmp_path / "ABC-1"
    _worktree(repo, worktree, "ABC-1")
    subprocess.run(["git", "-C", str(repo), "switch", "-q", "-c", "release"], check=True)

    assert (read_branch(str(repo)), read_branch(str(worktree))) == ("release", "ABC-1")


def test_a_detached_head_has_no_branch(tmp_path):
    repo = tmp_path / "app"
    _repo(repo)
    subprocess.run(["git", "-C", str(repo), "switch", "-q", "--detach"], check=True)

    assert read_branch(str(repo)) is None


def test_a_thread_keeps_the_project_it_started_in_and_lists_the_repositories_it_entered(tmp_path):
    area = tmp_path / "acme"
    api_service, faktury = area / "api-service", area / "faktury"
    _repo(api_service)
    _repo(faktury)
    worktree = api_service / ".worktrees" / "ABC-2375"
    _worktree(api_service, worktree, "ABC-2375")
    registry = ConversationRegistry()
    places = PlaceTracker(run=lambda job: job())

    for cwd in (area, worktree, faktury, worktree / "src"):
        cwd.mkdir(parents=True, exist_ok=True)
        _now_in(registry, "s-1", cwd)
        places.track(registry, "s-1")

    assert places.describe(registry.get("s-1")) == {
        "project": "acme",
        "branch": "ABC-2375",
        "repos": [
            {"repo": "api-service", "branch": "ABC-2375", "current": True},
            {"repo": "faktury", "branch": "main", "current": False},
        ],
    }


def test_a_directory_that_could_not_be_told_is_asked_again_later():
    answers = {"/work/app": [None, Place(name="app", root="/work/app")]}
    registry = ConversationRegistry()
    places = PlaceTracker(resolver=lambda cwd: answers[cwd].pop(0), run=lambda job: job())
    _now_in(registry, "s-1", "/work/app")

    places.track(registry, "s-1")
    first = registry.get("s-1").project
    places.track(registry, "s-1")

    assert (first, registry.get("s-1").project) == ("", "app")


def test_the_start_project_and_repositories_survive_a_restart(tmp_path):
    registry = ConversationRegistry(path=tmp_path / "c.json")
    places = PlaceTracker(resolver=lambda cwd: Place(name=cwd.rsplit("/", 1)[-1], root=cwd), run=lambda job: job())
    for cwd in ("/work/acme", "/work/api-service"):
        _now_in(registry, "s-1", cwd)
        places.track(registry, "s-1")

    reloaded = ConversationRegistry(path=tmp_path / "c.json").get("s-1")

    assert (reloaded.start_cwd, reloaded.cwd, reloaded.project, [repo["name"] for repo in reloaded.repos]) == (
        "/work/acme", "/work/api-service", "acme", ["acme", "api-service"])


def test_a_conversation_saved_before_starts_were_kept_starts_where_it_was(tmp_path):
    path = tmp_path / "c.json"
    path.write_text('{"conversations": [{"key": "s-1", "harness": "fake", "created_at": 1.0, "position": 0, "cwd": "/work/app"}]}')

    assert ConversationRegistry(path=path).get("s-1").start_cwd == "/work/app"


@pytest.mark.parametrize("payload_cwd, expected", [("/work/repo", "/work/repo"), (None, "")])
def test_claude_hook_passes_the_session_directory(payload_cwd, expected):
    adapter = ClaudeHooks(read_text=lambda path: "")
    payload = {"session_id": "s-1", "hook_event_name": "Stop", "cwd": payload_cwd}

    assert adapter.interpret(payload).cwd == expected


def test_registry_keeps_the_directory_across_a_restart(tmp_path):
    adapter = ClaudeHooks(read_text=lambda path: "")
    registry = ConversationRegistry(path=tmp_path / "c.json")
    registry.apply(adapter.name, adapter.interpret({"session_id": "s-1", "hook_event_name": "Stop", "cwd": "/work/repo"}), adapter.capabilities)
    registry.apply(adapter.name, Observation(conversation="s-1"), adapter.capabilities)  # no cwd: keep it

    assert ConversationRegistry(path=tmp_path / "c.json").get("s-1").cwd == "/work/repo"
