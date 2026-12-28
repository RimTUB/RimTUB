"""Module-local configuration storage."""

import json
from pathlib import Path

from .providers import PROVIDERS


def read_config(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {"active": "ollama", "providers": {}}
    if not isinstance(data, dict):
        return {"active": "ollama", "providers": {}}
    data.setdefault("active", "ollama")
    if data["active"] not in PROVIDERS:
        data["active"] = "ollama"
    data.setdefault("providers", {})
    return data


def write_config(path: Path, config):
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
