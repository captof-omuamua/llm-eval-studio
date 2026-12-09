"""FastAPI app. All routes live under /api (see docs/DESIGN.md for the contract)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import Session

from . import __version__
from .config import Settings, get_settings
from .db import init_db, make_engine, make_session_factory
from .models import Dataset, DatasetItem, Prompt, Result, Run
from .providers.base import Provider
from .providers.hub import ProviderHub
from .registry import ModelSpec, get_model, load_models
from .runner import RunManager
from .scorers import SCORER_INFOS
from .seed import seed
from .services import RunRequest, RunRequestError, create_run, list_runs, run_to_dict


class RunCreate(BaseModel):
    dataset_id: str
    prompt_id: str
    model_id: str
    scorers: list[str] | None = None
    judge_model_id: str | None = None
    limit: int | None = Field(default=None, ge=1)
    concurrency: int = Field(default=4, ge=1, le=64)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    max_tokens: int = Field(default=512, ge=1, le=8192)
    seed: int = 42


def create_app(
    settings: Settings | None = None,
    provider_overrides: dict[str, Provider] | None = None,
) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        init_db(engine)
        factory = make_session_factory(engine)
        with factory() as s:
            seed(s)
        hub = ProviderHub(settings, provider_overrides)
        manager = RunManager(factory, lambda: load_models(settings), hub, settings)
        manager.mark_stale()
        app.state.engine = engine
        app.state.session_factory = factory
        app.state.hub = hub
        app.state.manager = manager
        try:
            yield
        finally:
            await manager.shutdown()
            await hub.aclose()
            engine.dispose()

    app = FastAPI(title="llm-eval-studio", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.state.settings = settings

    def db(request: Request) -> Session:
        return request.app.state.session_factory()

    def models_of(request: Request) -> list[ModelSpec]:
        return load_models(request.app.state.settings)

    # --- meta ----------------------------------------------------------------------------

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__, "mock_only": settings.mock_only}

    @app.get("/api/models")
    def models(request: Request):
        return [m.to_api() for m in models_of(request)]

    @app.get("/api/scorers")
    def scorers():
        return [
            {
                "id": s.id,
                "name": s.name,
                "description": s.description,
                "deterministic": s.deterministic,
            }
            for s in SCORER_INFOS
        ]

    # --- datasets / prompts --------------------------------------------------------------

    @app.get("/api/datasets")
    def datasets(request: Request):
        with db(request) as s:
            return [
                {
                    "id": d.id,
                    "name": d.name,
                    "description": d.description,
                    "task_type": d.task_type,
                    "size": d.size,
                    "default_scorers": d.default_scorers,
                }
                for d in s.scalars(select(Dataset).order_by(Dataset.id))
            ]

    @app.get("/api/datasets/{dataset_id}/items")
    def dataset_items(
        request: Request,
        dataset_id: str,
        offset: int = Query(0, ge=0),
        limit: int = Query(50, ge=1, le=500),
    ):
        with db(request) as s:
            if s.get(Dataset, dataset_id) is None:
                raise HTTPException(404, f"dataset {dataset_id!r} not found")
            total = s.scalar(
                select(func.count())
                .select_from(DatasetItem)
                .where(DatasetItem.dataset_id == dataset_id)
            )
            rows = s.scalars(
                select(DatasetItem)
                .where(DatasetItem.dataset_id == dataset_id)
                .order_by(DatasetItem.idx)
                .offset(offset)
                .limit(limit)
            )
            return {
                "total": total,
                "items": [
                    {"id": i.id, "idx": i.idx, "input": i.input, "expected": i.expected}
                    for i in rows
                ],
            }

    @app.get("/api/prompts")
    def prompts(request: Request, dataset_id: str | None = None):
        with db(request) as s:
            q = select(Prompt).order_by(Prompt.dataset_id, Prompt.version, Prompt.id)
            if dataset_id:
                q = q.where(Prompt.dataset_id == dataset_id)
            return [
                {
                    "id": p.id,
                    "dataset_id": p.dataset_id,
                    "version": p.version,
                    "name": p.name,
                    "system": p.system,
                    "template": p.template,
                    "notes": p.notes,
                }
                for p in s.scalars(q)
            ]

    # --- runs ----------------------------------------------------------------------------

    @app.post("/api/runs", status_code=201)
    async def post_run(request: Request, body: RunCreate):
        with db(request) as s:
            try:
                run = create_run(s, models_of(request), RunRequest(**body.model_dump()))
            except RunRequestError as e:
                raise HTTPException(e.status, e.message) from e
            run_id = run.id
        request.app.state.manager.start(run_id)
        with db(request) as s:
            return run_to_dict(s.get(Run, run_id), models_of(request))

    @app.get("/api/runs")
    def get_runs(request: Request, dataset_id: str | None = None, model_id: str | None = None):
        ms = models_of(request)
        with db(request) as s:
            return [run_to_dict(r, ms) for r in list_runs(s, dataset_id, model_id)]

    def _get_run(s: Session, run_id: str) -> Run:
        run = s.get(Run, run_id)
        if run is None:
            raise HTTPException(404, f"run {run_id!r} not found")
        return run

    @app.get("/api/runs/{run_id}")
    def get_run(request: Request, run_id: str):
        with db(request) as s:
            return run_to_dict(_get_run(s, run_id), models_of(request))

    @app.delete("/api/runs/{run_id}", status_code=204)
    async def delete_run(request: Request, run_id: str):
        with db(request) as s:
            _get_run(s, run_id)
        await request.app.state.manager.cancel(run_id)
        with db(request) as s:
            run = s.get(Run, run_id)
            if run is not None:
                s.delete(run)
                s.commit()
        return Response(status_code=204)

    @app.post("/api/runs/{run_id}/cancel")
    async def cancel_run(request: Request, run_id: str):
        with db(request) as s:
            _get_run(s, run_id)
        await request.app.state.manager.cancel(run_id)
        with db(request) as s:
            return run_to_dict(_get_run(s, run_id), models_of(request))

    @app.get("/api/runs/{run_id}/results")
    def get_results(
        request: Request,
        run_id: str,
        filter: Literal["all", "passed", "failed", "errors"] = "all",  # noqa: A002
        offset: int = Query(0, ge=0),
        limit: int = Query(50, ge=1, le=500),
        q: str | None = None,
    ):
        with db(request) as s:
            _get_run(s, run_id)
            base = (
                select(Result, DatasetItem)
                .join(DatasetItem, DatasetItem.id == Result.item_id)
                .where(Result.run_id == run_id)
            )
            if filter == "passed":
                base = base.where(Result.passed.is_(True))
            elif filter == "failed":
                base = base.where(Result.passed.is_(False), Result.error.is_(None))
            elif filter == "errors":
                base = base.where(Result.error.is_not(None))
            if q:
                like = f"%{q.lower()}%"
                base = base.where(
                    or_(
                        func.lower(cast(DatasetItem.input, String)).like(like),
                        func.lower(cast(DatasetItem.expected, String)).like(like),
                        func.lower(Result.output).like(like),
                    )
                )
            total = s.scalar(select(func.count()).select_from(base.subquery()))
            rows = s.execute(base.order_by(DatasetItem.idx).offset(offset).limit(limit)).all()
            return {
                "total": total,
                "items": [
                    {
                        "id": r.id,
                        "item_id": r.item_id,
                        "idx": it.idx,
                        "input": it.input,
                        "expected": it.expected,
                        "output": r.output,
                        "passed": r.passed,
                        "scores": r.scores,
                        "latency_ms": r.latency_ms,
                        "tokens_in": r.tokens_in,
                        "tokens_out": r.tokens_out,
                        "cost_usd": r.cost_usd,
                        "error": r.error,
                    }
                    for r, it in rows
                ],
            }

    @app.get("/api/results/{result_id}/trace")
    def get_trace(request: Request, result_id: int):
        with db(request) as s:
            r = s.get(Result, result_id)
            if r is None:
                raise HTTPException(404, f"result {result_id} not found")
            return {"result_id": r.id, "run_id": r.run_id, "trace": r.trace}

    # --- compare / leaderboard -----------------------------------------------------------

    @app.get("/api/compare")
    def compare(request: Request, base: str, head: str):
        ms = models_of(request)
        with db(request) as s:
            b, h = _get_run(s, base), _get_run(s, head)
            if b.dataset_id != h.dataset_id:
                raise HTTPException(
                    400, f"runs are on different datasets ({b.dataset_id} vs {h.dataset_id})"
                )

            def load(run_id: str) -> dict[int, Result]:
                return {
                    r.item_id: r for r in s.scalars(select(Result).where(Result.run_id == run_id))
                }

            rb, rh = load(base), load(head)
            items_meta = {
                i.id: i
                for i in s.scalars(
                    select(DatasetItem).where(DatasetItem.dataset_id == b.dataset_id)
                )
            }
            order = {"regressed": 0, "improved": 1, "same_fail": 2, "same_pass": 3}
            counts = {k: 0 for k in order}
            items = []

            def side(r: Result) -> dict:
                return {
                    "output": r.output,
                    "passed": r.passed,
                    "scores": r.scores,
                    "latency_ms": r.latency_ms,
                }

            for item_id in rb.keys() & rh.keys():
                x, y = rb[item_id], rh[item_id]
                if x.passed and y.passed:
                    change = "same_pass"
                elif x.passed and not y.passed:
                    change = "regressed"
                elif not x.passed and y.passed:
                    change = "improved"
                else:
                    change = "same_fail"
                counts[change] += 1
                it = items_meta[item_id]
                items.append(
                    {
                        "item_id": item_id,
                        "idx": it.idx,
                        "input": it.input,
                        "expected": it.expected,
                        "base": side(x),
                        "head": side(y),
                        "change": change,
                    }
                )
            items.sort(key=lambda d: (order[d["change"]], d["idx"]))
            sb, sh = b.summary or {}, h.summary or {}

            def d(get) -> float:
                try:
                    return round(get(sh) - get(sb), 4)
                except (KeyError, TypeError):
                    return 0.0

            return {
                "base": run_to_dict(b, ms),
                "head": run_to_dict(h, ms),
                "delta": {
                    "pass_rate": d(lambda x: x["pass_rate"]),
                    "latency_p50_ms": d(lambda x: x["latency_ms"]["p50"]),
                    "latency_p95_ms": d(lambda x: x["latency_ms"]["p95"]),
                    "cost_usd": d(lambda x: x["cost_usd"]),
                    "tokens_out": d(lambda x: x["tokens_out"]),
                },
                "counts": counts,
                "items": items,
            }

    @app.get("/api/leaderboard")
    def leaderboard(request: Request, dataset_id: str | None = None):
        ms = models_of(request)
        with db(request) as s:
            q = select(Run).where(Run.status == "done")
            if dataset_id:
                q = q.where(Run.dataset_id == dataset_id)
            best: dict[tuple[str, str, str], Run] = {}
            for r in s.scalars(q):
                if not r.summary:
                    continue
                key = (r.dataset_id, r.model_id, r.prompt_id)
                cur = best.get(key)
                rank = (r.summary["pass_rate"], -r.summary["latency_ms"]["p50"])
                if cur is None or rank > (
                    cur.summary["pass_rate"],
                    -cur.summary["latency_ms"]["p50"],
                ):
                    best[key] = r
            out = []
            for r in best.values():
                sm = r.summary
                m = get_model(ms, r.model_id)
                out.append(
                    {
                        "model_id": r.model_id,
                        "display_name": m.display_name if m else r.model_id,
                        "dataset_id": r.dataset_id,
                        "prompt_id": r.prompt_id,
                        "run_id": r.id,
                        "pass_rate": sm["pass_rate"],
                        "p50_ms": sm["latency_ms"]["p50"],
                        "p95_ms": sm["latency_ms"]["p95"],
                        "tokens_per_s": sm["tokens_per_s"],
                        "cost_usd": sm["cost_usd"],
                        "energy_wh": sm.get("energy_wh"),
                        "n": sm["n"],
                    }
                )
            out.sort(key=lambda e: (-e["pass_rate"], e["p50_ms"], e["model_id"]))
            return out

    return app


app = create_app()
