#!/usr/bin/env python3
"""Leaf: locate the AIX project that a command acts on."""
import os
from pathlib import Path


def same_folder(a: Path, b: Path) -> bool:
    """One folder under two names is one folder: a short 8.3 name, another drive letter, a junction or a link (Windows)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return Path(a).resolve() == Path(b).resolve()


def find_project(start: Path):
    """Nearest folder at or above `start` holding .aix/config.yaml: that is the project aix operates on."""
    for d in [start, *start.parents]:
        if (d / ".aix" / "config.yaml").exists() or (d / "framework.yaml").exists():  # 2.0 marker, or a 1.x project to migrate
            return d
    return None
