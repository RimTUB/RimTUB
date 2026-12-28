"""Module-local configuration storage."""

import json
from pathlib import Path


def read_config(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return {"active": "pollinations", "providers": {}}
    if not isinstance(data, dict):
        return {"active": "pollinations", "providers": {}}
    data.setdefault("active", "pollinations")
    data.setdefault("providers", {})
    return data


def write_config(path: Path, config):
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
