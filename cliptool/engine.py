"""The clipping engine = the Clipping Farm's own code (D:\\python-clipping-automation-farm), used as a library.

What is shared with the farm (no second copy on disk):  the code, its .venv, Whisper/Kokoro models,
the asset library (SFX, LUTs), the AI keys and the Google service account in the farm's .env.

What is NOT shared (so nothing made here ever lands in the farm's posting queue):
  * database + working data  -> D:\\gta6-clip-tool\\_work\\data\\state.db
  * downloads, renders, temp -> D:\\gta6-clip-tool\\_work\\storage\\
  * logs                     -> D:\\gta6-clip-tool\\logs\\cliptool.log

boot() must run before ANY farm module is imported: it points the farm's folders at ours.
"""

import os
import sys
from pathlib import Path

HOME = Path(__file__).resolve().parent.parent
WORK = HOME / "_work"
LOGS = HOME / "logs"
CLIPS_OUT = HOME / "Clips"            # finished clips, one folder per video
DOWNLOADS_OUT = HOME / "Downloads"    # downloaded reels / videos, one folder per batch

_booted = False


def _load_env():
    from dotenv import load_dotenv
    load_dotenv(HOME / ".env")


def farm_dir() -> Path:
    return Path(os.environ.get("CLIPTOOL_FARM_DIR") or r"D:\python-clipping-automation-farm")


def boot():
    """Point the farm code at this tool's own folders, then load its settings with our overrides."""
    global _booted
    if _booted:
        return
    _load_env()
    farm = farm_dir()
    if not (farm / "core" / "pipeline.py").exists():
        raise RuntimeError(f"Clipping Farm not found at {farm}. Set CLIPTOOL_FARM_DIR in .env")
    os.environ["FARM_STORAGE_DIR"] = str(WORK / "storage")     # wins over the farm's .env (no override)
    os.environ["FARM_LOG_FILE"] = "cliptool.log"
    sys.path.insert(0, str(farm))

    import core.paths as p                                        # first farm import: patch before the rest
    p.DATA_DIR = WORK / "data"
    p.DB_FILE = p.DATA_DIR / "state.db"
    p.LOGS_DIR = LOGS
    p.INPUT = p.SYSTEM / "input"
    import core.db as db                                          # safety: never the farm's database
    if Path(db.DB_FILE).resolve() == (farm / "data" / "state.db").resolve():
        raise RuntimeError("refusing to start: would use the farm's database")
    p.ensure_dirs()
    _booted = True


def settings():
    """Farm settings.json + this tool's rules (nothing is approved, scheduled or posted)."""
    boot()
    from config.settings import settings as s
    s["posting_enabled"] = False
    s["manual_approval"] = True          # clips stay "ready": the farm's auto-approve/schedule never runs
    s["wake_pc_for_posting"] = False
    s["keep_awake"] = "never"
    # 1080p source instead of the farm's 1440p: an 8 GB PC that also runs the farm ran out of memory
    # editing a 1440p60 clip (OpenCV 'Insufficient memory', 2026-11-29). Sheet Settings can raise it.
    s["source_max_height"] = 1080
    return s
