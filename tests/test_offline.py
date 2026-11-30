"""Offline tests (no Google, no internet, no video work):  python -m tests.test_offline"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from cliptool import engine  # noqa: E402

engine.boot()

from google_sheets.client import MemorySheet  # noqa: E402

from cliptool import clip, common, download, sheet as S  # noqa: E402


def test_helpers():
    assert common.hashtags("#gta6 gta6clips, #GTA6", ["#extra", "gta6clips"]) == ["#gta6", "#gta6clips", "#extra"]
    links = common.find_links("https://instagram.com/reel/A1 https://youtu.be/x,\nhttps://instagram.com/reel/A1")
    assert links == ["https://instagram.com/reel/A1", "https://youtu.be/x"], links
    assert common.yes("") and not common.yes("no") and common.yes("haan") and not common.yes("", False)
    assert common.safe_name('GTA 6: "insane" #1 / wow?') == "GTA 6 insane 1 wow"
    a, b = common.Lock("test"), common.Lock("test")
    assert a.acquire() and b.busy() and not b.acquire()
    a.release()
    assert not b.busy()


def test_sheet_flow():
    sh = MemorySheet()
    made = S.setup(sh)
    assert made == [S.CLIP_TAB, S.OUT_TAB, S.DL_TAB, S.SET_TAB]
    assert S.read_settings(sh)["common_hashtags"].startswith("#gta6")
    sh.data[S.CLIP_TAB] += [["https://www.youtube.com/watch?v=AAAAAAAAAAA", "no", "#extra", "2", "", "", ""],
                            ["https://www.youtube.com/watch?v=BBBBBBBBBBB", "", "", "", "", "", "done ✓ 3 clips"],
                            ["", "yes"]]
    sh.data[S.DL_TAB] += [["https://instagram.com/reel/1 https://instagram.com/reel/2", "My reels", "", ""],
                          ["https://instagram.com/reel/3", "My reels", "", ""],
                          ["https://instagram.com/reel/4", "", "", "done ✓ 1/1"]]
    todo = S.pending(sh)
    assert [i for i, _ in todo["clip"]] == [2] and [i for i, _ in todo["download"]] == [2, 3]

    calls = []

    def fake_batch(links, folder, quality, say=print):
        calls.append((links, folder, quality))
        return {"folder": engine.DOWNLOADS_OUT / folder, "ok": [(u, "f.mp4") for u in links if not u.endswith("2")],
                "failed": [(u, "login") for u in links if u.endswith("2")]}
    download.download_batch = fake_batch
    S.run_downloads(sh, todo["download"])
    assert calls == [(["https://instagram.com/reel/1", "https://instagram.com/reel/2", "https://instagram.com/reel/3"],
                      "My reels", "best")]
    assert sh.data[S.DL_TAB][1][3].startswith("done ✓ 1/2") and sh.data[S.DL_TAB][2][3] == "done ✓ 1/1"

    seen = {}

    def fake_clip(url, **kw):
        seen.update(kw, url=url)
        tags = " ".join(common.hashtags(kw["common_tags"], kw["video_tags"]))
        return {"folder": "D:/x", "title": "Vid", "url": url,
                "clips": [{"n": n, "length": 40, "hook": "h", "title": "t", "caption": "", "hashtags": tags,
                           "copy": tags, "file": f"D:/x/Clip {n:02d}.mp4", "source_time": "1:00-1:40"}
                          for n in (1, 2)]}
    clip.clip_video = fake_clip
    S.run_clips(sh, S.pending(sh)["clip"])
    assert seen["caption"] is False and seen["clips"] == "2" and seen["video_tags"] == "#extra"
    assert seen["extra_settings"]["clips_per_video"] == "9" and "common_hashtags" not in seen["extra_settings"]
    assert sh.data[S.CLIP_TAB][1][6].startswith("done ✓ 2 clips")
    out = sh.data[S.OUT_TAB]
    assert len(out) == 3 and out[1][7].startswith("#gta6") and out[1][7].endswith("#extra"), out[1]
    assert not S.pending(sh)["clip"] and not S.pending(sh)["download"]
    sh.data[S.CLIP_TAB][1][6] = "retry"                  # typing retry picks it up again
    assert len(S.pending(sh)["clip"]) == 1
    assert S.setup(sh) == []                             # second setup touches nothing


if __name__ == "__main__":
    test_helpers()
    test_sheet_flow()
    print("all offline tests passed")
