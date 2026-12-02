"""The Google Sheet of this tool (its OWN spreadsheet, not the farm's). Tabs:

  Clip Videos        you paste a long GTA 6 video/stream link + choices → Status shows the progress
  Clips + Captions   the tool writes every finished clip here: hook, title, caption, hashtags, file
  Download Reels     you paste reel/video links (one per row, or many in one cell) → all in one folder
  Settings           common_hashtags (same on every clip), add_ai_hashtags, clips_per_video ...

GREEN header = you type there. GREY header = the tool fills it.
A row is picked up when it has a link and its Status is empty (or you type: retry).
"""

import os

from cliptool import engine
from cliptool.common import find_links, stamp, yes

CLIP_TAB, OUT_TAB, DL_TAB, SET_TAB = "Clip Videos", "Clips + Captions", "Download Reels", "Settings"

CLIP_HEAD = ["Video Link", "Caption (yes/no)", "Hashtags for this video", "Clips (how many)",
             "Voiceover (yes/no)", "Layout", "Status", "Clips Made", "Folder", "Updated"]
OUT_HEAD = ["Date", "Video", "Clip", "Length (s)", "Hook (on video)", "Title", "Caption", "Hashtags",
            "Copy this (caption + hashtags)", "File", "Source", "Source time"]
DL_HEAD = ["Links (one per row or many in one cell)", "Folder name (optional)", "Quality", "Status",
           "Saved in", "Updated"]
SET_HEAD = ["Setting", "Value", "What it does"]
SETTINGS = [
    ["common_hashtags", "#gta6 #gta6clips #gtavi #gta6india", "Ye hashtags HAR clip par same lagenge"],
    ["add_ai_hashtags", "no", "yes = AI ke apne hashtags bhi jodo (no = sirf aapke)"],
    ["caption_default", "yes", "Caption column khali ho to: yes = caption likho"],
    ["clips_per_video", "9", "Ek video se kitne clips (row me 'Clips' likho to wo chalega)"],
    ["min_clips_per_video", "3", "Kam se kam itne clips"],
    ["caption_language", "auto", "auto / hinglish / english (caption ki bhasha)"],
    ["default_layout", "split", "split = streamer upar, game neeche; auto = tool khud dekhe"],
    ["voice_commentary", "no", "AI awaaz ka intro (row me Voiceover likho to wo chalega)"],
    ["only_topic_videos", "no", "yes = jo video GTA 6 ki nahi hai use chhod do"],
]
TYPED = {CLIP_TAB: [1, 2, 3, 4, 5, 6], DL_TAB: [1, 2, 3], SET_TAB: [2]}
WIDTHS = {CLIP_TAB: [330, 110, 230, 100, 120, 80, 300, 90, 320, 120],
          OUT_TAB: [120, 230, 50, 70, 230, 260, 300, 240, 380, 320, 260, 100],
          DL_TAB: [420, 180, 80, 300, 320, 120], SET_TAB: [170, 320, 420]}
DROPS = {CLIP_TAB: {2: ["yes", "no"], 5: ["yes", "no"], 6: ["split", "auto"]},
         DL_TAB: {3: ["best", "1080", "720", "audio"]}}


def sheet_id() -> str:
    engine.boot()
    return os.environ.get("CLIPTOOL_SHEET_ID", "").strip()


def open_sheet():
    sid = sheet_id()
    if not sid:
        raise RuntimeError("CLIPTOOL_SHEET_ID is empty in D:\\gta6-clip-tool\\.env")
    engine.settings()                                    # farm .env → GOOGLE_SERVICE_ACCOUNT_FILE
    from google_sheets.client import GoogleSheet
    return GoogleSheet(sheet_id=sid)


def setup(sh) -> list:
    """Make the 4 tabs (only the missing ones; your rows are never touched)."""
    have, made = sh.tabs(), []
    for tab, head in ((CLIP_TAB, CLIP_HEAD), (OUT_TAB, OUT_HEAD), (DL_TAB, DL_HEAD), (SET_TAB, SET_HEAD)):
        if tab not in have:
            sh.add_tab(tab, head, WIDTHS[tab], DROPS.get(tab), TYPED.get(tab))
            made.append(tab)
        else:
            sh.format_tab(tab, WIDTHS[tab], DROPS.get(tab), TYPED.get(tab))
    if SET_TAB in made:
        sh.write_all(SET_TAB, [SET_HEAD, *SETTINGS])
    else:                                                 # add settings a newer version knows about
        rows = sh.read(SET_TAB)
        known = {r[0].strip() for r in rows[1:] if r}
        new = [r for r in SETTINGS if r[0] not in known]
        if new:
            sh.write_all(SET_TAB, [*(rows or [SET_HEAD]), *new])
    order = [CLIP_TAB, OUT_TAB, DL_TAB, SET_TAB]
    sh.arrange(order, {CLIP_TAB: (0.2, 0.6, 0.3), OUT_TAB: (0.2, 0.4, 0.8), DL_TAB: (0.9, 0.5, 0.1),
                       SET_TAB: (0.5, 0.5, 0.5)})
    for t in sh.tabs():                                   # the empty "Sheet1" of a new spreadsheet
        if t in ("Sheet1", "Sheet 1") and len(sh.tabs()) > 4 and not any(any(r) for r in sh.read(t)):
            try:
                sh.sh.del_worksheet(sh.sh.worksheet(t))
            except Exception:  # noqa: BLE001
                pass
    return made


def read_settings(sh) -> dict:
    out = {}
    for r in sh.read(SET_TAB)[1:]:
        if len(r) >= 2 and r[0].strip():
            out[r[0].strip()] = r[1].strip()
    return out


def _cell(row, i):
    return row[i].strip() if len(row) > i else ""


def _todo(status: str) -> bool:
    return status.strip().lower() in ("", "retry")


def pending(sh) -> dict:
    """Rows waiting: {"clip": [(row_no, row)], "download": [(row_no, row)]}."""
    out = {"clip": [], "download": []}
    tabs = sh.tabs()
    if CLIP_TAB in tabs:
        for i, r in enumerate(sh.read(CLIP_TAB)[1:], 2):
            if find_links(_cell(r, 0)) and _todo(_cell(r, 6)):
                out["clip"].append((i, r))
    if DL_TAB in tabs:
        for i, r in enumerate(sh.read(DL_TAB)[1:], 2):
            if find_links(_cell(r, 0)) and _todo(_cell(r, 3)):
                out["download"].append((i, r))
    return out


# ------------------------------------------------------------------------------------------------- work
def run_downloads(sh, rows, say=print):
    """Rows with the same Folder name go into one folder; rows without one share 'Reels <date time>'."""
    from cliptool.download import download_batch
    groups = {}
    for i, r in rows:
        key = (_cell(r, 1), _cell(r, 2) or "best")
        groups.setdefault(key, []).append((i, r))
    for (folder, quality), items in groups.items():
        links = []
        for _, r in items:
            links += [u for u in find_links(_cell(r, 0)) if u not in links]
        sh.update_cells(DL_TAB, [(i, 4, f"downloading {len(links)} link(s)...") for i, _ in items] +
                        [(i, 6, stamp()) for i, _ in items])
        res = download_batch(links, folder, quality, say)
        bad = {u for u, _ in res["failed"]}
        cells = []
        for i, r in items:
            mine = find_links(_cell(r, 0))
            nok = sum(1 for u in mine if u not in bad)
            st = f"done ✓ {nok}/{len(mine)}" + ("" if nok == len(mine) else
                                                f" (failed: {'; '.join(e for u, e in res['failed'] if u in mine)[:200]})")
            cells += [(i, 4, st), (i, 5, str(res["folder"])), (i, 6, stamp())]
        sh.update_cells(DL_TAB, cells)
        say(f"saved in {res['folder']}  ({len(res['ok'])} ok, {len(res['failed'])} failed)")


def write_clips(sh, result):
    """Add the finished clips under the ones already in 'Clips + Captions' (newest at the bottom)."""
    rows = sh.read(OUT_TAB) or [OUT_HEAD]
    for c in result["clips"]:
        rows.append([stamp(), result["title"], c["n"], c["length"], c["hook"], c["title"], c["caption"],
                     c["hashtags"], c["copy"], c["file"], result["url"], c["source_time"]])
    sh.write_all(OUT_TAB, rows)


def run_clips(sh, rows, say=print):
    from cliptool.clip import clip_video
    conf = read_settings(sh)
    for i, r in rows:
        url = find_links(_cell(r, 0))[0]
        caption = yes(_cell(r, 1), yes(conf.get("caption_default"), True))
        vo = _cell(r, 4)
        say(f"\n=== clipping {url}")
        sh.update_cells(CLIP_TAB, [(i, 7, "working... (download → sunna → best moments → edit)"), (i, 10, stamp())])
        last = [0.0]

        def progress(line, row=i):
            say(line)
            import time
            if time.time() - last[0] > 60:              # Sheet shows progress at most once a minute
                last[0] = time.time()
                try:
                    sh.update_cells(CLIP_TAB, [(row, 7, "working: " + line.strip()[:120]), (row, 10, stamp())])
                except Exception:  # noqa: BLE001
                    pass
        try:
            res = clip_video(url, caption=caption, video_tags=_cell(r, 2), clips=_cell(r, 3) or None,
                             voiceover=(yes(vo) if vo else None), layout=_cell(r, 5) or None,
                             common_tags=conf.get("common_hashtags", ""),
                             ai_tags=yes(conf.get("add_ai_hashtags"), False),
                             extra_settings={k: v for k, v in conf.items() if k not in
                                             ("common_hashtags", "add_ai_hashtags", "caption_default")},
                             say=progress)
            write_clips(sh, res)
            sh.update_cells(CLIP_TAB, [(i, 7, f"done ✓ {len(res['clips'])} clips → tab '{OUT_TAB}'"),
                                       (i, 8, len(res["clips"])), (i, 9, res["folder"]), (i, 10, stamp())])
            say(f"done: {len(res['clips'])} clips → {res['folder']}")
        except Exception as exc:  # noqa: BLE001 - next row still runs
            msg = str(exc).split("\n")[0][:250]
            sh.update_cells(CLIP_TAB, [(i, 7, f"failed: {msg}  (type retry to try again)"), (i, 10, stamp())])
            say(f"FAILED: {msg}")
