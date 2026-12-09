from __future__ import annotations

import json
import re

_VAR = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")


def render(template: str, variables: dict) -> str:
    def sub(m: re.Match) -> str:
        name = m.group(1)
        if name not in variables:
            raise KeyError(f"template variable {name!r} missing from item input")
        v = variables[name]
        if isinstance(v, list):
            return ", ".join(str(x) for x in v)
        if isinstance(v, dict):
            return json.dumps(v, ensure_ascii=False)
        return str(v)

    return _VAR.sub(sub, template)


def build_messages(system: str, template: str, variables: dict) -> list[dict]:
    msgs: list[dict] = []
    if system.strip():
        msgs.append({"role": "system", "content": render(system, variables)})
    msgs.append({"role": "user", "content": render(template, variables)})
    return msgs
