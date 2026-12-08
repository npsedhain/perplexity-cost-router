from router.analyze import write_analysis
from router.results import RunRecord


def _row(**overrides) -> dict:
    base = dict(
        schema_version=1,
        task="iso",
        category="web-lookup",
        needs_search=True,
        model="perplexity/glm-5.3-flash",
        endpoint="agent",
        code_mode=False,
        repeat=1,
        raw_answer="FR",
        passed=True,
        grader="normalized_match",
        grade_detail="ok",
        cost_usd=0.02,
        cost_source="usage.cost.total_cost",
        currency="USD",
        input_tokens=10,
        output_tokens=1,
        total_tokens=11,
        latency_ms=10,
        tool_calls=None,
        error=None,
        response_id=None,
        response_status="completed",
        http_status=200,
        attempts=1,
        estimate_usd=0.01,
        started_at="2026-12-07T00:00:00+00:00",
    )
    base.update(overrides)
    return RunRecord.model_validate(base).model_dump(mode="json")


def test_cost_per_success_is_total_cost_over_successes(tmp_path):
    rows = [
        _row(task="iso", passed=True, cost_usd=0.02),
        _row(task="gold", passed=True, cost_usd=0.04),
        _row(model="xai/grok-4.7", task="iso", passed=False, cost_usd=0.10),
        _row(model="xai/grok-4.7", task="gold", passed=True, cost_usd=0.20, code_mode=True),
    ]
    text = write_analysis(rows, analysis_dir=tmp_path, charts_dir=tmp_path / "charts")
    csv = (tmp_path / "cost_per_success.csv").read_text(encoding="utf-8")
    assert "perplexity/glm-5.3-flash" in csv
    # Two successes, costs 0.02 and 0.04, so cost per success is 0.03.
    assert "0.030000" in csv
    assert "0.060000" in csv or "0.060000" in text
    flash_line = next(line for line in csv.splitlines() if "glm-5.3-flash" in line)
    assert "0.030000" in flash_line
    assert (tmp_path / "charts" / "cost_per_success.png").stat().st_size > 0
    assert (tmp_path / "charts" / "success_rate.png").stat().st_size > 0
    assert (tmp_path / "charts" / "mean_cost.png").stat().st_size > 0
    assert "4 attempt(s) covering 4 cell(s)" in text
    assert "not a published measurement" not in text


def test_zero_successes_leave_cost_per_success_blank(tmp_path):
    rows = [_row(passed=False, cost_usd=0.05)]
    text = write_analysis(rows, analysis_dir=tmp_path, charts_dir=tmp_path / "charts")
    assert "cost_per_success" in text
    assert not (tmp_path / "charts" / "cost_per_success.png").exists()
    csv = (tmp_path / "cost_per_success.csv").read_text(encoding="utf-8")
    data = csv.splitlines()[1]
    # The cost-per-success column is empty. The mean cost is still present.
    assert data.endswith(",") or ",," in data or data.endswith(",0")
    assert "0.050000" in data


def test_empty_file_writes_headers_and_no_charts(tmp_path):
    text = write_analysis([], analysis_dir=tmp_path, charts_dir=tmp_path / "charts")
    header = (tmp_path / "cost_per_success.csv").read_text(encoding="utf-8").strip()
    assert header.startswith("endpoint,model,code_mode")
    assert "cost_per_success_usd" in header
    assert "Cells: 0." in text
    assert "No runs are in this file yet" in text
    assert list((tmp_path / "charts").glob("*.png")) == []
