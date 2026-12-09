"""Shared logic between the API and the CLI: run creation + serialization."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Dataset, Prompt, Run, iso, utcnow
from .registry import ModelSpec, get_model
from .scorers import SCORER_IDS


class RunRequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class RunRequest:
    dataset_id: str
    prompt_id: str
    model_id: str
    scorers: list[str] | None = None
    judge_model_id: str | None = None
    limit: int | None = None
    concurrency: int = 4
    temperature: float = 0.0
    max_tokens: int = 512
    seed: int = 42


def create_run(session: Session, models: list[ModelSpec], req: RunRequest) -> Run:
    ds = session.get(Dataset, req.dataset_id)
    if ds is None:
        raise RunRequestError(404, f"dataset {req.dataset_id!r} not found")
    prompt = session.get(Prompt, req.prompt_id)
    if prompt is None:
        raise RunRequestError(404, f"prompt {req.prompt_id!r} not found")
    if prompt.dataset_id != ds.id:
        raise RunRequestError(400, f"prompt {prompt.id!r} belongs to dataset {prompt.dataset_id!r}")
    model = get_model(models, req.model_id)
    if model is None:
        raise RunRequestError(404, f"model {req.model_id!r} not found")
    if not model.available:
        raise RunRequestError(400, f"model {model.id!r} is not available: {model.reason}")
    if req.judge_model_id:
        judge = get_model(models, req.judge_model_id)
        if judge is None:
            raise RunRequestError(404, f"judge model {req.judge_model_id!r} not found")
        if not judge.available:
            raise RunRequestError(400, f"judge model {judge.id!r} is not available: {judge.reason}")
    scorers = list(req.scorers) if req.scorers else list(ds.default_scorers)
    bad = [s for s in scorers if s not in SCORER_IDS]
    if bad:
        raise RunRequestError(400, f"unknown scorer(s): {', '.join(bad)}")
    if req.judge_model_id and "llm_judge" not in scorers:
        scorers.append("llm_judge")
    if "llm_judge" in scorers and not req.judge_model_id:
        raise RunRequestError(400, "scorer 'llm_judge' needs judge_model_id")
    if req.concurrency < 1 or req.concurrency > 64:
        raise RunRequestError(400, "concurrency must be between 1 and 64")
    if req.limit is not None and req.limit < 1:
        raise RunRequestError(400, "limit must be >= 1")
    total = min(req.limit, ds.size) if req.limit else ds.size
    run = Run(
        id=uuid.uuid4().hex[:8],
        created_at=utcnow(),
        status="queued",
        dataset_id=ds.id,
        prompt_id=prompt.id,
        model_id=model.id,
        judge_model_id=req.judge_model_id,
        scorers=scorers,
        params={
            "temperature": req.temperature,
            "max_tokens": req.max_tokens,
            "limit": req.limit,
            "concurrency": req.concurrency,
            "seed": req.seed,
        },
        progress_done=0,
        progress_total=total,
    )
    session.add(run)
    session.commit()
    return run


def run_to_dict(run: Run, models: list[ModelSpec]) -> dict:
    model = get_model(models, run.model_id)
    return {
        "id": run.id,
        "created_at": iso(run.created_at),
        "finished_at": iso(run.finished_at),
        "status": run.status,
        "dataset_id": run.dataset_id,
        "prompt_id": run.prompt_id,
        "model_id": run.model_id,
        "judge_model_id": run.judge_model_id,
        "scorers": run.scorers,
        "params": run.params,
        "error": run.error,
        "summary": run.summary,
        "progress": {"done": run.progress_done, "total": run.progress_total},
        "model_display_name": model.display_name if model else run.model_id,
    }


def list_runs(session: Session, dataset_id: str | None, model_id: str | None) -> list[Run]:
    q = select(Run)
    if dataset_id:
        q = q.where(Run.dataset_id == dataset_id)
    if model_id:
        q = q.where(Run.model_id == model_id)
    return list(session.scalars(q.order_by(Run.created_at.desc(), Run.id.desc())))
