# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Daniel Moldovan aka [RO]Daniel
"""Centralized per-user paths with a one-time migration from the old name."""

from pathlib import Path
import os
import shutil

APP_DIR_NAME = "audio-normalizer"
LEGACY_DIR_NAME = "lufs-normalizer"


def _merge_missing(source: Path, destination: Path) -> None:
    """Copy legacy entries that do not yet exist at the new location."""
    if not source.exists():
        return
    destination.mkdir(parents=True, exist_ok=True)
    try:
        children = list(source.iterdir())
    except OSError:
        return
    for child in children:
        target = destination / child.name
        if target.exists() or target.is_symlink():
            continue
        try:
            if child.is_dir() and not child.is_symlink():
                shutil.copytree(child, target)
            elif child.is_symlink():
                target.symlink_to(os.readlink(child))
            else:
                shutil.copy2(child, target)
        except OSError:
            # Keep the legacy copy intact; the app can still start with defaults.
            continue


def _app_dir(base: Path, *, migrate: bool = True) -> Path:
    current = base / APP_DIR_NAME
    legacy = base / LEGACY_DIR_NAME
    if migrate and legacy.exists():
        _merge_missing(legacy, current)
    return current


def app_config_dir() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))
    return _app_dir(base)


def app_cache_dir() -> Path:
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache"))
    return _app_dir(base)
