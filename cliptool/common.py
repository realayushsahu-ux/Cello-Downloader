"""Small helpers shared by the tools: link parsing, hashtags, file names, the one-at-a-time lock."""

import msvcrt
import os
import re
import time
from pathlib import Path

from cliptool.engine import WORK

URL = re.compile(r"https?://[^\s,;\"'<>]+", re.I)


def find_links(text: str) -> list[str]:
    """Every http(s) link in a block of text (one per line, or many in one cell), in order, no repeats."""
    out = []
    for u in URL.findall(text or ""):
        u = u.rstrip(").]")
        if u not in out:
            out.append(u)
    return out


def hashtags(*groups) -> list[str]:
    """'#gta6 gta6clips, #GTA6' + ... -> ['#gta6', '#gta6clips'] (adds #, keeps the first spelling, no repeats)."""
    out, seen = [], set()
    for g in groups:
        if not g:
            continue
        items = g if isinstance(g, (list, tuple)) else re.split(r"[\s,;]+", str(g))
        for t in items:
            t = str(t).strip().strip(".")
            if not t or t == "#":
                continue
            t = "#" + t.lstrip("#")
            if t.lower() not in seen:
                seen.add(t.lower())
                out.append(t)
    return out


def yes(value, default=True) -> bool:
    v = str(value or "").strip().lower()
    if not v:
        return default
    return v in ("yes", "y", "haan", "ha", "han", "true", "1", "on", "chahiye", "chiye", "voiceover")


def safe_name(text: str, n=60) -> str:
    """Windows-safe folder/file name."""
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f#]+', " ", str(text or "")).strip()
    t = re.sub(r"\s+", " ", t)[:n].strip(" .")
    return t or "video"


def unique_dir(parent: Path, name: str) -> Path:
    d, i = parent / name, 2
    while d.exists() and any(d.iterdir()):
        d, i = parent / f"{name} ({i})", i + 1
    d.mkdir(parents=True, exist_ok=True)
    return d


def stamp() -> str:
    return time.strftime("%Y-%m-%d %H:%M")


class Lock:
    """Only one worker window at a time. The lock frees itself if the window is closed or crashes."""

    def __init__(self, name="worker"):
        self.path = WORK / f"{name}.lock"
        self.fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+")
        try:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            fh.close()
            return False
        self.fh = fh
        return True

    def busy(self) -> bool:
        if self.acquire():
            self.release()
            return False
        return True

    def release(self):
        if self.fh:
            try:
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            self.fh.close()
            self.fh = None


def open_folder(path):
    try:
        os.startfile(str(path))          # noqa: S606 - opens Explorer on Windows
    except OSError:
        pass
