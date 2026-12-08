"""Leave-one-task-out arm choice."""

from router.route import Arm, TaskView, choose_arm, leave_one_task_out


def _cell(task, arm: Arm, repeat, passed, cost, category, needs_search):
    return {
        "task": task,
        "category": category,
        "needs_search": needs_search,
        "endpoint": arm.endpoint,
        "model": arm.model,
        "code_mode": arm.code_mode,
        "repeat": repeat,
        "passed": passed,
        "cost_usd": cost,
    }


def test_leave_one_out_does_not_train_on_the_held_out_task():
    cheap = Arm("orchestrator", "cheap", False)
    strong = Arm("orchestrator", "strong", False)
    # Task "easy": cheap passes and costs 0.01. Strong also passes at 1.0.
    # Task "hard": cheap fails, strong passes at 1.0.
    # Held out of "hard", the pool is only "easy", so the router picks cheap and then fails.
    rows = [
        _cell("easy", cheap, 1, True, 0.01, "calc", False),
        _cell("easy", strong, 1, True, 1.0, "calc", False),
        _cell("hard", cheap, 1, False, 0.01, "calc", False),
        _cell("hard", strong, 1, True, 1.0, "calc", False),
    ]
    tasks = [
        TaskView("easy", "calc", False, prompt_length=10),
        TaskView("hard", "calc", False, prompt_length=80),
    ]
    result = leave_one_task_out(tasks, rows, min_pass_rate=0.9)
    chosen = {item.task_id: item for item in result.decisions}
    assert chosen["hard"].arm == cheap
    assert chosen["hard"].fallback is False
    router = next(score for score in result.scores if score.name == "router")
    oracle = next(score for score in result.scores if score.name == "oracle")
    # easy: cheap passes (0.01). hard: cheap fails. Router pass rate 0.5.
    assert router.successes == 1
    assert router.trials == 2
    assert router.pass_rate == 0.5
    # Oracle pays 0.01 on easy and 1.0 on hard, both successes.
    assert oracle.successes == 2
    assert oracle.total_cost == 1.01
    assert oracle.cost_per_success == 1.01 / 2


def test_threshold_falls_back_when_no_arm_is_good_enough():
    weak = Arm("agent", "weak", False)
    task = TaskView("only", "calc", False, prompt_length=4)
    rows = [_cell("other", weak, 1, False, 0.2, "calc", False)]
    decision = choose_arm(task, rows, min_pass_rate=0.9)
    assert decision.fallback is True
    assert decision.arm == weak


def test_search_task_does_not_select_the_orchestrator():
    orch = Arm("orchestrator", "free", False)
    agent = Arm("agent", "paid", False)
    task = TaskView("look", "web-lookup", True, prompt_length=20)
    rows = [
        _cell("other", orch, 1, True, 0.0, "web-lookup", True),
        _cell("other", agent, 1, True, 0.5, "web-lookup", True),
    ]
    # Orchestrator rows on a search task should not be selectable. The only
    # legal arm at the threshold is the agent.
    decision = choose_arm(task, rows, min_pass_rate=0.9)
    assert decision.arm == agent
