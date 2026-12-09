"""Run the full prompt x model benchmark matrix through the runner (not HTTP).

For each dataset, each of its prompts x each local model (except the judge) on the whole dataset,
plus a judge re-run of every gsm8k-cot prompt with the judge model. Temperature 0, concurrency 4.
Writes results/benchmarks.json and results/benchmarks.md.

    cd backend
    uv run python ../scripts/run_benchmarks.py                       # full matrix
    uv run python ../scripts/run_benchmarks.py --limit 3 --models gemma3-1b-q4   # smoke

Timed runs take the shared GPU lock (a .gpu-lock file next to the repo) and wait for the GPU to be idle.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from evalstudio.config import get_settings
from evalstudio.db import init_db, make_engine, make_session_factory
from evalstudio.models import Prompt, Run
from evalstudio.providers.hub import ProviderHub
from evalstudio.registry import find_llama_server, get_model, load_models
from evalstudio.runner import RunManager
from evalstudio.seed import seed
from evalstudio.services import RunRequest, create_run

REPO = Path(__file__).resolve().parents[1]
DEFAULT_MODELS = ["qwen2.5-1.5b-q4", "gemma3-1b-q4", "llama3.2-3b-q4", "qwen3-1.7b-q8"]
DEFAULT_DATASETS = ["gsm8k-100", "banking77-10x8", "gst-invoice-extract-50"]
JUDGE_DEFAULT = "qwen3-4b-q4"
LOCK_FILE = REPO.parent / ".gpu-lock"
PROJECT = "llm-eval-studio"


# --- GPU lock -------------------------------------------------------------------------------


def gpu_util() -> int | None:
    try:
        out = (
            subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                timeout=20,
            )
            .stdout.strip()
            .splitlines()[0]
        )
        return int(out)
    except Exception:
        return None


def acquire_gpu_lock(
    lock: Path, max_wait_s: float = 1800, poll_s: float = 60, run_if_busy: bool = False
) -> bool:
    """Create the lock file (O_EXCL), waiting up to 30 min; then wait for utilization < 10%."""
    deadline = time.time() + max_wait_s
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, PROJECT.encode())
            os.close(fd)
            break
        except FileExistsError:
            holder = lock.read_text().strip() if lock.exists() else "?"
            if time.time() > deadline:
                print(
                    f"GPU lock still held by {holder!r} after {max_wait_s / 60:.0f} min; giving up",
                    file=sys.stderr,
                )
                return False
            print(f"GPU lock held by {holder!r}; waiting {poll_s:.0f}s ...", file=sys.stderr)
            time.sleep(poll_s)
    while True:
        u = gpu_util()
        if u is None or u < 10:
            return True
        if time.time() > deadline:
            if run_if_busy:
                print(f"GPU still busy ({u}%); running anyway (--run-if-busy)", file=sys.stderr)
                return True
            lock.unlink(missing_ok=True)
            print(f"GPU utilization stayed at {u}% (needs < 10%); giving up", file=sys.stderr)
            return False
        print(f"GPU busy ({u}%); waiting {poll_s:.0f}s ...", file=sys.stderr)
        time.sleep(poll_s)


# --- hardware -------------------------------------------------------------------------------


def _run(cmd: list[str]) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return (r.stdout + r.stderr).strip()
    except Exception:
        return ""


def hardware_info(llama_bin: str | None) -> dict:
    smi = _run(
        [
            "nvidia-smi",
            "--query-gpu=name,driver_version,memory.total,power.limit",
            "--format=csv,noheader",
        ]
    ).splitlines()
    name, driver, vram, plimit = (
        ([x.strip() for x in smi[0].split(",")] + [""] * 4)[:4] if smi else ("",) * 4
    )
    cpu = (
        _run(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"])
        if platform.system() == "Windows"
        else platform.processor()
    )
    build = ""
    if llama_bin:
        text = _run([llama_bin, "--version"])
        build = next(
            (ln.strip() for ln in text.splitlines() if "version" in ln.lower()), text[:120]
        )
    return {
        "gpu": name,
        "driver": driver,
        "vram": vram,
        "gpu_power_limit": plimit,
        "cpu": cpu or platform.processor(),
        "os": platform.platform(),
        "python": platform.python_version(),
        "llama_cpp": build,
    }


# --- matrix ---------------------------------------------------------------------------------


async def run_matrix(args, results: list[dict]) -> None:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    factory = make_session_factory(engine)
    with factory() as s:
        seed(s)
    models = load_models(settings)
    hub = ProviderHub(settings)
    manager = RunManager(factory, lambda: load_models(settings), hub, settings)

    wanted = [m for m in args.models]
    for mid in wanted if args.no_judge else [*wanted, args.judge]:
        m = get_model(models, mid)
        if m is None or not m.available:
            raise SystemExit(
                f"model {mid!r} is not available: {m.reason if m else 'not in models.yaml'}"
            )

    with factory() as s:
        prompts = {
            d: [
                p.id
                for p in s.scalars(
                    select(Prompt).where(Prompt.dataset_id == d).order_by(Prompt.version)
                )
            ]
            for d in args.datasets
        }

    plan: list[tuple[str, str, str, str | None]] = []  # dataset, prompt, model, judge
    for model_id in wanted:
        for ds in args.datasets:
            for p in prompts[ds]:
                plan.append((ds, p, model_id, None))
        if not args.no_judge and "gsm8k-100" in args.datasets:
            for p in prompts["gsm8k-100"]:
                if p.startswith("gsm8k-cot"):
                    plan.append(("gsm8k-100", p, model_id, args.judge))
    print(f"{len(plan)} runs planned", file=sys.stderr)
    try:
        for i, (ds, p, model_id, judge) in enumerate(plan, 1):
            tag = f"[{i}/{len(plan)}] {ds} / {p} / {model_id}" + (
                f" + judge {judge}" if judge else ""
            )
            print(tag, file=sys.stderr, flush=True)
            req = RunRequest(
                dataset_id=ds,
                prompt_id=p,
                model_id=model_id,
                judge_model_id=judge,
                limit=args.limit,
                concurrency=args.concurrency,
                temperature=0.0,
                max_tokens=args.max_tokens,
            )
            with factory() as s:
                run_id = create_run(s, models, req).id
            t0 = time.time()
            await manager.start(run_id)
            with factory() as s:
                run = s.get(Run, run_id)
                print(
                    f"    -> {run.status} in {time.time() - t0:.0f}s, "
                    f"pass_rate={(run.summary or {}).get('pass_rate')}",
                    file=sys.stderr,
                    flush=True,
                )
                results.append(
                    {
                        "run_id": run_id,
                        "dataset_id": ds,
                        "prompt_id": p,
                        "model_id": model_id,
                        "judge_model_id": judge,
                        "status": run.status,
                        "error": run.error,
                        "limit": args.limit,
                        "summary": run.summary,
                    }
                )
            write_outputs(args, results, hardware_cache["hw"], partial=True)
    finally:
        await hub.aclose()
        engine.dispose()


# --- output ---------------------------------------------------------------------------------


def _fmt(x, nd=1, suffix=""):
    return "n/a" if x is None else f"{x:.{nd}f}{suffix}"


def render_md(args, results: list[dict], hw: dict, partial: bool) -> str:
    L = [
        "# Benchmarks",
        "",
        f"Generated {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}"
        + (" (partial)" if partial else "")
        + f" by `scripts/run_benchmarks.py` (limit={args.limit or 'full dataset'}, temperature 0, "
        f"concurrency {args.concurrency}, max_tokens {args.max_tokens}).",
        "",
        "## Hardware",
        "",
        f"- GPU: {hw['gpu']} ({hw['vram']}), driver {hw['driver']}, power limit {hw['gpu_power_limit']}",
        f"- CPU: {hw['cpu']}",
        f"- OS: {hw['os']}",
        f"- llama.cpp: {hw['llama_cpp'] or 'unknown'}",
        f"- GPU utilisation from other processes at start: {hw.get('gpu_util_at_start', 'n/a')}%"
        " (latency and energy are inflated if this is well above 0)",
        "",
    ]
    for ds in args.datasets:
        rows = [r for r in results if r["dataset_id"] == ds and not r["judge_model_id"]]
        if not rows:
            continue
        L += [
            f"## {ds}",
            "",
            "| Prompt | Model | Pass rate | Errors | p50 ms | p95 ms | tok/s | Energy Wh |",
            "|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for r in rows:
            s = r["summary"] or {}
            if r["status"] != "done" or not s:
                L.append(f"| {r['prompt_id']} | {r['model_id']} | {r['status']} | | | | | |")
                continue
            L.append(
                f"| {r['prompt_id']} | {r['model_id']} | {s['pass_rate'] * 100:.1f}% | {s['n_errors']} | "
                f"{s['latency_ms']['p50']:.0f} | {s['latency_ms']['p95']:.0f} | "
                f"{s['tokens_per_s']:.1f} | {_fmt(s['energy_wh'], 3)} |"
            )
        L.append("")
    jr = [r for r in results if r["judge_model_id"]]
    if jr:
        L += [
            "## LLM judge vs numeric_match (gsm8k, judge re-runs)",
            "",
            "| Prompt | Model | Judge | Judge pass rate | numeric_match pass rate | Agreement | Cohen's kappa |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
        for r in jr:
            s = r["summary"] or {}
            ja = s.get("judge_agreement")
            if r["status"] != "done" or not ja:
                L.append(
                    f"| {r['prompt_id']} | {r['model_id']} | {r['judge_model_id']} | {r['status']} | | | |"
                )
                continue
            L.append(
                f"| {r['prompt_id']} | {r['model_id']} | {r['judge_model_id']} | "
                f"{s['scores']['llm_judge']['pass_rate'] * 100:.1f}% | "
                f"{s['scores']['numeric_match']['pass_rate'] * 100:.1f}% | {ja['agree'] * 100:.1f}% | "
                f"{ja['kappa']:.2f} |"
            )
        L.append("")
    L += [
        "## Notes",
        "",
        "- Latency is per request with 4 concurrent requests on one llama-server (`--parallel 4`), "
        "so it includes queueing inside the server. tok/s is aggregate output tokens over generation wall time.",
        "- Energy is NVML board power of the whole GPU (sampled every 200 ms) integrated over generation "
        "(+ judge) time, excluding model load. It includes any other process using the GPU at the time.",
        "- Judge re-runs repeat the generation, so their latency/energy are not additional data points.",
        "",
    ]
    return "\n".join(L)


def write_outputs(args, results, hw, partial=False) -> None:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "partial": partial,
        "hardware": hw,
        "settings": {
            "limit": args.limit,
            "concurrency": args.concurrency,
            "temperature": 0.0,
            "max_tokens": args.max_tokens,
            "models": args.models,
            "datasets": args.datasets,
            "judge": None if args.no_judge else args.judge,
        },
        "runs": results,
    }
    (out / "benchmarks.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    (out / "benchmarks.md").write_text(render_md(args, results, hw, partial), encoding="utf-8")


hardware_cache: dict = {}


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--models", default=",".join(DEFAULT_MODELS), help="comma-separated model ids")
    ap.add_argument(
        "--datasets", default=",".join(DEFAULT_DATASETS), help="comma-separated dataset ids"
    )
    ap.add_argument(
        "--limit", type=int, default=None, help="items per run (default: whole dataset)"
    )
    ap.add_argument("--judge", default=JUDGE_DEFAULT)
    ap.add_argument("--no-judge", action="store_true", help="skip the gsm8k judge re-runs")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--max-tokens", type=int, default=512)
    ap.add_argument("--out", default=str(REPO / "results"))
    ap.add_argument("--lock-file", default=str(LOCK_FILE))
    ap.add_argument(
        "--no-gpu-lock", action="store_true", help="skip the shared GPU lock (smoke tests only)"
    )
    ap.add_argument(
        "--run-if-busy",
        action="store_true",
        help="after the 30 min wait, run even if another process keeps the GPU busy "
        "(the utilisation seen at start is recorded in the report)",
    )
    args = ap.parse_args()
    args.models = [m for m in args.models.split(",") if m]
    args.datasets = [d for d in args.datasets.split(",") if d]

    lock = Path(args.lock_file)
    have_lock = False
    if not args.no_gpu_lock:
        if not acquire_gpu_lock(lock, run_if_busy=args.run_if_busy):
            return 3
        have_lock = True
    results: list[dict] = []
    try:
        hardware_cache["hw"] = hardware_info(find_llama_server(get_settings()))
        hardware_cache["hw"]["gpu_util_at_start"] = gpu_util()
        asyncio.run(run_matrix(args, results))
        write_outputs(args, results, hardware_cache["hw"], partial=False)
        print(f"wrote {Path(args.out) / 'benchmarks.json'} and benchmarks.md", file=sys.stderr)
        return 0 if all(r["status"] == "done" for r in results) else 1
    finally:
        if have_lock:
            lock.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
