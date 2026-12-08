"""Load study and model config. Model ids live in YAML, not in code."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Rates(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_usd_per_1m: float
    output_usd_per_1m: float
    cache_read_usd_per_1m: float


class ModelSpec(BaseModel):
    """One billable model on one endpoint.

    ``endpoint`` is set by the loader from which list the entry came from.
    The same id can appear on both lists at different prices (glm-5.3-flash
    is $0 on the Orchestrator through 2026-12-15 and $0.15/$0.50 on the Agent API).
    """

    model_config = ConfigDict(extra="forbid")

    id: str
    input_usd_per_1m: float
    output_usd_per_1m: float
    cache_read_usd_per_1m: float
    endpoint: Literal["agent", "orchestrator"] = "agent"
    rate_through: date | None = None
    promo_through: date | None = None
    after_promo: Rates | None = None
    high_band_input_tokens: int | None = None
    high_band: Rates | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _band_is_complete(self) -> ModelSpec:
        if (self.high_band is None) != (self.high_band_input_tokens is None):
            raise ValueError(f"{self.id}: set high_band and high_band_input_tokens together")
        return self

    def list_rates(self) -> Rates:
        return Rates(
            input_usd_per_1m=self.input_usd_per_1m,
            output_usd_per_1m=self.output_usd_per_1m,
            cache_read_usd_per_1m=self.cache_read_usd_per_1m,
        )


class ModelCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid")

    agent_models: list[ModelSpec]
    orchestrator_models: list[ModelSpec]

    def by_endpoint(self, endpoint: str) -> list[ModelSpec]:
        if endpoint == "agent":
            return list(self.agent_models)
        if endpoint == "orchestrator":
            return list(self.orchestrator_models)
        raise KeyError(endpoint)

    def get(self, endpoint: str, model_id: str) -> ModelSpec:
        for model in self.by_endpoint(endpoint):
            if model.id == model_id:
                return model
        raise KeyError(f"{endpoint}:{model_id}")


class PlanningEstimate(BaseModel):
    """Token assumptions calibrated from the pilot log, not a guess of 2,000/400.

    Search input is per web-search call. A task's ``search_calls`` scales it.
    The 16 pilot search rows each made one ``search_web`` call, in both code
    modes, and their input tokens ran from 4,125 to 20,293. The median of
    those 16 inputs is the per-call figure.
    """

    model_config = ConfigDict(extra="forbid")

    no_search_input_tokens: int = Field(ge=0)
    no_search_output_tokens: int = Field(ge=0)
    search_input_tokens_per_call: int = Field(ge=0)
    search_output_tokens: int = Field(ge=0)
    web_search_usd_per_call: float = Field(ge=0)


class ConfidenceConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_chars_short_answer: int = 200
    refusal_substrings: list[str] = Field(default_factory=list)


class RouterConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    holdout_task_ids: list[str]
    confidence: ConfidenceConfig = Field(default_factory=ConfidenceConfig)
    min_pass_rate: float = Field(default=0.9, ge=0, le=1)


class StudyConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    usage_tier: int = 0
    budget_cap_usd: float = Field(gt=0)
    repeats: int = Field(ge=1)
    concurrency: int = Field(ge=1)
    timeout_s: float = Field(gt=0)
    # Wall-clock cap for one cell, including retries and backoff. None means
    # timeout_s per attempt plus at most 61s of backoff between attempts.
    cell_deadline_s: float | None = None
    max_retries: int = Field(ge=0)
    retry_backoff_s: float = Field(ge=0)
    max_output_tokens: int = Field(ge=1)
    max_steps_direct: int = Field(ge=1)
    max_steps_code_mode: int = Field(ge=1)
    max_steps_no_tools: int = Field(ge=1)
    tasks_dir: str
    gold_path: str
    results_path: str
    charts_dir: str
    analysis_dir: str
    planning_estimate: PlanningEstimate
    router: RouterConfig


def repo_root() -> Path:
    """Directory that holds config/study.yaml.

    Prefers the working directory so ``python -m router`` works from a checkout
    after an editable install. Falls back to the package's parent.
    """

    cwd = Path.cwd()
    if (cwd / "config" / "study.yaml").is_file():
        return cwd
    packaged = Path(__file__).resolve().parents[1]
    if (packaged / "config" / "study.yaml").is_file():
        return packaged
    return cwd


def _read_yaml(path: Path) -> dict:
    with path.open(encoding="utf-8") as handle:
        payload = yaml.safe_load(handle)
    if not isinstance(payload, dict):
        raise ValueError(f"{path} did not contain a YAML mapping")
    return payload


def load_models(path: Path) -> ModelCatalog:
    raw = _read_yaml(path)
    agent = []
    for entry in raw.get("agent_models") or []:
        agent.append(ModelSpec.model_validate({**entry, "endpoint": "agent"}))
    orchestrator = []
    for entry in raw.get("orchestrator_models") or []:
        orchestrator.append(ModelSpec.model_validate({**entry, "endpoint": "orchestrator"}))
    if not agent:
        raise ValueError(f"{path} has no agent_models")
    if not orchestrator:
        raise ValueError(f"{path} has no orchestrator_models")
    return ModelCatalog(agent_models=agent, orchestrator_models=orchestrator)


def load_study(path: Path) -> StudyConfig:
    return StudyConfig.model_validate(_read_yaml(path))


def resolve_under(root: Path, relative: str) -> Path:
    path = Path(relative)
    if path.is_absolute():
        return path
    return root / path
