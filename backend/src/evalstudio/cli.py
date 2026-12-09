"""`evalstudio` command line interface."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Annotated

import typer

from .config import get_settings
from .db import init_db, make_engine, make_session_factory
from .models import Run
from .providers.hub import ProviderHub
from .registry import load_models
from .runner import RunManager
from .seed import seed as seed_db
from .services import RunRequest, RunRequestError, create_run, list_runs, run_to_dict

app = typer.Typer(add_completion=False, help="llm-eval-studio: run and compare LLM evals.")


def _setup():
    settings = get_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as s:
        seed_db(s)
    return settings, factory


@app.command()
def seed() -> None:
    """Load the built-in datasets and prompts into the database (idempotent)."""
    settings = get_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    with make_session_factory(engine)() as s:
        stats = seed_db(s)
    typer.echo(json.dumps(stats))


@app.command()
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
    reload: bool = False,
) -> None:
    """Start the API (uvicorn)."""
    import uvicorn

    uvicorn.run("evalstudio.api:app", host=host, port=port, reload=reload)


async def execute_run_cli(req: RunRequest, quiet: bool = False) -> dict:
    """Create and execute a run in-process, printing progress. Returns the run dict."""
    settings, factory = _setup()
    models = load_models(settings)
    hub = ProviderHub(settings)
    manager = RunManager(factory, lambda: load_models(settings), hub, settings)
    with factory() as s:
        run_id = create_run(s, models, req).id
    task = manager.start(run_id)
    last = None
    try:
        while not task.done():
            await asyncio.sleep(0.5)
            with factory() as s:
                r = s.get(Run, run_id)
                line = f"[{r.status}] {r.progress_done}/{r.progress_total}"
            if line != last and not quiet:
                print(line, file=sys.stderr, flush=True)
                last = line
        await task
    except (KeyboardInterrupt, asyncio.CancelledError):
        await manager.cancel(run_id)
        raise
    finally:
        await hub.aclose()
    with factory() as s:
        return run_to_dict(s.get(Run, run_id), models)


@app.command()
def run(
    dataset: Annotated[str, typer.Option(help="dataset id")],
    prompt: Annotated[str, typer.Option(help="prompt id")],
    model: Annotated[str, typer.Option(help="model id from models.yaml")],
    scorers: Annotated[str | None, typer.Option(help="comma-separated scorer ids")] = None,
    judge: Annotated[str | None, typer.Option(help="judge model id (adds llm_judge)")] = None,
    limit: int | None = None,
    concurrency: int = 4,
    temperature: float = 0.0,
    max_tokens: int = 512,
    seed: int = 42,
    json_out: Annotated[Path | None, typer.Option(help="write the final run JSON here")] = None,
) -> None:
    """Run an eval in-process with live progress and print the summary JSON."""
    req = RunRequest(
        dataset_id=dataset,
        prompt_id=prompt,
        model_id=model,
        scorers=[s.strip() for s in scorers.split(",") if s.strip()] if scorers else None,
        judge_model_id=judge,
        limit=limit,
        concurrency=concurrency,
        temperature=temperature,
        max_tokens=max_tokens,
        seed=seed,
    )
    try:
        result = asyncio.run(execute_run_cli(req))
    except RunRequestError as e:
        typer.echo(f"error: {e.message}", err=True)
        raise typer.Exit(2) from e
    except KeyboardInterrupt:
        typer.echo("cancelled", err=True)
        raise typer.Exit(130) from None
    out = {
        "id": result["id"],
        "status": result["status"],
        "error": result["error"],
        "summary": result["summary"],
    }
    typer.echo(json.dumps(out, indent=2))
    if json_out:
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if result["status"] != "done":
        raise typer.Exit(1)


@app.command("list")
def list_cmd(dataset: str | None = None, model: str | None = None, limit: int = 30) -> None:
    """List recent runs."""
    settings, factory = _setup()
    with factory() as s:
        runs = list_runs(s, dataset, model)[:limit]
        typer.echo(
            f"{'id':<9}{'status':<10}{'dataset':<26}{'prompt':<20}{'model':<18}"
            f"{'pass':>6}{'p50ms':>8}{'tok/s':>8}"
        )
        for r in runs:
            sm = r.summary or {}
            typer.echo(
                f"{r.id:<9}{r.status:<10}{r.dataset_id:<26}{r.prompt_id:<20}{r.model_id:<18}"
                f"{sm.get('pass_rate', float('nan')) * 100 if sm else float('nan'):>5.1f}%"
                f"{sm.get('latency_ms', {}).get('p50', float('nan')):>8.0f}"
                f"{sm.get('tokens_per_s', float('nan')):>8.1f}"
            )


@app.command()
def compare(base: str, head: str) -> None:
    """Compare two runs on the same dataset (head vs base)."""
    from fastapi.testclient import TestClient  # reuse the exact API logic

    from .api import create_app

    settings = get_settings()
    with TestClient(create_app(settings)) as client:
        r = client.get("/api/compare", params={"base": base, "head": head})
    if r.status_code != 200:
        typer.echo(f"error: {r.json().get('detail')}", err=True)
        raise typer.Exit(2)
    data = r.json()
    typer.echo(f"base {base}  ({data['base']['model_id']}, {data['base']['prompt_id']})")
    typer.echo(f"head {head}  ({data['head']['model_id']}, {data['head']['prompt_id']})")
    typer.echo("delta: " + json.dumps(data["delta"]))
    typer.echo("counts: " + json.dumps(data["counts"]))
    for it in [i for i in data["items"] if i["change"] == "regressed"][:10]:
        typer.echo(f"  regressed idx={it['idx']}: {str(it['head']['output'])[:80]!r}")


if __name__ == "__main__":
    app()
