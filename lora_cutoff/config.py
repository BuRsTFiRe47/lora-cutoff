"""Settings persistence / Ayarların saklanması.

Portable: settings live next to the exe (or next to main.py when run from
source). If that folder is not writable (e.g. installed under Program Files)
the old per-user location is used instead.

On first start the settings from the old location (%APPDATA%\\LoraCutoff on
Windows, ~/.config/LoraCutoff elsewhere) are copied next to the app and, once
the copy is verified, the old files are deleted.

Taşınabilir: ayarlar exe'nin (kaynaktan çalışınca main.py'nin) yanında durur.
Klasör yazılamazsa eski kullanıcı klasörü kullanılır. İlk açılışta eski
konumdaki ayarlar yanına kopyalanır ve doğrulanınca eskisi silinir.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from functools import lru_cache
from pathlib import Path

FILE = "config.json"
LOG_FILE = "error.log"
ENV_DIR = "LORA_CUTOFF_HOME"      # optional override (tests, power users)

MIGRATED = False                  # True when this run moved the old settings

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


def app_dir() -> Path:
    """Folder of the exe (frozen build) or of main.py (source checkout)."""
    override = os.environ.get(ENV_DIR)
    if override:
        return Path(override)
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def legacy_dir() -> Path:
    """Where earlier versions kept their settings."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "LoraCutoff"


@lru_cache(maxsize=1)
def config_dir() -> Path:
    d = app_dir()
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".lora_cutoff_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return d
    except OSError:
        return legacy_dir()


def config_path() -> Path:
    return config_dir() / FILE


def migrate_legacy() -> bool:
    """Copy the old settings next to the app, verify, then delete the old ones."""
    global MIGRATED
    new_dir, old_dir = config_dir(), legacy_dir()
    try:
        if new_dir.resolve() == old_dir.resolve():
            return False
    except OSError:
        return False
    old, new = old_dir / FILE, new_dir / FILE
    if not old.is_file() or new.exists():
        return False
    try:
        data = old.read_bytes()
        new.write_bytes(data)
        if new.read_bytes() != data:       # verify before deleting anything
            new.unlink()
            return False
        old.unlink()
    except OSError:
        return False
    MIGRATED = True
    # tidy up: bring the old error log along, drop the old folder if now empty
    try:
        old_log, new_log = old_dir / LOG_FILE, new_dir / LOG_FILE
        if old_log.is_file():
            if not new_log.exists():
                shutil.move(str(old_log), str(new_log))
            else:
                old_log.unlink()
        old_dir.rmdir()
    except OSError:
        pass
    return True


def load() -> dict:
    migrate_legacy()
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
        path = config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        pass
