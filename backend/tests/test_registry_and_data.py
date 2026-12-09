from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from evalstudio.config import Settings
from evalstudio.datasets import build_invoices as inv
from evalstudio.db import init_db, make_engine, make_session_factory
from evalstudio.models import Dataset, DatasetItem, Prompt
from evalstudio.registry import ModelSpec, load_models
from evalstudio.seed import DATA_DIR, seed
from tests.conftest import make_settings


def models_yaml(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "models.yaml"
    p.write_text(body, encoding="utf-8")
    return p


def test_repo_models_yaml_parses_and_has_expected_ids(tmp_path):
    s = make_settings(tmp_path, mock_only=False)
    ids = [m.id for m in load_models(s)]
    assert ids == [
        "mock-good",
        "mock-bad",
        "qwen2.5-1.5b-q4",
        "gemma3-1b-q4",
        "llama3.2-3b-q4",
        "qwen3-1.7b-q8",
        "qwen3-4b-q4",
        "gpt-4.1-mini",
        "claude-haiku-4-5",
    ]


def test_mock_only_lists_only_mocks(tmp_path):
    ms = load_models(make_settings(tmp_path, mock_only=True))
    assert [m.id for m in ms] == ["mock-good", "mock-bad"] and all(m.available for m in ms)


def test_local_model_availability(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    gguf = tmp_path / "m.gguf"
    gguf.write_bytes(b"x" * 2000)
    binary = tmp_path / "llama-server.exe"
    binary.write_text("")
    yml = models_yaml(
        tmp_path,
        f"""
models:
  - {{id: ok, provider: llamacpp, kind: local, gguf: "{gguf.as_posix()}"}}
  - {{id: missing, provider: llamacpp, kind: local, gguf: "{(tmp_path / "nope.gguf").as_posix()}"}}
  - {{id: partial, provider: llamacpp, kind: local, gguf: "{gguf.as_posix()}", size_mb: 100}}
  - {{id: unexpanded, provider: llamacpp, kind: local, gguf: "${{SOME_UNSET_DIR_VAR}}/x.gguf"}}
""",
    )
    s = make_settings(tmp_path, mock_only=False, models_file=yml, llama_server_bin=str(binary))
    by = {m.id: m for m in load_models(s)}
    assert by["ok"].available and by["ok"].reason is None
    assert not by["missing"].available and "not found" in by["missing"].reason
    assert not by["partial"].available and "incomplete" in by["partial"].reason
    assert not by["unexpanded"].available
    s2 = make_settings(
        tmp_path, mock_only=False, models_file=yml, llama_server_bin=str(tmp_path / "none.exe")
    )
    assert "llama-server binary" in {m.id: m for m in load_models(s2)}["ok"].reason


def test_models_dir_expansion(tmp_path):
    (tmp_path / "w.gguf").write_bytes(b"1")
    (tmp_path / "ls.exe").write_text("")
    yml = models_yaml(
        tmp_path,
        "models:\n  - {id: w, provider: llamacpp, kind: local, gguf: '${EVALSTUDIO_MODELS_DIR}/w.gguf'}\n",
    )
    s = make_settings(
        tmp_path,
        mock_only=False,
        models_file=yml,
        models_dir=tmp_path.as_posix(),
        llama_server_bin=str(tmp_path / "ls.exe"),
    )
    m = load_models(s)[0]
    assert m.gguf == f"{tmp_path.as_posix()}/w.gguf" and m.available


def test_api_models_need_keys(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    s = make_settings(tmp_path, mock_only=False)
    from evalstudio import config

    monkeypatch.setattr(config, "ENV_FILES", ())  # ignore any real .env on this machine
    by = {m.id: m for m in load_models(s)}
    assert not by["gpt-4.1-mini"].available and "OPENAI_API_KEY" in by["gpt-4.1-mini"].reason
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    by = {m.id: m for m in load_models(s)}
    assert by["gpt-4.1-mini"].available
    assert not by["claude-haiku-4-5"].available


def test_cost_formula():
    m = ModelSpec(
        id="x",
        provider="openai",
        kind="api",
        display_name="x",
        price_in_per_mtok=0.4,
        price_out_per_mtok=1.6,
    )
    assert m.cost(1_000_000, 500_000) == pytest.approx(0.4 + 0.8)
    assert m.cost(0, 0) == 0


def test_qwen3_models_disable_thinking():
    raw = yaml.safe_load((Path(__file__).parents[2] / "models.yaml").read_text())["models"]
    for e in raw:
        if e["id"].startswith("qwen3"):
            assert e["extra_body"]["chat_template_kwargs"]["enable_thinking"] is False


# --- datasets -------------------------------------------------------------------------------


def load(name):
    return [json.loads(x) for x in (DATA_DIR / name).read_text(encoding="utf-8").splitlines()]


def test_builtin_dataset_files():
    g, b, i = (
        load("gsm8k-100.jsonl"),
        load("banking77-10x8.jsonl"),
        load("gst-invoice-extract-50.jsonl"),
    )
    assert (len(g), len(b), len(i)) == (100, 80, 50)
    assert all(x["expected"]["answer"].lstrip("-").isdigit() for x in g)
    labels = b[0]["expected"]["labels"]
    assert len(labels) == 10
    from collections import Counter

    assert set(Counter(x["expected"]["label"] for x in b).values()) == {8}
    assert all(x["input"]["labels"] == labels for x in b)
    assert set(i[0]["expected"]["fields"]) == {
        "invoice_number",
        "invoice_date",
        "seller_gstin",
        "buyer_gstin",
        "taxable_value",
        "total_tax",
        "grand_total",
    }


def test_prompts_yaml_has_six_prompts_with_existing_variables():
    prompts = yaml.safe_load((DATA_DIR / "prompts.yaml").read_text(encoding="utf-8"))["prompts"]
    assert len(prompts) == 6
    first = {
        "gsm8k-100": load("gsm8k-100.jsonl")[0],
        "banking77-10x8": load("banking77-10x8.jsonl")[0],
        "gst-invoice-extract-50": load("gst-invoice-extract-50.jsonl")[0],
    }
    from evalstudio.templating import build_messages

    for p in prompts:
        msgs = build_messages(p["system"], p["template"], first[p["dataset_id"]]["input"])
        assert "{{" not in msgs[-1]["content"]


def test_invoice_generator_is_deterministic_and_gstins_valid():
    rows = load("gst-invoice-extract-50.jsonl")
    for r in rows:
        f = r["expected"]["fields"]
        for key in ("seller_gstin", "buyer_gstin"):
            g = f[key]
            assert len(g) == 15 and g[:2] in inv.STATES and g[13] == "Z"
            assert inv.gstin_check_digit(g[:14]) == g[14]
            assert g in r["input"]["document"]
        assert f["invoice_number"] in r["input"]["document"]
        assert abs(f["taxable_value"] + f["total_tax"] - f["grand_total"]) < 0.51
    import random

    again = [inv.build_one(random.Random(inv.SEED), 0)]
    assert again[0]["input"] == rows[0]["input"]


def test_invoice_variety():
    rows = load("gst-invoice-extract-50.jsonl")
    docs = "\n".join(r["input"]["document"] for r in rows)
    assert "IGST" in docs and "CGST" in docs and "SGST" in docs
    assert {r["meta"]["layout"] for r in rows} == {0, 1, 2, 3}
    assert any(r["meta"]["ocr_noise"] > 0 for r in rows)


@pytest.mark.parametrize(
    "val,want",
    [
        ("1234567.5", "12,34,567.50"),
        ("999", "999.00"),
        ("1000", "1,000.00"),
        ("123456", "1,23,456.00"),
        ("12345678.9", "1,23,45,678.90"),
        ("0", "0.00"),
    ],
)
def test_indian_grouping(val, want):
    from decimal import Decimal

    assert inv.indian(Decimal(val)) == want


def test_gstin_check_digit_known_value():
    # published sample GSTIN 27AAPFU0939F1ZV is valid
    assert inv.gstin_check_digit("27AAPFU0939F1Z") == "V"


def test_seed_is_idempotent(tmp_path):
    s = make_settings(tmp_path)
    eng = make_engine(s.database_url)
    init_db(eng)
    with make_session_factory(eng)() as sess:
        first = seed(sess)
        second = seed(sess)
        assert first["items_loaded"] == 230 and second["items_loaded"] == 0
        assert sess.query(Dataset).count() == 3 and sess.query(Prompt).count() == 6
        assert sess.query(DatasetItem).count() == 230
    eng.dispose()


def test_settings_default_database_is_backend_sqlite(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    s = Settings(_env_file=None)
    assert s.database_url.startswith("sqlite:///") and s.database_url.endswith(
        "backend/evalstudio.db"
    )
