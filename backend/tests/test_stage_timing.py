from __future__ import annotations

import json

import pytest

from app.core.stage_timing import ENV_VAR, StageRecorder


def test_stage_is_recorded_when_body_raises():
    recorder = StageRecorder("owner/repo")
    with pytest.raises(RuntimeError), recorder.stage("download"):
        raise RuntimeError("expected")
    assert recorder.stages["download"] >= 0


def test_flush_is_noop_without_environment_variable(tmp_path, monkeypatch):
    monkeypatch.delenv(ENV_VAR, raising=False)
    monkeypatch.chdir(tmp_path)
    StageRecorder("owner/repo").flush()
    assert list(tmp_path.iterdir()) == []


def test_flush_appends_json_lines_and_counts(tmp_path, monkeypatch):
    path = tmp_path / "nested" / "times.jsonl"
    monkeypatch.setenv(ENV_VAR, str(path))
    recorder = StageRecorder("owner/repo")
    with recorder.stage("chunking"):
        pass
    recorder.count("files_kept", 3)
    recorder.flush()
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["label"] == "owner/repo"
    assert record["counts"] == {"files_kept": 3}
    assert record["total_s"] >= 0


def test_unwritable_timing_destination_does_not_raise(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV_VAR, str(tmp_path))
    StageRecorder("owner/repo").flush()
