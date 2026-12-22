"""Read the latest non-secret snapshot written by Catalog Setup."""
import json
import os
from pathlib import Path
import re
import time

MAX_BYTES = 1024 * 1024
REVISION = re.compile(r"[a-f0-9]{32}")
FAILURES = {"INVALID_EXPORT", "SAVE_FAILED"}


def folder():
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "Limdex" / "Catalog" if local else None


def read(name):
    base = folder()
    if base is None:
        return None
    try:
        with (base / name).open("rb") as stream:
            raw = stream.read(MAX_BYTES + 1)
        if len(raw) <= MAX_BYTES:
            obj = json.loads(raw)
            return obj if isinstance(obj, dict) else None
    except (OSError, ValueError, RecursionError):
        pass
    return None


def latest():
    data = read("export.json") or {}
    revision = data.get("revision")
    saved_at = data.get("saved_at")
    raw = data.get("ids")
    snapshot = None
    if (isinstance(revision, str) and REVISION.fullmatch(revision)
            and type(saved_at) is int and 0 < saved_at <= 253402300799
            and isinstance(raw, list) and 0 < len(raw) <= 50000):
        valid = [value for value in raw if type(value) is int and 0 < value < 2**53]
        snapshot = {"revision": revision, "saved_at": saved_at,
                    "ids": list(dict.fromkeys(valid)), "invalid": len(raw) - len(valid)}
    failure = read("attempt.json") or {}
    code = failure.get("code")
    # A completed export supersedes any earlier failure.
    if (not isinstance(code, str) or code not in FAILURES
            or failure.get("revision") != (snapshot and snapshot["revision"])):
        code = None
    signal = read("connection.json") or {}
    checked_at = signal.get("checked_at")
    recent = type(checked_at) is int and 0 <= time.time() - checked_at <= 600
    return {"snapshot": snapshot, "error": code, "connection": (
        "ready" if recent and signal.get("protocol") == 1 else
        "detected" if recent else "waiting")}
