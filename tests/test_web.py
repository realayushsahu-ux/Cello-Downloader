"""celloDownloader website, offline (no browser, no downloads):  python -m tests.test_web"""

import json
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cliptool import engine  # noqa: E402

engine.boot()

from cliptool import web  # noqa: E402


def call(path, body=None, host="127.0.0.1"):
    req = urllib.request.Request(f"http://127.0.0.1:{web.PORT}{path}", method="POST" if body is not None else "GET",
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", "Host": f"{host}:{web.PORT}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    web.PORT = 8799
    web.SETTINGS_FILE = engine.WORK / "web_settings_test.json"
    web.SETTINGS_FILE.unlink(missing_ok=True)
    srv = web.ThreadingHTTPServer(("127.0.0.1", web.PORT), web.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert web._safe_path("../.env") is None and web._safe_path("cliptool/web.py") is None
        assert call("/api/status", host="evil.com")[0] == 403                 # DNS rebinding blocked
        assert call("/api/settings")[1]["common_hashtags"].startswith("#gta6")
        assert call("/api/settings", {"clips_per_video": "4", "hacker": "x"})[1]["clips_per_video"] == "4"
        assert "hacker" not in call("/api/settings")[1]
        assert call("/api/download", {"links": "no links here"})[0] == 400
        seen = []
        web._do_download = lambda j, say: seen.append(j["data"]) or say("fake ok")
        code, out = call("/api/download", {"links": "https://a.com/reel/1\nhttps://a.com/reel/1 https://b.com/2",
                                           "folder": "X"})
        assert code == 200, out
        time.sleep(0.5)
        assert seen[0]["links"] == ["https://a.com/reel/1", "https://b.com/2"] and seen[0]["folder"] == "X"
        jobs = call("/api/jobs")[1]
        assert jobs[0]["status"] == "done" and jobs[0]["log"][-1].endswith("fake ok")
        def half(j, say):                                     # one link fails → "retry failed links"
            seen.append(j["data"])
            j["result"] = {"folder": "X", "ok": [], "failed": [{"url": j["data"]["links"][-1], "error": "login"}]}
        web._do_download = half
        jid = call("/api/download", {"links": "https://a.com/1 https://a.com/2"})[1]["id"]
        time.sleep(0.5)
        assert call("/api/retry", {"id": "nope"})[0] == 400
        assert call("/api/retry", {"id": jid})[0] == 200
        time.sleep(0.5)
        assert seen[-1]["links"] == ["https://a.com/2"], seen[-1]        # only the failed link again
        call("/api/clear", {})
        assert call("/api/jobs")[1] == []
        assert set(call("/api/library")[1]) == {"clips", "downloads"}
    finally:
        srv.shutdown()
        web.SETTINGS_FILE.unlink(missing_ok=True)
    print("web tests passed")


if __name__ == "__main__":
    main()
