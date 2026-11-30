"""Core logic (no Qt, fully testable) / Çekirdek mantık (Qt'siz, test edilebilir).

A LoRA is "disabled" by appending ``.disabled`` to its file name
(``foo.safetensors`` -> ``foo.safetensors.disabled``). A1111 / reForge / Forge
only list files ending in .safetensors / .pt / .ckpt, so the renamed file simply
disappears from the LoRA list until it is renamed back.
"""
from __future__ import annotations

import fnmatch
import ntpath
import os
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Callable, Iterable, List, Optional, Tuple

MODEL_EXTS = (".safetensors", ".pt", ".ckpt")
DISABLED_SUFFIX = ".disabled"
DISABLED_EXTS = tuple(e + DISABLED_SUFFIX for e in MODEL_EXTS)

BASIS_NEWEST = "newest"      # max(created, modified)
BASIS_CREATED = "created"
BASIS_MODIFIED = "modified"
BASES = (BASIS_NEWEST, BASIS_CREATED, BASIS_MODIFIED)

Progress = Optional[Callable[[int], None]]
Cancel = Optional[Callable[[], bool]]


def _fs(path: str, _nt=None) -> str:
    """Windows: return an extended-length path (\\\\?\\...) so files whose full
    path exceeds 260 characters can still be stat'ed and renamed. Adding
    ``.disabled`` can push a long path over that limit. No-op elsewhere."""
    nt = (os.name == "nt") if _nt is None else _nt
    if not nt:
        return path
    p = ntpath.abspath(path)
    if p.startswith("\\\\?\\"):
        return p
    if p.startswith("\\\\"):
        return "\\\\?\\UNC\\" + p[2:]
    return "\\\\?\\" + p


@dataclass
class Item:
    path: str
    rel: str
    timestamp: float
    size: int


@dataclass
class ScanResult:
    to_disable: List[Item] = field(default_factory=list)
    kept_new: int = 0
    excepted: int = 0
    already_disabled: int = 0
    total: int = 0


@dataclass
class ApplyResult:
    done: int = 0
    failed: List[Tuple[str, str]] = field(default_factory=list)
    # (original relative path, new file name) when the wanted name was already taken
    renamed: List[Tuple[str, str]] = field(default_factory=list)


def _free_name(path: str) -> str:
    """``path`` if the name is free, otherwise the same name with `` (2)``, `` (3)``…
    inserted before the model extension, so a re-downloaded LoRA and its older
    ``.disabled`` copy can both be kept (``foo (2).safetensors.disabled``)."""
    if not os.path.exists(_fs(path)):
        return path
    folder, name = os.path.split(path)
    suffix = ""
    if name.lower().endswith(DISABLED_SUFFIX):
        suffix, name = name[-len(DISABLED_SUFFIX):], name[: -len(DISABLED_SUFFIX)]
    stem, ext = os.path.splitext(name)
    n = 2
    while True:
        candidate = os.path.join(folder, f"{stem} ({n}){ext}{suffix}")
        if not os.path.exists(_fs(candidate)):
            return candidate
        n += 1


# --------------------------------------------------------------------------- time

def cutoff_from_date(d: date) -> float:
    """Local midnight at the start of ``d``. Files older than this are 'old'."""
    return datetime.combine(d, time.min).timestamp()


def file_timestamp(st: os.stat_result, basis: str = BASIS_NEWEST) -> float:
    modified = st.st_mtime
    created = getattr(st, "st_birthtime", None)  # Windows 3.12+, macOS
    if created is None:
        created = st.st_ctime                    # Windows <3.12 = creation time
    if basis == BASIS_MODIFIED:
        return modified
    if basis == BASIS_CREATED:
        return created
    return max(modified, created)


# ----------------------------------------------------------------------- exceptions

def _norm(s: str) -> str:
    return s.replace("\\", "/").strip().strip("/").lower()


def normalize_exceptions(patterns: Iterable[str]) -> List[str]:
    return [p for p in (_norm(x) for x in patterns) if p]


def _candidates(rel: str) -> set:
    rel_n = _norm(rel)
    parts = rel_n.split("/")
    base = parts[-1]
    stem = base
    for ext in MODEL_EXTS:
        if base.endswith(ext):
            stem = base[: -len(ext)]
            break
    folders = parts[:-1]
    ancestors = ["/".join(parts[: i + 1]) for i in range(len(folders))]
    return {rel_n, base, stem, *folders, *ancestors}


def is_excepted(rel: str, patterns: List[str]) -> bool:
    """``patterns`` must come from :func:`normalize_exceptions`.

    A pattern matches the file name, the name without extension, the relative
    path, or any parent folder (name or path). Literal match or fnmatch glob.
    """
    if not patterns:
        return False
    cands = _candidates(rel)
    for pat in patterns:
        for c in cands:
            if c == pat or fnmatch.fnmatchcase(c, pat):
                return True
    return False


# --------------------------------------------------------------------------- scan

def scan(
    root: str,
    cutoff_ts: float,
    basis: str = BASIS_NEWEST,
    recursive: bool = True,
    exceptions: Iterable[str] = (),
    progress: Progress = None,
    cancel: Cancel = None,
) -> ScanResult:
    if not os.path.isdir(root):
        raise NotADirectoryError(root)
    pats = normalize_exceptions(exceptions)
    res = ScanResult()
    base = _fs(root)
    for dirpath, dirnames, filenames in os.walk(base):
        if not recursive:
            dirnames[:] = []
        for name in filenames:
            low = name.lower()
            if low.endswith(DISABLED_EXTS):
                res.already_disabled += 1
                continue
            if not low.endswith(MODEL_EXTS):
                continue
            res.total += 1
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, base)
            if is_excepted(rel, pats):
                res.excepted += 1
                continue
            try:
                st = os.stat(full)
            except OSError:
                continue
            ts = file_timestamp(st, basis)
            if ts < cutoff_ts:
                res.to_disable.append(Item(full, rel, ts, st.st_size))
            else:
                res.kept_new += 1
        if progress:
            progress(res.total)
        if cancel and cancel():
            break
    res.to_disable.sort(key=lambda i: i.timestamp)
    return res


# ------------------------------------------------------------------------- actions

def disable(items: List[Item], progress: Progress = None, cancel: Cancel = None) -> ApplyResult:
    res = ApplyResult()
    n = len(items)
    for i, it in enumerate(items, 1):
        if cancel and cancel():
            break
        wanted = it.path + DISABLED_SUFFIX
        target = _free_name(wanted)
        try:
            os.rename(_fs(it.path), _fs(target))
            res.done += 1
            if target != wanted:
                res.renamed.append((it.rel, os.path.basename(target)))
        except OSError as e:
            res.failed.append((it.rel, str(e)))
        if progress and (i % 25 == 0 or i == n):
            progress(res.done)
    return res


MODE_DISABLE = "disable"
MODE_ENABLE = "enable"


def _wanted(name: str, mode: str) -> bool:
    low = name.lower()
    return low.endswith(DISABLED_EXTS if mode == MODE_ENABLE else MODEL_EXTS)


def collect(paths: Iterable[str], mode: str, cancel: Cancel = None) -> List[Item]:
    """Manual selection: expand files/folders (folders always recursive) into
    the LoRA files that ``mode`` would act on. Date and exceptions are ignored,
    the person picked these explicitly."""
    items: List[Item] = []
    seen = set()

    def push(full: str, rel: str):
        full = _fs(full)
        key = os.path.normcase(os.path.abspath(full))
        if key in seen:
            return
        seen.add(key)
        try:
            st = os.stat(full)
        except OSError:
            return
        items.append(Item(full, rel, file_timestamp(st), st.st_size))

    for p in paths:
        if os.path.isdir(p):
            top = os.path.basename(os.path.normpath(p)) or p
            base = _fs(p)
            for dirpath, _dirs, files in os.walk(base):
                for name in files:
                    if _wanted(name, mode):
                        full = os.path.join(dirpath, name)
                        push(full, os.path.join(top, os.path.relpath(full, base)))
                if cancel and cancel():
                    return items
        elif os.path.isfile(p) and _wanted(os.path.basename(p), mode):
            push(p, os.path.basename(p))
    items.sort(key=lambda i: i.rel.lower())
    return items


def enable(items: List[Item], progress: Progress = None, cancel: Cancel = None) -> ApplyResult:
    res = ApplyResult()
    n = len(items)
    for i, it in enumerate(items, 1):
        if cancel and cancel():
            break
        wanted = it.path[: -len(DISABLED_SUFFIX)]
        target = _free_name(wanted)
        try:
            os.rename(_fs(it.path), _fs(target))
            res.done += 1
            if target != wanted:
                res.renamed.append((it.rel, os.path.basename(target)))
        except OSError as e:
            res.failed.append((it.rel, str(e)))
        if progress and (i % 25 == 0 or i == n):
            progress(res.done)
    return res


def enable_all(
    root: str,
    recursive: bool = True,
    progress: Progress = None,
    cancel: Cancel = None,
) -> ApplyResult:
    if not os.path.isdir(root):
        raise NotADirectoryError(root)
    res = ApplyResult()
    seen = 0
    base = _fs(root)
    for dirpath, dirnames, filenames in os.walk(base):
        if not recursive:
            dirnames[:] = []
        for name in filenames:
            if not name.lower().endswith(DISABLED_EXTS):
                continue
            if cancel and cancel():
                return res
            full = os.path.join(dirpath, name)
            wanted = full[: -len(DISABLED_SUFFIX)]
            target = _free_name(wanted)
            seen += 1
            try:
                os.rename(_fs(full), _fs(target))
                res.done += 1
                if target != wanted:
                    res.renamed.append((os.path.relpath(full, base), os.path.basename(target)))
            except OSError as e:
                res.failed.append((os.path.relpath(full, base), str(e)))
            if progress and seen % 25 == 0:
                progress(res.done)
    if progress:
        progress(res.done)
    return res
