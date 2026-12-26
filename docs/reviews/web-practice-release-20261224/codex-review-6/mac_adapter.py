"""Translate the platform-specific launcher into a disposable macOS test runner."""

import sys
from pathlib import Path

K = Path(sys.argv[1]).resolve()
assert K.parent == Path("/private/tmp") and K.name.startswith("sage-review6.")
assert (K / "launcher.sh").is_file()
here = Path("docs/reviews/student-practice-w6-20261218/d1-12/acceptance").resolve()
s = (
    (here / "desk.py")
    .read_text()
    .replace("HERE = Path(__file__).resolve().parent", f'HERE = Path("{here}")')
)
a = s.index("    args = [")
b = s.index("    if reduced:", a)
s = (
    s[:a]
    + """    args = [str(ROOT/"desktop/node_modules/electron/dist/Electron.app/Contents/MacOS/Electron"), "--no-activate", "--lab-hidden", "--mute-audio", "--disable-background-networking", "--use-mock-keychain", f"--user-data-dir={home / 'profile'}"]
"""
    + s[b:]
)
s = s.replace('str(HERE / "driver.cjs")', 'str(Path(__file__).parent / "driver.cjs")')
(K / "headless.py").write_text(s)
s = (
    (here / "driver.cjs")
    .read_text()
    .replace(
        "app.setPath('userData',",
        """app.setActivationPolicy('prohibited');
app.setPath('appData',process.env.HOME);
app.setPath('sessionData',path.join(process.env.HOME,'profile'));
app.setPath('crashDumps',path.join(process.env.HOME,'crashes'));
app.setAppLogsPath(path.join(process.env.HOME,'logs'));
app.setPath('userData',""",
    )
    .replace("createWindow(origin, session, false)", "createWindow(origin, session, true)")
    .replace(
        "await until(() => { win.show(); win.focus(); return win.isFocused(); }, 'window focus');",
        "assert.equal(win.isVisible(), false);",
    )
)
(K / "driver.cjs").write_text(s)
(K / "scenarios.cjs").write_bytes((here / "scenarios.cjs").read_bytes())
(K / "headless.sh").write_text(
    (K / "launcher.sh").read_text().replace("$here/$script.py", str(K / "headless.py"))
)
