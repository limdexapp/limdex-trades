"""Windows per-user storage shared by the two apps and the native host.

One DPAPI envelope inside each JSON file keeps settings and secrets in the
same atomic transaction. Only an unlocked, in-memory copy reaches services.
"""
import base64
from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
import threading
import time

from core.discord_vault import VaultError, _dpapi


FIELDS = {
    "credentials": ("roblox_cookie", "opt_secret", "roblox_cloud_api_key"),
    "rolimons": ("roli_data", "roli_verification"),
    "discord": ("webhook_url", "bot_token"),
    "poster": ("roblox_cookie", "roli_verification", "routility_manual_session", "webhook_url"),
    "trade_alerts": ("webhook_url",),
    "adurite": ("cookies", "webhook_url"),
    "discord_sender": ("token",),
    "app": ("webhook_url", "bot_token"),
}
MASK = "\u2022" * 8
_ENVELOPE = "_limdex_dpapi"
_local = threading.local()


class ProtectionError(ValueError):
    """Do not expose failed input values in exceptions."""


@contextmanager
def edit(path):
    """Hold one reentrant cross-process lock through read, merge and replace."""
    if os.name != "nt":
        raise ProtectionError("Protected settings require Windows.")
    import msvcrt
    key = os.path.normcase(os.path.abspath(path))
    held = getattr(_local, "held", None)
    if held is None:
        held = _local.held = set()
    if key in held:
        yield
        return
    with open(key + ".lock", "a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        held.add(key)
        try:
            yield
        finally:
            held.remove(key)
            # Closing this handle releases the lock even on exceptions.


def validate_replacements(body):
    """Reject partial edits of a mask, including mixed cookie dictionaries."""
    for section, keys in FIELDS.items():
        patch = body.get(section)
        if not isinstance(patch, dict):
            continue
        for key in keys:
            value = patch.get(key)
            if value is None or value == "":
                continue
            if key == "cookies":
                if not isinstance(value, dict):
                    raise ValueError("Enter cookies as a JSON object.")
                values = list(value.values())
            else:
                values = [value]
            if any(not isinstance(v, str) for v in values):
                raise ValueError("Expected credential text.")
            if any("\u2022" in v for v in values) and not all(
                    v and set(v.strip()) == {"\u2022"} for v in values):
                raise ValueError("Replace the entire masked credential.")


def clear_requested(data, body):
    """Only an explicit list of known secret paths requests deletion."""
    requested = body.get("clear_secrets", [])
    if not isinstance(requested, list):
        raise ValueError("Invalid credential selection.")
    targets = []
    for path in requested:
        if not isinstance(path, str):
            raise ValueError("Invalid credential selection.")
        section, _, key = path.partition(".")
        if key not in FIELDS.get(section, ()) or section not in data:
            raise ValueError("Invalid credential selection.")
        targets.append((section, key))
    for section, key in targets:
        data[section][key] = {} if key == "cookies" else ""
    return bool(targets)


def _split(data, session):
    if not isinstance(data, dict) or _ENVELOPE in data:
        raise ProtectionError("Invalid settings document.")
    if session:
        return {}, data
    plain = data.copy()
    secrets = {}
    for section, keys in FIELDS.items():
        values = data.get(section)
        if not isinstance(values, dict):
            continue
        if section in ("credentials", "rolimons"):
            keys = values.keys()
        if section == "discord_sender" and isinstance(values.get("profiles"), list):
            if any(isinstance(p, dict) and p.get("token") for p in values["profiles"]):
                keys = (*keys, "profiles")
        for key in keys:
            if values.get(key):
                if section not in secrets:
                    plain[section] = values.copy()
                    secrets[section] = {}
                secrets[section][key] = plain[section].pop(key)
    return plain, secrets


def _unseal(value, session):
    try:
        raw = base64.b64decode(value, validate=True)
        kind, version, secrets = json.loads(_dpapi(raw, decrypt=True))
        if (version != 1 or kind != ("session" if session else "settings")
                or not isinstance(secrets, dict)):
            raise ValueError
        if not session:
            for section, fields in secrets.items():
                if section not in FIELDS or not isinstance(fields, dict):
                    raise ValueError
                if section in ("credentials", "rolimons"):
                    continue
                allowed = set(FIELDS[section])
                if section == "discord_sender":
                    allowed.add("profiles")
                if not fields.keys() <= allowed:
                    raise ValueError
        return secrets
    except (VaultError, ValueError, TypeError, OSError, RecursionError):
        raise ProtectionError("Protected settings cannot be read. Use the original Windows account.") from None


def _seal(secrets, session):
    payload = json.dumps(["session" if session else "settings", 1, secrets]).encode()
    try:
        value = base64.b64encode(_dpapi(payload)).decode("ascii")
    except (VaultError, OSError):
        raise ProtectionError("Windows could not protect these settings.") from None
    if _unseal(value, session) != secrets:
        raise ProtectionError("Protected settings did not verify.")
    return value


def read(path, *, session=False, migrate=False, validate=None):
    """Call under edit() when migrating. Never repair an unreadable envelope."""
    with open(path, encoding="utf-8") as source:
        data = json.load(source)
    if not isinstance(data, dict):
        raise ProtectionError("Invalid settings document.")
    if _ENVELOPE in data:
        secrets = _unseal(data.pop(_ENVELOPE), session)
        if session:
            if data:
                raise ProtectionError("Invalid session document.")
            return secrets
        # A legacy writer may have added newly synced values. Preserve those
        # and re-protect them on the next application read.
        _, legacy = _split(data, False)
        for section, fields in secrets.items():
            values = data.setdefault(section, {})
            if not isinstance(values, dict):
                raise ProtectionError("Invalid settings section.")
            for key, value in fields.items():
                if not values.get(key):
                    values[key] = value
    else:
        _, legacy = _split(data, session)
    if migrate and legacy:
        if validate:
            validate(data)
        write(path, data, session=session)
    return data


def import_file(source, target):
    """Avoid copying a legacy plaintext settings file into the staging area."""
    import shutil
    name = source.name.lower()
    if (name.startswith(("config.json.", "routility-session.json."))
            and name.endswith((".tmp", ".lock"))):
        return
    session = name == "routility-session.json"
    if name in ("config.json", "routility-session.json"):
        data = read(source, session=session)
        if _split(data, session)[1]:
            write(target, data, session=session)
            return
    shutil.copy2(source, target)


def write(path, data, *, session=False):
    """Verify protection before even creating the temporary file."""
    plain, secrets = _split(data, session)
    if secrets:
        plain[_ENVELOPE] = _seal(secrets, session)
    payload = json.dumps(plain, indent=2).encode("utf-8")
    with edit(path):
        # A stale save or reset must not destroy another user's envelope.
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as source:
                previous = json.load(source)
            if isinstance(previous, dict) and _ENVELOPE in previous:
                _unseal(previous[_ENVELOPE], session)
        atomic_replace(path, payload)


def atomic_replace(path, payload):
    """Replace prepared bytes. The caller owns validation and the file lock."""
    temp = tempfile.NamedTemporaryFile(dir=Path(path).parent, delete=False, suffix=".tmp")
    try:
        with temp:
            temp.write(payload)
            temp.flush()
            os.fsync(temp.fileno())
        for attempt in range(5):
            try:
                os.replace(temp.name, path)
                break
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(0.1)
    finally:
        Path(temp.name).unlink(missing_ok=True)
