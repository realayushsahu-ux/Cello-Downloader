"""celloDownloader: the website of the GTA6 Clip Tool, on THIS PC only (http://127.0.0.1:8790).

Open it with the "celloDownloader" shortcut: it starts the server (if it is not running yet) and opens
the browser. It closes itself when the browser tab has been closed for 2 minutes and no job is running.

Jobs (one clip job at a time; downloads run beside it):
  download  links → one folder in Downloads\\
  clip      long video/stream link → clips + caption + hashtags in Clips\\ (and the Sheet, if connected)
  sheet     do the waiting rows of the Google Sheet now
"""

import json
import mimetypes
import os
import threading
import time
import traceback
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from cliptool import engine
from cliptool.common import Lock, find_links, hashtags, open_folder, yes

PORT = int(os.environ.get("CELLO_PORT", "8790"))
PAGE = Path(__file__).resolve().parent / "web" / "index.html"
SETTINGS_FILE = engine.WORK / "web_settings.json"
IDLE_CLOSE_S = 120
DEFAULTS = {"common_hashtags": "#gta6 #gta6clips #gtavi #gta6india", "add_ai_hashtags": "no",
            "caption_default": "yes", "clips_per_video": "9", "caption_language": "auto",
            "default_layout": "split", "voice_commentary": "no", "only_topic_videos": "no",
            "download_quality": "best"}

JOBS: dict = {}
ORDER: list = []
_clip_queue_lock = threading.Lock()          # one clip job at a time inside the website
_last_seen = [time.time()]
_server = [None]


# ------------------------------------------------------------------------------------------------ settings
def load_settings() -> dict:
    s = dict(DEFAULTS)
    try:
        s.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return s


def save_settings(new: dict) -> dict:
    s = load_settings()
    s.update({k: str(v).strip() for k, v in new.items() if k in DEFAULTS})
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding="utf-8")
    return s


# ------------------------------------------------------------------------------------------------ jobs
def _job(kind, title, data) -> dict:
    j = {"id": uuid.uuid4().hex[:10], "kind": kind, "title": title, "data": data, "status": "waiting",
         "log": [], "result": None, "error": None, "created": time.strftime("%H:%M"), "done_at": None}
    JOBS[j["id"]] = j
    ORDER.insert(0, j["id"])
    threading.Thread(target=_run, args=(j,), daemon=True).start()
    return j


def _say(j):
    def say(line):
        line = str(line).rstrip()
        if line:
            j["log"].append(time.strftime("%H:%M:%S ") + line)
            del j["log"][:-300]
    return say


def _run(j):
    say = _say(j)
    try:
        if j["kind"] == "download":
            j["status"] = "running"
            _do_download(j, say)
        else:
            say("line me hai: pehle wala clip job khatam hone do..." if _clip_queue_lock.locked() else "shuru")
            with _clip_queue_lock:
                lock = Lock()
                while not lock.acquire():                # the Sheet window is clipping right now
                    j["status"] = "waiting"
                    say("Sheet wali window abhi clip bana rahi hai, uske baad shuru hoga...")
                    time.sleep(30)
                try:
                    j["status"] = "running"
                    _do_clip(j, say) if j["kind"] == "clip" else _do_sheet(j, say)
                finally:
                    lock.release()
        j["status"] = "done"
    except Exception as exc:  # noqa: BLE001
        j["status"], j["error"] = "failed", str(exc).split("\n")[0][:400]
        say("FAILED: " + j["error"])
        (engine.LOGS / "web_errors.log").open("a", encoding="utf-8").write(traceback.format_exc() + "\n")
    j["done_at"] = time.time()


def _do_download(j, say):
    from cliptool.download import download_batch
    d = j["data"]
    res = download_batch(d["links"], d.get("folder", ""), d.get("quality") or "best", say)
    j["result"] = {"folder": str(res["folder"]),
                   "ok": [{"url": u, "file": f, "path": _rel(Path(res["folder"]) / f)} for u, f in res["ok"]],
                   "failed": [{"url": u, "error": e} for u, e in res["failed"]]}
    if not res["ok"]:
        raise RuntimeError("koi link download nahi hua")


def _do_clip(j, say):
    from cliptool import sheet as S
    from cliptool.clip import clip_video
    d, conf = j["data"], load_settings()
    res = clip_video(d["url"], caption=d.get("caption", True), video_tags=d.get("hashtags", ""),
                     clips=d.get("clips") or None, voiceover=d.get("voiceover"), layout=d.get("layout") or None,
                     common_tags=conf["common_hashtags"], ai_tags=yes(conf["add_ai_hashtags"], False),
                     extra_settings={k: conf[k] for k in ("clips_per_video", "caption_language", "default_layout",
                                                          "voice_commentary", "only_topic_videos")},
                     say=say)
    for c in res["clips"]:
        c["path"] = _rel(Path(c["file"]))
    j["result"] = res
    if S.sheet_id():
        try:
            S.write_clips(S.open_sheet(), res)
            say(f"Sheet ke tab '{S.OUT_TAB}' me bhi daal diya")
        except Exception as exc:  # noqa: BLE001
            say(f"(Sheet me nahi likh paya: {str(exc)[:150]})")


def _do_sheet(j, say):
    from cliptool import sheet as S
    sh = S.open_sheet()
    S.setup(sh) if not set(sh.tabs()) >= {S.CLIP_TAB, S.DL_TAB, S.OUT_TAB, S.SET_TAB} else None
    n = 0
    while True:
        todo = S.pending(sh)
        if not todo["clip"] and not todo["download"]:
            break
        if todo["download"]:
            S.run_downloads(sh, todo["download"], say)
        if todo["clip"]:
            S.run_clips(sh, todo["clip"][:1], say)
        n += 1
    say("Sheet me koi naya link nahi bacha" if n else "Sheet me koi naya link nahi tha")


# ------------------------------------------------------------------------------------------------ library
def _rel(p: Path) -> str:
    return p.resolve().relative_to(engine.HOME.resolve()).as_posix()


def _safe_path(rel: str) -> Path | None:
    p = (engine.HOME / rel).resolve()
    for root in (engine.CLIPS_OUT, engine.DOWNLOADS_OUT):
        try:
            p.relative_to(root.resolve())
            return p
        except ValueError:
            continue
    return None


def library() -> dict:
    def folders(root, clips):
        out = []
        if not root.exists():
            return out
        for d in sorted((x for x in root.iterdir() if x.is_dir()), key=lambda x: x.stat().st_mtime, reverse=True)[:60]:
            vids = sorted([*d.glob("*.mp4"), *d.glob("*.mp3")])
            items = []
            for v in vids:
                cap = d / f"{v.stem} - caption.txt"
                items.append({"name": v.name, "path": _rel(v), "mb": round(v.stat().st_size / 1e6, 1),
                              "caption": cap.read_text(encoding="utf-8")[:3000] if cap.exists() else ""})
            out.append({"name": d.name, "path": _rel(d), "count": len(vids), "items": items,
                        "when": time.strftime("%d %b %H:%M", time.localtime(d.stat().st_mtime))})
        return out
    return {"clips": folders(engine.CLIPS_OUT, True), "downloads": folders(engine.DOWNLOADS_OUT, False)}


def status() -> dict:
    from cliptool import launcher, sheet as S
    busy = any(JOBS[i]["status"] in ("waiting", "running") for i in ORDER)
    return {"sheet": bool(S.sheet_id()), "auto_check": launcher.installed(), "busy": busy,
            "sheet_window": Lock().busy() and not busy}


# ------------------------------------------------------------------------------------------------ http
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str)
                                                     else body).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def _local_only(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):          # blocks DNS-rebinding pages
            self._send(403, {"error": "local only"})
            return False
        return True

    def do_GET(self):
        if not self._local_only():
            return
        _last_seen[0] = time.time()
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/", "/index.html"):
            return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if u.path == "/api/jobs":
            return self._send(200, [{**JOBS[i], "log": JOBS[i]["log"][-80:]} for i in ORDER[:30]])
        if u.path == "/api/library":
            return self._send(200, library())
        if u.path == "/api/settings":
            return self._send(200, load_settings())
        if u.path == "/api/status":
            return self._send(200, status())
        if u.path == "/file":
            return self._file(q.get("p", ""))
        self._send(404, {"error": "not found"})

    def _file(self, rel):
        p = _safe_path(rel)
        if not p or not p.is_file():
            return self._send(404, {"error": "no such file"})
        size = p.stat().st_size
        ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else max(0, size - int(b))
            end = int(b) if a and b else size - 1
            end = min(end, size - 1)
        length = end - start + 1
        self.send_response(206 if rng else 200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if rng:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if "download" in self.path:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(p.name)}")
        self.end_headers()
        with open(p, "rb") as fh:
            fh.seek(start)
            left = length
            try:
                while left > 0:
                    chunk = fh.read(min(1 << 20, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            except (ConnectionError, OSError):
                pass

    def do_POST(self):
        if not self._local_only():
            return
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(415, {"error": "json only"})       # a plain form from another site can't post here
        _last_seen[0] = time.time()
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        path = urlparse(self.path).path
        if path == "/api/ping":
            return self._send(200, {"ok": True})
        if path == "/api/download":
            links = find_links(body.get("links", ""))
            if not links:
                return self._send(400, {"error": "koi link nahi mila"})
            j = _job("download", f"{len(links)} link download", {"links": links, "folder": body.get("folder", ""),
                                                                  "quality": body.get("quality") or "best"})
            return self._send(200, {"id": j["id"]})
        if path == "/api/clip":
            links = find_links(body.get("links", ""))
            if not links:
                return self._send(400, {"error": "koi link nahi mila"})
            ids = []
            for url in links:
                j = _job("clip", url, {"url": url, "caption": bool(body.get("caption", True)),
                                       "hashtags": " ".join(hashtags(body.get("hashtags", ""))),
                                       "clips": str(body.get("clips") or "").strip(),
                                       "voiceover": body.get("voiceover") if body.get("voiceover") in (True, False) else None,
                                       "layout": body.get("layout") or ""})
                ids.append(j["id"])
            return self._send(200, {"ids": ids})
        if path == "/api/sheet":
            from cliptool import sheet as S
            if not S.sheet_id():
                return self._send(400, {"error": "Sheet abhi connect nahi hai (.env me CLIPTOOL_SHEET_ID)"})
            j = _job("sheet", "Google Sheet check", {})
            return self._send(200, {"id": j["id"]})
        if path == "/api/settings":
            return self._send(200, save_settings(body))
        if path == "/api/open":
            p = _safe_path(body.get("path", ""))
            if p in (engine.CLIPS_OUT.resolve(), engine.DOWNLOADS_OUT.resolve()):
                p.mkdir(parents=True, exist_ok=True)       # header buttons work before the first job too
            if p:
                open_folder(p if p.is_dir() else p.parent)
            return self._send(200, {"ok": bool(p)})
        if path == "/api/retry":
            old = JOBS.get(str(body.get("id", "")))
            some_failed = old and old["kind"] == "download" and (old.get("result") or {}).get("failed")
            if not old or (old["status"] != "failed" and not some_failed):
                return self._send(400, {"error": "sirf failed job dobara chal sakti hai"})
            data = dict(old["data"])
            if old["kind"] == "download" and old.get("result"):     # only the links that failed
                data["links"] = [f["url"] for f in old["result"].get("failed", [])] or data["links"]
            j = _job(old["kind"], old["title"] + " (retry)", data)
            return self._send(200, {"id": j["id"]})
        if path == "/api/clear":
            for i in list(ORDER):
                if JOBS[i]["status"] in ("done", "failed"):
                    ORDER.remove(i)
                    JOBS.pop(i, None)
            return self._send(200, {"ok": True})
        self._send(404, {"error": "not found"})


def _idle_watch():
    """Close the website when the tab is gone (no ping for 2 min) and nothing is running."""
    while True:
        time.sleep(20)
        busy = any(JOBS[i]["status"] in ("waiting", "running") for i in ORDER)
        if not busy and time.time() - _last_seen[0] > IDLE_CLOSE_S:
            print("browser band hai aur koi kaam nahi chal raha: celloDownloader band ho raha hai")
            _server[0].shutdown()
            return


def running() -> bool:
    import socket
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=1).close()
        return True
    except OSError:
        return False


def serve(open_browser=True):
    url = f"http://127.0.0.1:{PORT}/"
    if running():
        if open_browser:
            webbrowser.open(url)
        print(f"celloDownloader pehle se chal raha hai: {url}")
        return
    engine.settings()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    srv.daemon_threads = True
    _server[0] = srv
    threading.Thread(target=_idle_watch, daemon=True).start()
    print(f"celloDownloader: {url}   (browser tab band karne ke 2 min baad ye window khud band ho jayegi)")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    srv.serve_forever()
