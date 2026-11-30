"""Settings persistence / Ayarların saklanması."""
from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {
    "folder": "",
    "history": [],           # recent LoRA folders (dropdown in the path field)
    "cutoff": None,          # ISO date string, None -> today minus 30 days
    "basis": "newest",       # newest | created | modified
    "recursive": True,
    "exceptions": [],
    "confirm": True,
    "lang": "tr",            # tr | en
    "theme": "dark",         # dark | light
    "page": 0,               # 0 = by date, 1 = manual
}


def config_dir() -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "LoraCutoff"


def config_path() -> Path:
    return config_dir() / "config.json"


def load() -> dict:
    cfg = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULTS.items()}
    try:
        data = json.loads(config_path().read_text(encoding="utf-8"))
        if isinstance(data, dict):
            cfg.update({k: v for k, v in data.items() if k in DEFAULTS})
    except (OSError, ValueError):
        pass
    for key in ("exceptions", "history"):
        if not isinstance(cfg[key], list):
            cfg[key] = []
    if cfg["page"] not in (0, 1):
        cfg["page"] = 0
    return cfg


def save(cfg: dict) -> None:
    try:
        config_dir().mkdir(parents=True, exist_ok=True)
        config_path().write_text(
            json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8"
        )
    except OSError:
        pass
