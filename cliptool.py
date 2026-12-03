"""GTA6 Clip Tool: download reels/videos and make GTA 6 clips + captions. No scheduling, no posting.

  python cliptool.py reels              window: paste reel/video links → all in one folder (Downloads\\)
  python cliptool.py clip               window: paste a long video/stream link → clips + captions (Clips\\)
  python cliptool.py download URL ...   same as reels, links on the command line
  python cliptool.py process URL        same as clip, link on the command line
  python cliptool.py sheet              do every waiting row of the Google Sheet, then close
  python cliptool.py check              (Task Scheduler, hidden) open the sheet window only if there is work
  python cliptool.py setup-sheet        make the tabs in your Google Sheet (CLIPTOOL_SHEET_ID in .env)
  python cliptool.py install            auto-check every 2 min + desktop shortcuts   (uninstall = remove)
  python cliptool.py web                celloDownloader website in the browser (closes itself when the tab is gone)
  python cliptool.py doctor             check that everything is in place
  python cliptool.py open               open the Clips and Downloads folders
"""

import argparse
import os
import sys
import time
import traceback

from cliptool import engine


def _close(seconds=15, wait_key=False):
    if wait_key:
        try:
            input("\nEnter dabao window band karne ke liye...")
        except EOFError:
            pass
        return
    print(f"\nWindow {seconds} sec me khud band ho jayegi.")
    time.sleep(seconds)


def _ask_links(prompt) -> list:
    from cliptool.common import find_links
    print(prompt)
    print("(har link nayi line me paste karo; khatam hone par KHALI Enter dabao)\n")
    text = []
    while True:
        try:
            line = input("> ")
        except EOFError:
            break
        if not line.strip():
            if text:
                break
            continue
        text.append(line)
    return find_links("\n".join(text))


def _sheet_or_none():
    from cliptool import sheet
    if not sheet.sheet_id():
        return None
    try:
        sh = sheet.open_sheet()
        sheet.setup(sh) if not set(sh.tabs()) >= {sheet.CLIP_TAB, sheet.OUT_TAB} else None
        return sh
    except Exception as exc:  # noqa: BLE001
        print(f"(Google Sheet nahi khula: {str(exc)[:150]}; clips sirf folder me milenge)")
        return None


# ------------------------------------------------------------------------------------------------ commands
def cmd_reels(a):
    from cliptool.common import open_folder
    from cliptool.download import download_batch
    links = a.urls or _ask_links("=== GTA6 Reels / Video Downloader ===")
    if not links:
        print("koi link nahi mila")
        return 1
    from cliptool.download import QUALITY
    ok_q = set(QUALITY) | {"audio", "mp3"}
    if str(a.quality).lower().rstrip("p") not in ok_q:
        print(f"quality '{a.quality}' samajh nahi aaya. Ye chalega: {', '.join(sorted(ok_q))}")
        return 1
    folder = a.folder if a.urls else input("Folder ka naam (khali = 'Reels <date>'): ").strip()
    res = download_batch(links, folder, a.quality)
    print(f"\n{len(res['ok'])} downloaded, {len(res['failed'])} failed  →  {res['folder']}")
    open_folder(res["folder"])
    return 0 if res["ok"] else 1


def cmd_clip(a):
    from cliptool import sheet as S
    from cliptool.clip import clip_video
    from cliptool.common import open_folder, yes
    links = [a.url] if a.url else _ask_links("=== GTA6 Clip Video: lambi video / stream ka link ===")
    if not links:
        print("koi link nahi mila")
        return 1
    if a.url:
        caption, tags = not a.no_caption, a.hashtags or ""
    else:
        caption = yes(input("Caption chahiye? (yes/no, khali = yes): "), True)
        tags = input("Is video ke extra hashtags (khali = sirf common): ").strip()
    sh = _sheet_or_none()
    conf = S.read_settings(sh) if sh else {}
    common = conf.get("common_hashtags", "#gta6 #gta6clips #gtavi #gta6india")
    bad = 0
    for url in links:
        print(f"\n=== clipping {url}\n(lambi video me time lagta hai: download → sunna → best moments → edit)")
        try:
            res = clip_video(url, caption=caption, video_tags=tags, clips=a.clips, common_tags=common,
                             ai_tags=yes(conf.get("add_ai_hashtags"), False),
                             extra_settings={k: v for k, v in conf.items()
                                             if k not in ("common_hashtags", "add_ai_hashtags", "caption_default")})
        except Exception as exc:  # noqa: BLE001
            print(f"FAILED: {str(exc)[:300]}")
            bad += 1
            continue
        print(f"\n{len(res['clips'])} clips ready → {res['folder']}")
        for c in res["clips"]:
            print(f"  Clip {c['n']:02d} ({c['length']}s)  {c['title']}")
        if sh:
            try:
                S.write_clips(sh, res)
                print(f"captions + hashtags Sheet ke tab '{S.OUT_TAB}' me bhi daal diye")
            except Exception as exc:  # noqa: BLE001
                print(f"(Sheet me nahi likh paya: {str(exc)[:150]})")
        open_folder(res["folder"])
    return 1 if bad else 0


def cmd_sheet(_):
    from cliptool import sheet as S
    from cliptool.common import Lock
    lock = Lock()
    if not lock.acquire():
        print("doosri window pehle se kaam kar rahi hai")
        return 0
    try:
        sh = S.open_sheet()
        S.setup(sh) if not set(sh.tabs()) >= {S.CLIP_TAB, S.DL_TAB, S.OUT_TAB, S.SET_TAB} else None
        did = 0
        while True:
            todo = S.pending(sh)
            if not todo["clip"] and not todo["download"]:
                break
            if todo["download"]:
                print(f"\n=== {len(todo['download'])} download row(s)")
                S.run_downloads(sh, todo["download"])
            if todo["clip"]:
                i, r = todo["clip"][0]                     # one video at a time; re-read after each
                S.run_clips(sh, [(i, r)])
            did += 1
        print("\nSheet me aur koi naya link nahi. Sab ho gaya." if did else "Sheet me koi naya link nahi.")
    finally:
        lock.release()
    return 0


def cmd_check(_):
    """Hidden, every 2 min. Never shows anything unless there is work."""
    from cliptool import launcher, sheet as S
    from cliptool.common import Lock
    if not S.sheet_id() or Lock().busy():
        return 0
    try:
        from core import net
        if not net.online():
            return 0
        todo = S.pending(S.open_sheet())
    except Exception:  # noqa: BLE001 - quiet: try again in 2 minutes
        (engine.LOGS / "check_errors.log").open("a", encoding="utf-8").write(
            time.strftime("%Y-%m-%d %H:%M ") + traceback.format_exc()[-800:] + "\n")
        return 0
    if todo["clip"] or todo["download"]:
        launcher.open_worker("sheet")
    return 0


def cmd_setup_sheet(_):
    from cliptool import sheet as S
    sh = S.open_sheet()
    made = S.setup(sh)
    print(f"Sheet ready. New tabs: {', '.join(made) or 'none (all were there)'}")
    return 0


def cmd_web(a):
    from cliptool import web
    web.serve(open_browser=not a.no_browser)
    return 0


def cmd_open(_):
    from cliptool.common import open_folder
    for d in (engine.CLIPS_OUT, engine.DOWNLOADS_OUT):
        d.mkdir(parents=True, exist_ok=True)
        open_folder(d)
    return 0


def cmd_install(_):
    from cliptool import launcher
    print(launcher.install())
    return 0


def cmd_uninstall(_):
    from cliptool import launcher
    print(launcher.uninstall())
    return 0


def cmd_doctor(_):
    import json
    import shutil
    from pathlib import Path
    from cliptool import launcher, sheet as S
    from cliptool.download import _ytdlp
    s = engine.settings()
    from config.settings import env
    ok = True

    def line(good, what):
        nonlocal ok
        ok &= bool(good)
        print(f"  [{'OK' if good else '!!'}] {what}")
    print("GTA6 Clip Tool doctor")
    line(True, f"farm engine: {engine.farm_dir()}")
    import core.db as db
    line(str(engine.WORK) in str(db.DB_FILE), f"own database: {db.DB_FILE}")
    line(shutil.which("ffmpeg"), "ffmpeg")
    free = shutil.disk_usage(engine.HOME).free / 1e9
    line(free >= 10, f"free disk space: {free:.1f} GB" + ("" if free >= 10 else "  ← 10 GB se kam, purane clips hatao"))
    line(Path(_ytdlp()).exists(), f"yt-dlp: {_ytdlp()}")
    line(env("OPENAI_API_KEY") or env("GEMINI_API_KEY"), f"AI key (from the farm's .env), provider {s['ai_provider']}")
    key = env("GOOGLE_SERVICE_ACCOUNT_FILE")
    kp = Path(key) if key[1:3] == ":\\" else engine.farm_dir() / key
    line(kp.exists(), f"Google service account file: {kp}")
    if kp.exists():
        print(f"       share your Sheet (Editor) with: {json.loads(kp.read_text())['client_email']}")
    sid = S.sheet_id()
    line(sid, "CLIPTOOL_SHEET_ID in .env" + ("" if sid else "  ← apni nayi Google Sheet ka ID yahan daalo"))
    if sid:
        try:
            tabs = S.open_sheet().tabs()
            line(True, f"Sheet opens, tabs: {', '.join(tabs)}")
        except Exception as exc:  # noqa: BLE001
            line(False, f"Sheet does not open: {str(exc)[:150]}")
    line(launcher.installed(), "auto-check task (python cliptool.py install)")
    from cliptool import web
    desk = Path(os.path.expandvars(r"%USERPROFILE%\Desktop")) / "celloDownloader.lnk"
    line(desk.exists() or (engine.HOME / "celloDownloader.lnk").exists(),
         "celloDownloader shortcut" + ("" if desk.exists() else "  ← python cliptool.py install"))
    line(True, f"celloDownloader website: {'running on' if web.running() else 'off (opens with the shortcut),'} "
               f"http://127.0.0.1:{web.PORT}")
    err = engine.LOGS / "web_errors.log"
    if err.exists() and err.stat().st_size:
        print(f"       last website error: {err.read_text(encoding='utf-8', errors='replace').strip().splitlines()[-1][:150]}")
    line(env("YTDLP_COOKIES_FROM_BROWSER") or env("YTDLP_COOKIES_FILE") or True,
         "Instagram cookies: " + (env("YTDLP_COOKIES_FROM_BROWSER") or env("YTDLP_COOKIES_FILE") or
                                  "not set (only needed if Instagram asks for login)"))
    return 0 if ok else 1


def main():
    if sys.stdout is None:                      # pythonw (celloDownloader shortcut): no console → log file
        engine.LOGS.mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = open(engine.LOGS / "web_console.log", "a", encoding="utf-8", buffering=1)
    for st in (sys.stdout, sys.stderr):
        try:
            st.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    p = argparse.ArgumentParser(description="GTA6 Clip Tool")
    sub = p.add_subparsers(dest="cmd")
    r = sub.add_parser("reels")
    r.add_argument("urls", nargs="*")
    r.add_argument("--folder", default="")
    r.add_argument("--quality", default="best")
    d = sub.add_parser("download")
    d.add_argument("urls", nargs="+")
    d.add_argument("--folder", default="")
    d.add_argument("--quality", default="best")
    c = sub.add_parser("clip")
    c.add_argument("url", nargs="?")
    c.add_argument("--clips")
    c.add_argument("--hashtags", default="")
    c.add_argument("--no-caption", action="store_true")
    pr = sub.add_parser("process")
    pr.add_argument("url")
    pr.add_argument("--clips")
    pr.add_argument("--hashtags", default="")
    pr.add_argument("--no-caption", action="store_true")
    w = sub.add_parser("web")
    w.add_argument("--no-browser", action="store_true")
    for n in ("sheet", "check", "setup-sheet", "install", "uninstall", "doctor", "open"):
        sub.add_parser(n)
    a = p.parse_args()
    if not a.cmd:
        p.print_help()
        return 0
    engine.boot()
    fn = {"reels": cmd_reels, "download": cmd_reels, "clip": cmd_clip, "process": cmd_clip, "sheet": cmd_sheet,
          "check": cmd_check, "setup-sheet": cmd_setup_sheet, "install": cmd_install, "uninstall": cmd_uninstall,
          "doctor": cmd_doctor, "web": cmd_web, "open": cmd_open}[a.cmd]
    window = a.cmd in ("reels", "clip", "sheet") and not getattr(a, "urls", None) and not getattr(a, "url", None)
    try:
        code = fn(a)
    except KeyboardInterrupt:
        code = 1
    except Exception as exc:  # noqa: BLE001
        print(f"\nERROR: {exc}")
        traceback.print_exc()
        if window:
            _close(wait_key=True)          # keep an error on screen until you read it
        return 1
    if window:
        _close(15 if code == 0 else 60)
    return code


if __name__ == "__main__":
    sys.exit(main())
