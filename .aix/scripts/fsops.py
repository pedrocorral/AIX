"""Leaf: file operations that behave alike on every system. On Windows a file another program holds (an antivirus, the
search indexer, an editor) refuses a change for a moment, and a link to a folder is removed as a folder."""
import os, time
from pathlib import Path

RETRIES = 6 if os.name == "nt" else 1   # about 3 s in all on Windows; once elsewhere


def patiently(action, *args):
    """Run one file operation; on Windows retry a refused one, then let the error through."""
    for attempt in range(RETRIES):
        try:
            return action(*args)
        except PermissionError:
            if attempt == RETRIES - 1:
                raise
            time.sleep(0.1 * 2 ** attempt)


def remove_link(p: Path):
    """Remove a link, to a file or to a folder, whether or not it leads anywhere (Windows refuses unlink on a folder link)."""
    if os.name != "nt":
        return patiently(os.unlink, p)
    try:
        return patiently(os.rmdir, p)
    except NotADirectoryError:
        return patiently(os.unlink, p)
