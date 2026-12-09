"""Timestamped copies of a published file.

The file a build copies stays at its usual path. The previous bytes, and the
new bytes, are also written under history/ so a later build can still see
what was replaced.
"""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path

from gateway.authz_data import write_text

_VERSION = re.compile(r"-v(\d+)(?:-previous)?(?:-\d+)?\.")


def history_root() -> Path:
    override = os.environ.get("HISTORY_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[1] / "history"


def archive(kind: str, item: str, previous: str | None, current: str, suffix: str) -> list[str]:
    """Write the new text, and the previous text when it is not already kept.

    Returns paths relative to the history directory. An unchanged file returns
    an empty list and writes nothing.
    """
    if previous == current:
        return []
    directory = history_root() / kind / item
    moment = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    written: list[Path] = []
    if previous and not _stored(directory, previous):
        label = _label(previous, directory)
        written.append(_write(directory, moment, label, suffix, previous, retired=True))
    label = _label(current, directory)
    written.append(_write(directory, moment, label, suffix, current, retired=False))
    root = history_root()
    return [str(path.relative_to(root)) for path in written]


def _label(text: str, directory: Path) -> str:
    for line in text.splitlines():
        if line.startswith("version:"):
            value = line.split(":", 1)[1].strip()
            if value.isdigit():
                return value
    return str(_next_seq(directory))


def _next_seq(directory: Path) -> int:
    highest = 0
    if directory.exists():
        for path in directory.iterdir():
            match = _VERSION.search(path.name)
            if match:
                highest = max(highest, int(match.group(1)))
    return highest + 1


def _stored(directory: Path, text: str) -> bool:
    if not directory.exists():
        return False
    for path in directory.iterdir():
        if path.is_file() and path.suffix != "" and path.read_text() == text:
            return True
    return False


def _write(directory: Path, moment: str, label: str, suffix: str, text: str, retired: bool) -> Path:
    stem = f"{moment}-v{label}"
    if retired:
        stem += "-previous"
    path = directory / f"{stem}{suffix}"
    extra = 2
    while path.exists():
        path = directory / f"{stem}-{extra}{suffix}"
        extra += 1
    if not text.endswith("\n"):
        text += "\n"
    write_text(path, text)
    return path
