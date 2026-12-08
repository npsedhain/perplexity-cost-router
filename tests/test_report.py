from router.readme_report import render_results_section, rewrite_marked_section
from router.route import TaskView
from router.study_report import write_study_report


def _row(**overrides) -> dict:
    base = dict(
        task="iso",
        category="web-lookup",
        needs_search=True,
        model="perplexity/glm-5.3-flash",
        endpoint="agent",
        code_mode=False,
        repeat=1,
        raw_answer="FR",
        passed=True,
        cost_usd=0.02,
        output_tokens=10,
        grade_v1=None,
    )
    base.update(overrides)
    return base


def test_study_report_uses_the_task_prompt_length(tmp_path):
    rows = [_row(), _row(task="gold", raw_answer="79", cost_usd=0.04)]
    views = [
        TaskView("iso", "web-lookup", True, prompt_length=219),
        TaskView("gold", "web-lookup", True, prompt_length=197),
    ]
    write_study_report(
        rows,
        analysis_dir=tmp_path,
        charts_dir=tmp_path / "charts",
        task_views=views,
    )
    text = (tmp_path / "study_report.md").read_text(encoding="utf-8")
    assert "| iso | web-lookup | 219 |" in text
    assert "| gold | web-lookup | 197 |" in text
    assert "| iso | web-lookup | 0 |" not in text


def test_coverage_counts_empty_answers_at_the_output_cap(tmp_path):
    rows = [
        _row(raw_answer="", output_tokens=4096, passed=False),
        _row(task="gold", raw_answer="   ", output_tokens=2048, passed=False, cost_usd=0.01),
        _row(task="other", raw_answer="1", output_tokens=12, passed=True),
    ]
    write_study_report(rows, analysis_dir=tmp_path, charts_dir=tmp_path / "charts", task_views=[
        TaskView("iso", "web-lookup", True, 10),
        TaskView("gold", "web-lookup", True, 11),
        TaskView("other", "web-lookup", True, 12),
    ])
    text = (tmp_path / "study_report.md").read_text(encoding="utf-8")
    assert "Empty answers: 2" in text
    assert "Empty at 4096: 1" in text
    assert "Empty at 2048: 1" in text


def test_report_rewrites_the_marker_block_from_the_study_file():
    section, headline = render_results_section(_STUDY, "Recorded cost on those attempts is 9.46276 USD.\n")
    assert "110 of 120" in headline
    assert "$0.004130" in headline
    assert "7 of 10" in headline
    assert "$0.029628" in section
    assert "31 of 259" in section
    assert "web-world-cup-titles" in section
    readme = "before\n<!-- RESULTS:START -->\nold\n<!-- RESULTS:END -->\nafter\n"
    rewritten = rewrite_marked_section(readme, section)
    assert rewritten.startswith("before\n<!-- RESULTS:START -->\n")
    assert rewritten.endswith("<!-- RESULTS:END -->\nafter\n")
    assert "old" not in rewritten
    assert rewrite_marked_section(rewritten, section) == rewritten


_STUDY = """
# Study report

Minimum pass rate: 0.90.

## Pass rate by arm and category

| category | endpoint | model | code_mode | trials | successes | pass_rate | wilson_low | wilson_high | mean_cost_usd | cost_per_success_usd |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| web-lookup | agent | google/gemini-3.8-flash | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.023395 | 0.023395 |
| web-lookup | agent | google/gemini-3.8-flash | on | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.027703 | 0.027703 |
| web-lookup | agent | perplexity/glm-5.3 | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.049337 | 0.049337 |
| web-lookup | agent | perplexity/glm-5.3 | on | 30 | 29 | 0.9667 | 0.8333 | 0.9941 | 0.027338 | 0.028280 |
| web-lookup | agent | perplexity/glm-5.3-flash | off | 30 | 30 | 1.0000 | 0.8865 | 1.0000 | 0.013110 | 0.013110 |
| web-lookup | agent | perplexity/glm-5.3-flash | on | 30 | 24 | 0.8000 | 0.6269 | 0.9050 | 0.012272 | 0.015340 |
| web-lookup | agent | xai/grok-4.7 | off | 29 | 29 | 1.0000 | 0.8830 | 1.0000 | 0.071163 | 0.071163 |
| web-lookup | agent | xai/grok-4.7 | on | 28 | 28 | 1.0000 | 0.8794 | 1.0000 | 0.045332 | 0.045332 |

## Cost per success by arm

| endpoint | model | code_mode | trials | successes | pass_rate | wilson_low | wilson_high | mean_cost_usd | total_cost_usd | cost_per_success_usd | pareto |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| agent | google/gemini-3.8-flash | off | 120 | 114 | 0.9500 | 0.8952 | 0.9769 | 0.008502 | 1.020250 | 0.008950 | True |

## Code Mode on web tasks

| code_mode | trials | successes | pass_rate | mean_cost_usd | mean_searches | cost_per_success_usd |
| --- | --- | --- | --- | --- | --- | --- |
| off | 119 | 119 | 1.0000 | 0.038983 | 3.0504 | 0.038983 |
| on | 118 | 111 | 0.9407 | 0.027870 | 4.4915 | 0.029628 |

# Router leave-one-task-out

Minimum pass rate: 0.90.

| policy | trials | successes | missing | pass_rate | total_cost_usd | cost_per_success_usd |
| --- | --- | --- | --- | --- | --- | --- |
| router | 120 | 110 | 0 | 0.9167 | 0.454310 | 0.004130 |
| oracle | 120 | 120 | 0 | 1.0000 | 0.356430 | 0.002970 |
| agent google/gemini-3.8-flash code_mode=off | 120 | 114 | 0 | 0.9500 | 1.020250 | 0.008950 |
| agent perplexity/glm-5.3 code_mode=off | 120 | 116 | 0 | 0.9667 | 1.715440 | 0.014788 |
| agent perplexity/glm-5.3-flash code_mode=off | 120 | 107 | 0 | 0.8917 | 0.426600 | 0.003987 |
| orchestrator perplexity/deepseek-v4.1-flash code_mode=off | 90 | 83 | 0 | 0.9222 | 0.000000 | 0.000000 |

## Chosen arms

| task | category | prompt_length | arm | fallback | reason |
| --- | --- | --- | --- | --- | --- |
| calc-annuity | multi-step-calc | 309 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90 |
| calc-bayes | multi-step-calc | 260 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90 |
| calc-break-even | multi-step-calc | 330 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90 |
| calc-compound | multi-step-calc | 269 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90 |
| calc-divisible-xor | multi-step-calc | 174 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90 |
| calc-heron | multi-step-calc | 210 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90 |
| calc-linear-sum | multi-step-calc | 124 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | true | no arm reached 0.90 |
| calc-npv | multi-step-calc | 220 | agent google/gemini-3.8-flash code_mode=off | false | pass |
| calc-population-sd | multi-step-calc | 225 | agent google/gemini-3.8-flash code_mode=off | false | pass |
| calc-weighted-mean | multi-step-calc | 214 | agent google/gemini-3.8-flash code_mode=off | false | pass |
| reason-age | no-search-reasoning | 190 | orchestrator perplexity/deepseek-v4.1-flash code_mode=off | false | pass |
| web-iso-france | web-lookup | 219 | agent perplexity/glm-5.3-flash code_mode=off | false | pass |

## Coverage

Attempts: 794
Latest cells: 777
Recorded spend USD: 9.46276
Max repeat: 3
Compared pairs: 259
Disagree pairs: 31
Disagree tasks: 18
Tasks: 40
All-pass tasks: 22
Empty answers: 31
Empty at 4096: 23
Empty at 2048: 5
Empty other: 3
Grade v1 rows: 747
Calc decisions: 10
Calc fallbacks: 7
Missing cells:
- web-world-cup-titles | agent | xai/grok-4.7 | code_mode=off | repeat=3 | no row
Error cells:
- calc-compound | agent | xai/grok-4.7 | code_mode=off | repeat=2 | timeout: ReadTimeout

## Charts

- `results/charts/cost_vs_pass_rate.png`
"""
