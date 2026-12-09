"""Async run executor: bounded concurrency, retries, progress, judge phase, energy."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .energy import EnergySampler
from .models import Dataset, DatasetItem, Prompt, Result, Run, utcnow
from .providers.base import Completion, ProviderError
from .providers.hub import ProviderHub
from .registry import ModelSpec, get_model
from .scorers import DETERMINISTIC, run_deterministic
from .scorers.judge import (
    build_judge_messages,
    parse_verdict,
    reference_text,
    verdict_to_score,
)
from .summary import ResultRow, compute_summary
from .templating import build_messages

MAX_RETRIES = 2


@dataclass
class _Item:
    id: int
    idx: int
    input: dict
    expected: dict


def compute_passed(scorers: list[str], scores: dict) -> bool:
    """All deterministic scorers must pass; if there are none, the judge verdict decides."""
    det = [s for s in scorers if s in DETERMINISTIC]
    if det:
        return bool(scores) and all(scores.get(s, {}).get("passed") for s in det)
    j = scores.get("llm_judge")
    return bool(j and j["passed"])


class RunManager:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        models_loader: Callable[[], list[ModelSpec]],
        hub: ProviderHub,
        settings: Settings,
    ):
        self.session_factory = session_factory
        self.models_loader = models_loader
        self.hub = hub
        self.settings = settings
        self.tasks: dict[str, asyncio.Task] = {}
        self._gpu_lock = asyncio.Lock()  # one local model at a time

    # --- lifecycle -----------------------------------------------------------------------

    def start(self, run_id: str) -> asyncio.Task:
        task = asyncio.get_running_loop().create_task(self.execute(run_id), name=f"run-{run_id}")
        self.tasks[run_id] = task
        task.add_done_callback(lambda _t, rid=run_id: self.tasks.pop(rid, None))
        return task

    def is_active(self, run_id: str) -> bool:
        return run_id in self.tasks

    async def cancel(self, run_id: str) -> None:
        task = self.tasks.get(run_id)
        if task is not None:
            task.cancel()
            try:
                await task
            except (asyncio.CancelledError, Exception):
                pass

    async def shutdown(self) -> None:
        for rid in list(self.tasks):
            await self.cancel(rid)

    def mark_stale(self) -> int:
        with self.session_factory() as s:
            runs = s.scalars(select(Run).where(Run.status.in_(["queued", "running", "judging"])))
            n = 0
            for r in runs:
                r.status, r.error, r.finished_at = (
                    "failed",
                    "interrupted by server restart",
                    utcnow(),
                )
                n += 1
            s.commit()
            return n

    # --- helpers -------------------------------------------------------------------------

    def _update_run(self, run_id: str, **fields) -> None:
        with self.session_factory() as s:
            run = s.get(Run, run_id)
            for k, v in fields.items():
                setattr(run, k, v)
            s.commit()

    async def _call_with_retries(self, fn: Callable[[], object]) -> Completion:
        attempt = 0
        while True:
            try:
                return await fn()  # type: ignore[misc]
            except ProviderError as e:
                if not e.transient or attempt >= MAX_RETRIES:
                    raise
            await asyncio.sleep(self.settings.retry_backoff_s * (2**attempt))
            attempt += 1

    # --- execution -----------------------------------------------------------------------

    async def execute(self, run_id: str) -> None:
        models = self.models_loader()
        with self.session_factory() as s:
            run = s.get(Run, run_id)
            params = dict(run.params)
            scorers = list(run.scorers)
            model = get_model(models, run.model_id)
            judge = get_model(models, run.judge_model_id) if run.judge_model_id else None
        uses_gpu = any(m is not None and m.kind == "local" for m in (model, judge))
        try:
            if model is None:
                raise RuntimeError(f"model {run.model_id!r} not in registry")
            if uses_gpu:
                async with self._gpu_lock:
                    await self._execute_locked(run_id, model, judge, params, scorers, True)
            else:
                await self._execute_locked(run_id, model, judge, params, scorers, False)
        except asyncio.CancelledError:
            self._finalize(run_id, "cancelled", None, None)
            raise
        except Exception as e:  # the run failed as a whole
            self._finalize(run_id, "failed", f"{type(e).__name__}: {e}", None)

    def _finalize(self, run_id: str, status: str, error: str | None, summary: dict | None) -> None:
        with self.session_factory() as s:
            run = s.get(Run, run_id)
            if summary is None and run.status != "queued":
                summary = self._summarize(s, run, wall_s=0.0, gen_wall_s=None, energy_wh=None)
            run.status, run.error, run.summary, run.finished_at = status, error, summary, utcnow()
            s.commit()

    def _summarize(self, s: Session, run: Run, *, wall_s, gen_wall_s, energy_wh, judge_cost=None):
        rows = [
            ResultRow(
                r.error, r.passed, r.latency_ms, r.tokens_in, r.tokens_out, r.cost_usd, r.scores
            )
            for r in s.scalars(select(Result).where(Result.run_id == run.id))
        ]
        return compute_summary(
            rows,
            scorers=run.scorers,
            deterministic=list(DETERMINISTIC),
            wall_s=wall_s,
            gen_wall_s=gen_wall_s,
            energy_wh=energy_wh,
            energy_price_inr_per_kwh=self.settings.energy_price_inr_per_kwh,
            judge_cost_usd=judge_cost,
        )

    async def _execute_locked(
        self,
        run_id: str,
        model: ModelSpec,
        judge: ModelSpec | None,
        params: dict,
        scorers: list[str],
        uses_gpu: bool,
    ) -> None:
        with self.session_factory() as s:
            run = s.get(Run, run_id)
            ds = s.get(Dataset, run.dataset_id)
            prompt = s.get(Prompt, run.prompt_id)
            q = select(DatasetItem).where(DatasetItem.dataset_id == ds.id).order_by(DatasetItem.idx)
            if params.get("limit"):
                q = q.limit(params["limit"])
            items = [_Item(i.id, i.idx, i.input, i.expected) for i in s.scalars(q)]
            system, template = prompt.system, prompt.template
        conc = max(1, int(params.get("concurrency", 4)))
        self._update_run(
            run_id, status="running", progress_done=0, progress_total=len(items), error=None
        )

        sampler = EnergySampler() if uses_gpu else None
        if sampler is not None:
            sampler.start()
        windows: list[tuple[float, float]] = []
        provider = self.hub.get(model)

        try:
            # --- generation phase ---
            await provider.prepare(model, conc)
            t_gen0 = time.monotonic()
            sem = asyncio.Semaphore(conc)
            done = 0

            async def gen_one(item: _Item) -> None:
                nonlocal done
                async with sem:
                    res = await self._generate_item(
                        provider, model, item, system, template, params, scorers
                    )
                with self.session_factory() as s:
                    s.add(Result(run_id=run_id, item_id=item.id, **res))
                    done += 1
                    r = s.get(Run, run_id)
                    r.progress_done = done
                    s.commit()

            await asyncio.gather(*(gen_one(it) for it in items))
            t_gen1 = time.monotonic()
            windows.append((t_gen0, t_gen1))

            # --- judge phase ---
            judge_cost = None
            if judge is not None:
                judge_cost = await self._judge_phase(run_id, judge, items, conc, scorers, windows)

            wall = sum(b - a for a, b in windows)
            energy = sampler.energy_wh(windows) if sampler is not None else None
            with self.session_factory() as s:
                run = s.get(Run, run_id)
                summary = self._summarize(
                    s,
                    run,
                    wall_s=wall,
                    gen_wall_s=t_gen1 - t_gen0,
                    energy_wh=energy,
                    judge_cost=judge_cost,
                )
            self._finalize(run_id, "done", None, summary)
        finally:
            if sampler is not None:
                sampler.stop()

    async def _generate_item(
        self,
        provider,
        model: ModelSpec,
        item: _Item,
        system: str,
        template: str,
        params: dict,
        scorers: list[str],
    ) -> dict:
        started = utcnow()
        messages: list[dict] = []
        request: dict = {}
        try:
            messages = build_messages(system, template, item.input)
            comp = await self._call_with_retries(
                lambda: provider.generate(
                    model,
                    messages,
                    temperature=params.get("temperature", 0.0),
                    max_tokens=params.get("max_tokens", 512),
                    seed=params.get("seed"),
                    hint={"item_id": item.id, "expected": item.expected, "kind": "gen"},
                )
            )
        except asyncio.CancelledError:
            raise
        except Exception as e:
            return {
                "output": "",
                "error": f"{type(e).__name__}: {e}",
                "latency_ms": 0.0,
                "ttft_ms": None,
                "tokens_in": 0,
                "tokens_out": 0,
                "cost_usd": 0.0,
                "scores": {},
                "passed": False,
                "trace": {
                    "messages": messages,
                    "request": request,
                    "response_raw": {},
                    "timings": {
                        "started_at": started.isoformat() + "Z",
                        "ended_at": None,
                        "latency_ms": None,
                        "ttft_ms": None,
                    },
                    "judge": None,
                },
            }
        scores = run_deterministic(scorers, comp.text, item.expected)
        passed = compute_passed(scorers, scores) if scores else False
        return {
            "output": comp.text,
            "error": None,
            "latency_ms": comp.latency_ms,
            "ttft_ms": comp.ttft_ms,
            "tokens_in": comp.tokens_in,
            "tokens_out": comp.tokens_out,
            "cost_usd": model.cost(comp.tokens_in, comp.tokens_out),
            "scores": scores,
            "passed": passed,
            "trace": {
                "messages": messages,
                "request": comp.request,
                "response_raw": comp.response_raw,
                "timings": {
                    "started_at": started.isoformat() + "Z",
                    "ended_at": utcnow().isoformat() + "Z",
                    "latency_ms": comp.latency_ms,
                    "ttft_ms": comp.ttft_ms,
                },
                "judge": None,
            },
        }

    async def _judge_phase(self, run_id, judge: ModelSpec, items, conc, scorers, windows) -> float:
        self._update_run(run_id, status="judging", progress_done=0)
        provider = self.hub.get(judge)
        await provider.prepare(judge, conc)
        with self.session_factory() as s:
            todo = [
                (r.id, r.item_id, r.output)
                for r in s.scalars(select(Result).where(Result.run_id == run_id))
                if not r.error
            ]
            self._update_run(run_id, progress_total=len(todo))
        by_item = {it.id: it for it in items}
        sem = asyncio.Semaphore(conc)
        total_cost = 0.0
        done = 0
        t0 = time.monotonic()

        async def judge_one(result_id: int, item_id: int, output: str) -> None:
            nonlocal total_cost, done
            item = by_item[item_id]
            messages = build_judge_messages(item.input, item.expected, output)
            verdict, reasoning, raw, cost, tin, tout = None, "", {}, 0.0, 0, 0
            try:
                async with sem:
                    comp = await self._call_with_retries(
                        lambda: provider.generate(
                            judge,
                            messages,
                            temperature=0.0,
                            max_tokens=256,
                            seed=0,
                            hint={
                                "item_id": item_id,
                                "kind": "judge",
                                "reference": reference_text(item.expected),
                                "candidate": output,
                            },
                        )
                    )
                verdict, reasoning = parse_verdict(comp.text)
                raw = comp.response_raw
                tin, tout = comp.tokens_in, comp.tokens_out
                cost = judge.cost(tin, tout)
                score = verdict_to_score(verdict, reasoning)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                from .scorers.exact import ScoreResult

                score = ScoreResult(0.0, False, f"judge error: {type(e).__name__}: {e}")
                reasoning = score.detail
            total_cost += cost
            with self.session_factory() as s:
                r = s.get(Result, result_id)
                scores = dict(r.scores)
                scores["llm_judge"] = score.to_dict()
                r.scores = scores
                r.passed = compute_passed(scorers, scores)
                trace = dict(r.trace)
                trace["judge"] = {
                    "model_id": judge.id,
                    "messages": messages,
                    "response_raw": raw,
                    "verdict": verdict,
                    "reasoning": reasoning,
                    "tokens_in": tin,
                    "tokens_out": tout,
                    "cost_usd": cost,
                }
                r.trace = trace
                done += 1
                run = s.get(Run, run_id)
                run.progress_done = done
                s.commit()

        await asyncio.gather(*(judge_one(*t) for t in todo))
        windows.append((t0, time.monotonic()))
        return total_cost
