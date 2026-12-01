"""Opens by itself, closes by itself.

Nothing runs all the time. A Windows Task Scheduler task "GTA6 Clip Tool" starts `cliptool.py check`
every 2 minutes, HIDDEN (pythonw, ~2 seconds, one Google Sheets read):
  * nothing new in the Sheet            → it just exits
  * a new link in Clip Videos / Download Reels → it opens the work window (`cliptool.py sheet`), which
    does every waiting row, checks the Sheet once more for rows you added meanwhile, then CLOSES itself.
Desktop shortcuts "GTA6 Download Reels" and "GTA6 Clip Video" open a window right away where you paste links.
"""

import os
import subprocess
import sys
from pathlib import Path

from cliptool.engine import HOME, WORK, farm_dir

TASK = "GTA6 Clip Tool"
EVERY_MIN = 2


def python(console=True) -> str:
    venv = farm_dir() / ".venv" / "Scripts" / ("python.exe" if console else "pythonw.exe")
    if venv.exists():
        return str(venv)
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe" if console else "pythonw.exe"))


def open_worker(cmd="sheet"):
    """New visible console window running `cliptool.py <cmd>`; it outlives the hidden checker."""
    flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    args = [python(True), str(HOME / "cliptool.py"), cmd]
    for extra in (0x01000000, 0):                     # CREATE_BREAKAWAY_FROM_JOB when Task Scheduler allows it
        try:
            subprocess.Popen(args, cwd=str(HOME), creationflags=flags | extra, close_fds=True,
                             stdin=subprocess.DEVNULL)
            return
        except OSError:
            continue


def _x(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _user() -> str:
    dom, name = os.environ.get("USERDOMAIN", ""), os.environ.get("USERNAME", "")
    return f"{dom}\\{name}" if dom else name


def task_xml() -> str:
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>GTA6 Clip Tool: every {EVERY_MIN} min looks at its Google Sheet for a second; opens a window only when there is a new link, which closes itself when done.</Description></RegistrationInfo>
  <Triggers>
    <CalendarTrigger>
      <StartBoundary>2026-01-01T00:00:00</StartBoundary>
      <Enabled>true</Enabled>
      <Repetition><Interval>PT{EVERY_MIN}M</Interval><Duration>P1D</Duration><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
      <ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>
    </CalendarTrigger>
    <LogonTrigger><Enabled>true</Enabled><UserId>{_x(_user())}</UserId><Delay>PT1M</Delay></LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{_x(_user())}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>false</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
    <Priority>7</Priority>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{_x(python(False))}</Command>
      <Arguments>"{_x(HOME / 'cliptool.py')}" check</Arguments>
      <WorkingDirectory>{_x(HOME)}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def install() -> str:
    WORK.mkdir(parents=True, exist_ok=True)
    xml = WORK / "task.xml"
    xml.write_text(task_xml(), encoding="utf-16")
    r = subprocess.run(["schtasks", "/Create", "/TN", TASK, "/XML", str(xml), "/F"], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip())
    made = shortcuts()
    return f"task '{TASK}' installed (checks the Sheet every {EVERY_MIN} min); shortcuts: {', '.join(made)}"


def uninstall() -> str:
    r = subprocess.run(["schtasks", "/Delete", "/TN", TASK, "/F"], capture_output=True, text=True)
    return "auto-check removed" if r.returncode == 0 else (r.stderr or r.stdout).strip()


def installed() -> bool:
    return subprocess.run(["schtasks", "/Query", "/TN", TASK], capture_output=True, text=True).returncode == 0


SHORTCUTS = [("celloDownloader", "web", "13"), ("GTA6 Download Reels", "reels", "175"), ("GTA6 Clip Video", "clip", "115"),
             ("GTA6 Check Sheet Now", "sheet", "238")]


def shortcuts() -> list:
    """Double-click shortcuts on the Desktop and in D:\\gta6-clip-tool."""
    made = []
    places = ("[Environment]::GetFolderPath('Desktop')", "'" + str(HOME).replace("'", "''") + "'")
    for name, cmd, icon in SHORTCUTS:
        for where in places:
            ps = (f"$d={where};"
                  "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d '" + name + ".lnk'));"
                  f"$s.TargetPath='{python(cmd != 'web')}';"
                  "$s.Arguments='" + f'"{HOME / "cliptool.py"}" {cmd}'.replace("'", "''") + "';"
                  "$s.WorkingDirectory='" + str(HOME).replace("'", "''") + "';"
                  f"$s.IconLocation=\"$env:SystemRoot\\System32\\shell32.dll,{icon}\";"
                  "$s.Save()")
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.strip()[:200])
        made.append(name)
    return made
