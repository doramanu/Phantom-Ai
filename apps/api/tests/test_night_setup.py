import json
import re
from pathlib import Path

import pytest

from app import night_setup

ROOT = Path(__file__).parents[3]
WORKFLOW = (ROOT / ".github/workflows/night.yml").read_text(encoding="utf-8")


@pytest.fixture
def world(monkeypatch, tmp_path):
    calls, repo = [], {"nameWithOwner": "me/repo", "isPrivate": True}

    def gh(*args, text=None):
        calls.append((args, text))
        if args[:2] == ("repo", "view"):
            return json.dumps(repo)
        return json.dumps([{"name": "GROQ_API_KEY"}, {"name": "OTHER"}])

    env = tmp_path / ".env"
    env.write_text("".join(f'{k}="value-{k}"\n' for k in night_setup.KEYS), "utf-8")
    monkeypatch.setattr(night_setup, "gh", gh)
    monkeypatch.setattr(night_setup, "ENV_FILE", env)
    return calls, repo, env


def test_the_keys_are_saved_but_never_shown(world, capsys):
    calls, _, _ = world
    night_setup.main([])
    saved = {a[2]: text for a, text in calls if a[:2] == ("secret", "set")}
    assert saved == {k: f"value-{k}" for k in night_setup.KEYS}
    assert "value-" not in capsys.readouterr().out
    assert not any("value-" in part for args, _ in calls for part in args)
    assert calls[-1][0][:3] == ("variable", "set", "NIGHT_WORK")  # only at the end


def test_nothing_is_saved_if_a_key_is_missing(world):
    calls, _, env = world
    env.write_text("SUPABASE_URL=x\n", "utf-8")
    with pytest.raises(SystemExit, match="GEMINI_API_KEY"):
        night_setup.main([])
    assert len(calls) == 1


def test_not_for_public_repositories(world):
    calls, repo, _ = world
    repo["isPrivate"] = False
    with pytest.raises(SystemExit, match="public"):
        night_setup.main([])
    assert len(calls) == 1


def test_switching_off_deletes_only_these_keys(world):
    calls, repo, _ = world
    repo["isPrivate"] = False  # always possible
    night_setup.main(["--off"])
    deleted = [a[2] for a, _ in calls if a[:2] == ("secret", "delete")]
    assert deleted == ["GROQ_API_KEY"]
    assert calls[1][0][-1] == "false"


def test_the_workflow_uses_exactly_these_keys():
    assert set(re.findall(r"secrets\.(\w+)", WORKFLOW)) == set(night_setup.KEYS)


def test_the_workflow_can_not_publish():
    assert "GITHUB_PR" not in WORKFLOW
    allowed = re.search(r"^permissions:\n((?:  .+\n)+)", WORKFLOW, re.MULTILINE)[1]
    assert re.findall(r"(\w[\w-]*): (\w+)", allowed) == [
        ("contents", "read"),
        ("actions", "write"),
    ]


def test_the_workflow_waits_for_the_switch():
    assert f"vars.{night_setup.SWITCH} == 'true'" in WORKFLOW
