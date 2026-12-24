"""The demo page shows a recorded run: exactly what the saved answers give."""

import asyncio
import json

import pytest

from evals.drift import demo


def test_the_example_comes_from_the_saved_answers():
    example = json.loads(demo.EXAMPLE.read_text(encoding="utf-8"))
    assert asyncio.run(demo.build(live=False)) == example


def test_every_alarm_is_complete():
    example = json.loads(demo.EXAMPLE.read_text(encoding="utf-8"))
    note = " ".join(json.loads(demo.SAVED.read_text(encoding="utf-8"))["note"].split())
    alarms = [s for s in example["statements"] if s["verdict"] != "true"]
    assert alarms
    for s in alarms:
        assert s["quote"] is None or " ".join(s["quote"].split()) in note
        assert s["test"]["outcome"] and s["fix"] and s["review"]


def test_nothing_is_asked_without_run(tmp_path, monkeypatch):
    monkeypatch.setattr(demo, "SAVED", tmp_path / "none.json")
    with pytest.raises(demo.NotSaved):
        asyncio.run(demo.build(live=False))
