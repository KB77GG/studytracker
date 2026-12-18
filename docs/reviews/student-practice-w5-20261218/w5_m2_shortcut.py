"""Local Mac shortcut diagnostic. Unsuccessful direct launch returns nonzero.

Run from the W5 review checkout using the same environment as w5_m2_mac.py.
Only explicit diagnostic flags are printed. No raw browser log is saved.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import w5_m2_mac as base


def main():
    if sys.platform != "darwin" or not __debug__:
        raise SystemExit("macOS and assertions are required")
    with tempfile.TemporaryDirectory(prefix="w5-direct-") as folder:
        root = Path(folder)
        with subprocess.Popen(["git", "archive", base.HEAD], stdout=subprocess.PIPE) as git:
            subprocess.run(["tar", "-xf", "-", "-C", folder], stdin=git.stdout, check=True)
            assert git.wait() == 0
        assert not (root / ".env").exists() and not (root / "app.db").exists()
        base.prepare(root, True)
        driver = root / base.J / "m2.cjs"
        source = driver.read_text().replace(
            "args:['--no-default-browser-check',",
            "args:['--enable-logging=stderr','--vmodule=app_shim*=3,web_app_shortcut*=3,web_app_launch*=2','--no-default-browser-check',",
        )
        source = source.replace(
            "path.join(home,'profile')",
            "path.join(home,'Library','Application Support','Google','Chrome')",
        )
        source = source.replace(
            "fs.mkdirSync(home);",
            """fs.mkdirSync(home);
          for(const sub of ['Applications/Chrome Apps.localized','Library/Caches',
                    'Library/Application Support/Google/Chrome','Library/Preferences','tmp']){
            fs.mkdirSync(path.join(home,sub),{recursive:true});
          }""",
        )
        source = source.replace(
            "HOME:home, CFFIXED_USER_HOME:home",
            "HOME:home, CFFIXED_USER_HOME:home,TMPDIR:path.join(home,'tmp')",
        )
        source = source.replace(
            "    assert.ok(w&&!w.isClosed());",
            """    log('direct temporary application bundles',fs.readdirSync(boot.scratch,{recursive:true}).filter(f=>f.endsWith('.app')).length);
    assert.ok(w&&!w.isClosed());""",
        )
        driver.write_text(source)
        modules = Path.cwd() / "node_modules"
        env = dict(
            PATH=os.environ["PATH"],
            HOME=str(Path.home()),
            LANG="en_US.UTF-8",
            TZ="UTC",
            NODE_PATH=os.environ.get("NODE_PATH", str(modules)),
            DEBUG="pw:browser",
        )
        outcome = subprocess.run(
            [sys.executable, "-B", str(base.J / "m2.py"), "install"],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
        )
        for line in outcome.stderr.splitlines():
            if line.startswith(
                ("control ", "direct ", "chrome ", "Chrome installability", "PASS manifest")
            ):
                print(line)
            if "[err]" in line and "Could not write shortcut for app shim." in line:
                print("Chrome could not write shortcut for app shim.")
        return outcome.returncode


if __name__ == "__main__":
    raise SystemExit(main())
