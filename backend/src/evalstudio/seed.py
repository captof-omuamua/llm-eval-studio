"""Idempotent loader for the built-in datasets and prompts."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .models import Dataset, DatasetItem, Prompt

DATA_DIR = Path(__file__).parent / "datasets"


def seed(session: Session, data_dir: Path = DATA_DIR) -> dict:
    catalog = yaml.safe_load((data_dir / "catalog.yaml").read_text(encoding="utf-8"))["datasets"]
    prompts = yaml.safe_load((data_dir / "prompts.yaml").read_text(encoding="utf-8"))["prompts"]
    stats = {"datasets": 0, "items_loaded": 0, "prompts": 0}
    for entry in catalog:
        rows = [
            json.loads(line)
            for line in (data_dir / entry["file"]).read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        ds = session.get(Dataset, entry["id"])
        if ds is None:
            ds = Dataset(id=entry["id"])
            session.add(ds)
        ds.name = entry["name"]
        ds.description = " ".join(entry["description"].split())
        ds.task_type = entry["task_type"]
        ds.default_scorers = entry["default_scorers"]
        ds.size = len(rows)
        session.flush()
        have = session.scalar(
            select(func.count()).select_from(DatasetItem).where(DatasetItem.dataset_id == ds.id)
        )
        if have != len(rows):
            session.execute(delete(DatasetItem).where(DatasetItem.dataset_id == ds.id))
            session.add_all(
                DatasetItem(
                    dataset_id=ds.id,
                    idx=r["idx"],
                    input=r["input"],
                    expected=r["expected"],
                    meta=r.get("meta", {}),
                )
                for r in rows
            )
            stats["items_loaded"] += len(rows)
        stats["datasets"] += 1
    session.flush()
    for p in prompts:
        row = session.get(Prompt, p["id"])
        if row is None:
            row = Prompt(id=p["id"])
            session.add(row)
        row.dataset_id = p["dataset_id"]
        row.version = p.get("version", 1)
        row.name = p["name"]
        row.system = p.get("system", "")
        row.template = p["template"]
        row.notes = p.get("notes", "")
        stats["prompts"] += 1
    session.commit()
    return stats
