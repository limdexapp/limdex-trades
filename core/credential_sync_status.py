"""Expose only connection evidence and verified timestamps from the companion."""
from datetime import datetime
import json
from pathlib import Path
import re
import time


FRESH_SECONDS = 150
STATUS_SUFFIX = ".credential-sync-status.json"
_MAX_BYTES = 4096
_UTC_SECONDS = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def _read(config):
    try:
        path = config.with_name(config.name + STATUS_SUFFIX)
        if not config.is_file() or path.is_symlink():
            return {}
        with path.open("rb") as source:
            raw = source.read(_MAX_BYTES + 1)
        if len(raw) <= _MAX_BYTES:
            data = json.loads(raw)
            if isinstance(data, dict) and type(data.get("version")) is int and data["version"] == 1:
                return data
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def _timestamp(value, now):
    if isinstance(value, str) and _UTC_SECONDS.fullmatch(value):
        try:
            seconds = datetime.fromisoformat(value).timestamp()
            if 0 < seconds <= now:
                return int(seconds)
        except (OSError, ValueError, OverflowError):
            pass
    return None


def latest(config, *, beacon=False):
    now = time.time()
    data = _read(Path(config))
    seen = _timestamp(data.get("browser_seen_at"), now)
    checked = _timestamp(data.get("connection_checked_at"), now)
    present = seen is not None and now - seen <= FRESH_SECONDS
    ready = present and checked is not None and now - checked <= FRESH_SECONDS
    history = data.get("last_success")
    last_success = {}
    if isinstance(history, dict):
        for provider in ("roblox", "rolimons"):
            stamp = _timestamp(history.get(provider), now)
            if stamp is not None:
                last_success[provider] = stamp
    return {"connection": "ready" if ready else "detected" if present or beacon else "waiting",
            "last_success": last_success}
