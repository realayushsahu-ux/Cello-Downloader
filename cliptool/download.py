"""Reel / Short / video downloader (yt-dlp from the farm's .venv).

Works with Instagram reels, YouTube Shorts + videos, Facebook, X/Twitter, TikTok, Twitch/Kick clips and
anything else yt-dlp knows. Every link of one batch lands in ONE folder: Downloads\\<folder name>\\.
A link that fails does not stop the others; failed links are listed in _failed_links.txt in that folder.
Next to every video: "<same name> - caption.txt" = the post's original caption / description (when it has one).
Pasting the same links into the same folder again skips the ones already there (_downloaded.txt).
"""

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from cliptool import engine
from cliptool.common import safe_name, unique_dir

LOGIN = re.compile(r"(login|log in|sign in|rate-limit|cookies|not available|private|age)", re.I)
QUALITY = {"best": None, "4k": 2160, "1440": 1440, "1080": 1080, "720": 720, "480": 480}


def _ytdlp() -> str:
    farm_py = engine.farm_dir() / ".venv" / "Scripts" / "yt-dlp.exe"
    for c in (farm_py, Path(sys.executable).with_name("yt-dlp.exe")):
        if c.exists():
            return str(c)
    found = shutil.which("yt-dlp")
    if not found:
        raise RuntimeError("yt-dlp not found (the farm's .venv is missing?)")
    return found


def _env(name):
    engine.settings()                      # loads the farm's .env (cookies settings live there)
    from config.settings import env
    return env(name)


def _cookie_args() -> list:
    if _env("YTDLP_COOKIES_FILE"):
        return ["--cookies", _env("YTDLP_COOKIES_FILE")]
    if _env("YTDLP_COOKIES_FROM_BROWSER"):
        return ["--cookies-from-browser", _env("YTDLP_COOKIES_FROM_BROWSER")]
    return []


def _fmt(quality) -> str:
    h = QUALITY.get(str(quality or "best").strip().lower().rstrip("p"), None)
    if not h:
        return "bv*[ext=mp4]+ba[ext=m4a]/bv*+ba/b"
    return f"bv*[height<={h}][ext=mp4]+ba[ext=m4a]/bv*[height<={h}]+ba/b[height<={h}]/b"


def download_one(url: str, folder: Path, quality="best") -> tuple[bool, str]:
    """(ok, file name or error). Tries without cookies first, then with browser cookies if set."""
    name = "%(uploader,channel,creator|video).40B - %(title,description|clip).70B [%(id)s]"
    out = str(folder / f"{name}.%(ext)s")
    base = [_ytdlp(), "--no-warnings", "--no-playlist", "--windows-filenames", "--no-mtime",
            "-f", _fmt(quality), "--merge-output-format", "mp4", "-o", out,
            "--write-description", "-o", f"description:{folder / name}",   # the reel's own caption
            "--print", "after_move:filepath", "--retries", "5", "--fragment-retries", "5",
            "--download-archive", str(folder / "_downloaded.txt")]       # same link again → skipped
    if str(quality).lower() in ("audio", "mp3"):            # only the sound (trending audio for your own reels)
        i = base.index("-f")
        base[i:i + 4] = ["-f", "ba/b", "-x", "--audio-format", "mp3"]
    if "youtu" in url and not shutil.which("deno"):
        base += ["--js-runtimes", "node"]
    tries = [[]] + ([_cookie_args()] if _cookie_args() else [])
    err = ""
    for extra in tries:
        p = subprocess.run([*base, *extra, url], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=1800)
        if p.returncode == 0:
            for d in folder.glob("*.description"):                       # yt-dlp's name → "<video> - caption.txt"
                d.replace(d.with_name(d.stem + " - caption.txt"))
            files = [ln.strip() for ln in p.stdout.splitlines() if ln.strip()]
            return True, Path(files[-1]).name if files else "pehle se is folder me hai (skip)"
        err = (p.stderr or p.stdout or "yt-dlp failed").strip().splitlines()[-1]
        if not LOGIN.search(err):
            break
    if LOGIN.search(err) and not _cookie_args():
        err += "  →  (Instagram login chahiye: .env me YTDLP_COOKIES_FROM_BROWSER=firefox likho)"
    return False, err[:300]


def download_batch(links: list[str], folder_name: str = "", quality="best", say=print) -> dict:
    """All links → one folder. Returns {folder, ok: [(url, file)], failed: [(url, error)]}."""
    name = safe_name(folder_name, 60) if folder_name else f"Reels {time.strftime('%Y-%m-%d %H-%M')}"
    folder = unique_dir(engine.DOWNLOADS_OUT, name) if not folder_name else engine.DOWNLOADS_OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    ok, failed = [], []
    for i, url in enumerate(links, 1):
        say(f"[{i}/{len(links)}] downloading {url}")
        try:
            good, what = download_one(url, folder, quality)
        except subprocess.TimeoutExpired:
            good, what = False, "took longer than 30 min"
        except Exception as exc:  # noqa: BLE001 - one bad link must not stop the batch
            good, what = False, str(exc)[:300]
        (ok if good else failed).append((url, what))
        say(f"        {'OK  ' + what if good else 'FAILED  ' + what}")
    (folder / "_failed_links.txt").unlink(missing_ok=True)       # an old list from an earlier try
    if failed:
        (folder / "_failed_links.txt").write_text(
            "\n".join(f"{u}\n    {e}" for u, e in failed) + "\n", encoding="utf-8")
    return {"folder": folder, "ok": ok, "failed": failed}
