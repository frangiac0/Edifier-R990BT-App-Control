"""Settings shared by the app and the diagnostic tool."""

from __future__ import annotations

import json
import os
from pathlib import Path


def config_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "edifier-r990bt-control" / "config.json"


def load_config() -> dict:
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_config(data: dict) -> None:
    path = config_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def saved_address() -> str | None:
    return load_config().get("address")


def remember_address(address: str) -> None:
    data = load_config()
    if data.get("address") != address:
        data["address"] = address
        save_config(data)


def forget_address() -> None:
    data = load_config()
    if data.pop("address", None) is not None:
        save_config(data)


def get(key: str, default=None):
    return load_config().get(key, default)


def set_values(**values) -> None:
    data = load_config()
    data.update(values)
    save_config(data)


# --- Custom EQ profiles -------------------------------------------------------
# Stored in dB as {name: [6 gains]} under "eq_profiles_db". Built-in defaults are
# merged in when reading, so new app versions can add profiles without
# overwriting the user's own. Version 1.2 stored slider steps under
# "eq_profiles"; those are converted once.

def _migrate_eq(data: dict) -> bool:
    from . import r990bt

    changed = False
    legacy = data.pop("eq_profiles", None)
    if isinstance(legacy, dict):
        profiles = dict(data.get("eq_profiles_db") or {})
        for name, gains in legacy.items():
            profiles.setdefault(str(name), list(r990bt.legacy_gains_to_db(gains)))
        data["eq_profiles_db"] = profiles
        changed = True
    if "custom_gains" in data:
        data.setdefault("custom_eq_db", list(r990bt.legacy_gains_to_db(data.pop("custom_gains"))))
        changed = True
    return changed


def _load_eq() -> dict:
    data = load_config()
    if _migrate_eq(data):
        save_config(data)
    return data


def eq_profiles() -> dict:
    """All EQ profiles (dB): built-in defaults plus the user's saved ones."""
    from . import r990bt

    profiles = {name: list(gains) for name, gains in r990bt.DEFAULT_EQ_PROFILES.items()}
    saved = _load_eq().get("eq_profiles_db", {})
    if isinstance(saved, dict):
        for name, gains in saved.items():
            profiles[str(name)] = list(r990bt.clamp_gains(gains))
    return profiles


def save_eq_profile(name: str, gains) -> None:
    from . import r990bt

    data = _load_eq()
    profiles = dict(data.get("eq_profiles_db") or {})
    profiles[name] = list(r990bt.clamp_gains(gains))
    data["eq_profiles_db"] = profiles
    save_config(data)


def delete_eq_profile(name: str) -> None:
    data = _load_eq()
    profiles = data.get("eq_profiles_db")
    if isinstance(profiles, dict) and name in profiles:
        del profiles[name]
        save_config(data)


def custom_eq() -> tuple:
    """The last custom EQ curve applied, in dB."""
    from . import r990bt

    return r990bt.clamp_gains(_load_eq().get("custom_eq_db", (0,) * len(r990bt.EQ_BANDS_HZ)))


# --- Backup of the user's scenes and EQ profiles ------------------------------

BACKUP_FORMAT = "edifier-r990bt-control/backup"


def export_backup(path) -> tuple[int, int]:
    """Write scenes and saved EQ profiles to a JSON file. Returns (scenes, profiles)."""
    from . import __version__

    data = _load_eq()
    scenes = [s for s in (data.get("scenes") or []) if isinstance(s, dict)]
    profiles = dict(data.get("eq_profiles_db") or {})
    payload = {"format": BACKUP_FORMAT, "version": __version__, "scenes": scenes, "eq_profiles": profiles}
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return len(scenes), len(profiles)


def import_backup(path) -> tuple[int, int]:
    """Merge scenes and EQ profiles from a backup; same names are replaced.
    Returns (scenes, profiles) imported. Raises ValueError if the file is not a backup."""
    from . import r990bt

    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(str(exc)) from exc
    if not isinstance(payload, dict) or payload.get("format") != BACKUP_FORMAT:
        raise ValueError("not a backup made by this app")

    scenes_in = []
    for s in payload.get("scenes") or []:
        try:
            source, eq = int(s["source"]), int(s["eq"])
        except (KeyError, TypeError, ValueError):
            continue
        if source in r990bt.SOURCES and eq in r990bt.EQ_PRESETS:
            scenes_in.append({"name": str(s.get("name") or "?")[:24], "source": source, "eq": eq})
    profiles_in = {}
    for name, gains in (payload.get("eq_profiles") or {}).items():
        if isinstance(gains, (list, tuple)) and len(gains) == len(r990bt.EQ_BANDS_HZ):
            profiles_in[str(name)[:24]] = list(r990bt.clamp_gains(gains))

    data = _load_eq()
    names = {s["name"] for s in scenes_in}
    data["scenes"] = [s for s in (data.get("scenes") or []) if s.get("name") not in names] + scenes_in
    profiles = dict(data.get("eq_profiles_db") or {})
    profiles.update(profiles_in)
    data["eq_profiles_db"] = profiles
    save_config(data)
    return len(scenes_in), len(profiles_in)
