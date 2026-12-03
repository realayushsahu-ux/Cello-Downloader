"""Long GTA 6 video / stream link → ready vertical clips + caption + hashtags, using the farm's engine
(the same moment picking, 9:16 edit, word-by-word captions, hook title and AI caption the farm uses).
Nothing is scheduled or posted: the clips are copied to Clips\\<date> <video title>\\.

Hashtags of every clip = Settings → common_hashtags (same on every clip of every video)
                       + the row's "Hashtags for this video" (same on every clip of that video)
                       + the AI's own hashtags only when add_ai_hashtags = yes, or when both are empty.
"""

import copy
import json
import shutil
import threading
import time
from pathlib import Path

from cliptool import engine
from cliptool.common import hashtags, safe_name, unique_dir

READY = ("ready", "approved", "scheduled", "posting", "posted", "manual_post")


class ClipError(Exception):
    pass


def _watch(vid, say, stop):
    """Show the farm's progress line ("listening 40% ...", "clip 3/9") while it works."""
    from core.db import get_db
    db, last = get_db(), None
    while not stop.wait(15):
        v = db.get_video(vid) or {}
        line = f"{v.get('status', '')} {v.get('stage_detail') or ''}".strip()
        if line and line != last:
            say("    " + line)
            last = line


def clip_video(url, caption=True, video_tags="", clips=None, voiceover=None, layout=None,
               common_tags="", ai_tags=False, extra_settings=None, say=print) -> dict:
    """Returns {"folder", "title", "clips": [{n, file, length, hook, title, caption, hashtags, copy}]}."""
    s = copy.deepcopy(dict(engine.settings()))
    from config.settings import Settings
    s = Settings(s)
    if extra_settings:
        s.apply_overrides(extra_settings)
    s["posting_enabled"], s["manual_approval"] = False, True
    from core.db import get_db
    from core.pipeline import add_video, process_video
    from core.retry import PermanentError

    try:
        vid = add_video(url, clips_wanted=int(clips) if str(clips or "").strip().isdigit() else None,
                        layout=(layout or None), voiceover=("voiceover" if voiceover else "normal")
                        if voiceover is not None else None)
    except PermanentError as exc:
        raise ClipError(str(exc)) from exc
    db = get_db()
    v = db.get_video(vid)
    if v["status"] in ("failed", "retry", "permanent"):
        db.update_video(vid, status="retry")
    if v["status"] != "done":
        stop = threading.Event()
        t = threading.Thread(target=_watch, args=(vid, say, stop), daemon=True)
        t.start()
        try:
            process_video(vid, s)
        finally:
            stop.set()
    v = db.get_video(vid)
    if v["status"] != "done":
        raise ClipError((v.get("last_error") or "failed").split("\n")[0][:300])
    from core.pipeline import remake_clip
    for c in db.clips(vid, "failed"):                 # edit failed (out of memory, ffmpeg hiccup): once more
        say(f"    {c['clip_id']} failed while editing: making it once more")
        try:
            remake_clip(c["clip_id"], s, repackage=False)
        except Exception as exc:  # noqa: BLE001 - the other clips are still delivered
            say(f"    {c['clip_id']} failed again: {str(exc)[:150]}")
            db.update_clip(c["clip_id"], status="failed")
    return export(vid, caption, hashtags(common_tags, video_tags), ai_tags)


def export(vid, caption: bool, own_tags: list, ai_tags: bool) -> dict:
    """Copy the video's finished clips to Clips\\<date> <title>\\ with one caption file per clip."""
    from core.db import get_db
    db = get_db()
    v = db.get_video(vid)
    good = sorted((c for c in db.clips(vid) if c["status"] in READY and c.get("file")),
                  key=lambda c: c["idx"])
    if not good:
        raise ClipError("koi clip quality check pass nahi kar paya")
    name = f"{time.strftime('%Y-%m-%d')} {safe_name(v.get('title') or vid, 55)}"
    folder = unique_dir(engine.CLIPS_OUT, name)
    out, all_txt = [], []
    for n, c in enumerate(good, 1):
        meta = {}
        pj = Path(c.get("folder") or "") / "post.json"
        if pj.exists():
            meta = json.loads(pj.read_text(encoding="utf-8"))
        tags = hashtags(own_tags, (meta.get("hashtags") or c.get("hashtags") or []) if (ai_tags or not own_tags) else [])
        cap = (meta.get("instagram_caption") or c.get("caption") or "").strip() if caption else ""
        tag_line = " ".join(tags)
        copy_text = f"{cap}\n.\n{tag_line}".strip() if cap else tag_line
        dst = folder / f"Clip {n:02d}.mp4"
        shutil.copy2(c["file"], dst)
        length = (meta.get("qc") or {}).get("duration") or (meta.get("render") or {}).get("duration") or \
            round((c.get("end") or 0) - (c.get("start") or 0))
        info = {"n": n, "file": str(dst), "length": length, "hook": meta.get("hook") or c.get("hook") or "",
                "title": meta.get("youtube_title") or c.get("title") or "", "caption": cap,
                "hashtags": tag_line, "copy": copy_text, "source": v.get("url"),
                "source_time": meta.get("source_time", ""), "clip_id": c["clip_id"]}
        (folder / f"Clip {n:02d} - caption.txt").write_text(
            f"TITLE: {info['title']}\nHOOK (on video): {info['hook']}\n\n{copy_text}\n", encoding="utf-8")
        all_txt.append(f"===== Clip {n:02d}  ({length}s, {info['source_time']}) =====\n"
                       f"Title: {info['title']}\n\n{copy_text}\n")
        out.append(info)
    (folder / "ALL CAPTIONS.txt").write_text(
        f"{v.get('title')}\n{v.get('url')}\n\n" + "\n".join(all_txt), encoding="utf-8")
    import csv                                          # same list for Excel / Google Sheets (utf-8-sig: emoji ok)
    with open(folder / "ALL CAPTIONS.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Clip", "File", "Length (s)", "Hook", "Title", "Caption", "Hashtags", "Copy this", "Source time"])
        for c in out:
            w.writerow([c["n"], Path(c["file"]).name, c["length"], c["hook"], c["title"], c["caption"],
                        c["hashtags"], c["copy"], c["source_time"]])
    result = {"folder": str(folder), "title": v.get("title") or vid, "url": v.get("url"), "clips": out}
    (folder / "clips.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result
