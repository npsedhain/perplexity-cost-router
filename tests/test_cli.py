import os
from pathlib import Path

from typer.testing import CliRunner

from router.cli import _load_local_env, app

runner = CliRunner()


def test_dry_run_command_on_the_pilot_grid(tmp_path):
    # Point at an empty results file so a committed pilot snapshot in
    # results/runs.jsonl does not turn the planned cells into skip-existing.
    result = runner.invoke(
        app,
        ["run", "--dry-run", "--max-spend-usd", "25", "--results", str(tmp_path / "runs.jsonl")],
    )
    assert result.exit_code == 0, result.stdout + result.stderr
    assert "Planning estimate, not a measurement." in result.stdout
    assert "web-iso-france" in result.stdout
    assert "planned_to_run=260" in result.stdout
    assert "blocked_by_budget=0" in result.stdout
    assert not (tmp_path / "runs.jsonl").exists()


def test_run_without_a_key_exits(monkeypatch):
    monkeypatch.delenv("PERPLEXITY_API_KEY", raising=False)
    result = runner.invoke(app, ["run", "--max-spend-usd", "1"])
    assert result.exit_code == 1
    combined = result.stdout + result.stderr
    assert "PERPLEXITY_API_KEY" in combined


def test_env_file_does_not_override_or_keep_empty_values(monkeypatch, tmp_path):
    monkeypatch.setenv("PERPLEXITY_API_KEY", "already")
    monkeypatch.delenv("LANGFUSE_HOST", raising=False)
    # A developer shell may export the Langfuse keys for real tracing.
    monkeypatch.delenv("LANGFUSE_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LANGFUSE_SECRET_KEY", raising=False)
    (tmp_path / ".env").write_text(
        "PERPLEXITY_API_KEY=from-file\nLANGFUSE_HOST=https://us.cloud.langfuse.com\nLANGFUSE_PUBLIC_KEY=\n",
        encoding="utf-8",
    )
    _load_local_env(tmp_path / ".env")
    assert os.environ["PERPLEXITY_API_KEY"] == "already"
    assert os.environ["LANGFUSE_HOST"] == "https://us.cloud.langfuse.com"
    assert not os.environ.get("LANGFUSE_PUBLIC_KEY")
