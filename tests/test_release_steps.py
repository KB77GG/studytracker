"""The commands of the release manuals which push to main, run as they are written on made-up
repositories: only the reviewed commit goes out, and the way back leads to what was live before."""

import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

REVIEWS = Path(__file__).resolve().parents[1] / "docs/reviews"
# The manual, the commit which is live before it, and where the commands for out and back begin.
MANUALS = [
    ("web-save-fix-20261226", "f1160de9", "### 4. 部署", "## 退回\n"),
    ("web-practice-release-20261224", "45e2ff65", "### 5. 部署", "### 退回\n"),
]
ENV = {
    **os.environ,
    **{f"GIT_{who}_NAME": "t" for who in ("AUTHOR", "COMMITTER")},
    **{f"GIT_{who}_EMAIL": "t@example.invalid" for who in ("AUTHOR", "COMMITTER")},
    **{f"GIT_CONFIG_{where}": os.devnull for where in ("GLOBAL", "SYSTEM")},
}


def run(folder, *command, check=True):
    done = subprocess.run(command, cwd=folder, env=ENV, check=check, capture_output=True, text=True)
    return done.stdout.strip()


class Hub:
    """GitHub, and the clean checkout of somebody who may push to it."""

    def __init__(self, folder, manual, base):
        self.hub, self.work = Path(folder) / "hub", Path(folder) / "work"
        self.text = (REVIEWS / manual / "README.md").read_text(encoding="utf-8")
        self.written, self.branch = base, re.search(r"^BRANCH=(.+)$", self.text, re.M)[1]
        run(folder, "git", "init", "-q", "--bare", "hub")
        run(folder, "git", "init", "-q", "-b", "main", "work")
        self.git("remote", "add", "origin", str(self.hub))
        self.early = self.commit(kept="1", changed="1", removed="1")
        self.base = self.commit(changed="2")
        if "practice" in manual:  # its branch has merges
            self.git("switch", "-q", "-c", "side", self.early)
            self.commit(side="1")
            self.git("merge", "-q", "--no-edit", "main")
        self.commit(changed="3", added="1")
        self.release = self.commit(removed=None)

    def git(self, *command):
        return run(self.work, "git", *command)

    def commit(self, since=None, **files):
        if since:
            self.git("switch", "-q", "--detach", since)
        for name, text in files.items():
            (self.work / name).unlink() if text is None else (self.work / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "synthetic")
        return self.git("rev-parse", "HEAD")

    def push(self, commit, branch="main"):
        self.git("push", "-q", "-f", "origin", f"{commit}:refs/heads/{branch}")

    def follow(self, heading):
        """The first commands below this heading, with the commits of here. What is main then?"""
        steps = self.text[self.text.index(heading) :]
        steps = re.search(r"```sh\n(.+?)```", steps, re.S)[1].replace(self.written, self.base)
        steps = re.sub(r"^RELEASE=.+$", f"RELEASE={self.release}", steps, flags=re.M)
        run(self.work, "bash", "-c", steps, check=False)
        return run(self.hub, "git", "rev-parse", "main")


class ReleaseStepsTest(unittest.TestCase):
    def every(self, check, *cases):
        for manual, base, out, back in MANUALS:
            for case in cases:
                with (
                    self.subTest(manual=manual, case=case),
                    tempfile.TemporaryDirectory() as folder,
                ):
                    check(Hub(folder, manual, base), case, out, back)

    def test_only_the_reviewed_commit_goes_out(self):
        def check(site, case, out, _back):
            live, latest = site.base, site.release
            if case == "main went on":
                live = site.commit(since=site.base, kept="2")
            if case == "the release before is missing":
                live = site.early
            if case == "the branch went on":
                latest = site.commit(kept="2")
            if case == "without what is live":
                latest = site.release = site.commit(since=site.early, changed="4")
            site.push(live)
            site.push(latest, site.branch)
            self.assertEqual(site.follow(out), site.release if case == "as reviewed" else live)

        self.every(
            check,
            "as reviewed",
            "main went on",
            "the release before is missing",
            "the branch went on",
            "without what is live",
        )

    def test_the_way_back_leads_to_what_was_live(self):
        def check(site, case, _out, back):
            live = site.release
            if case == "a changed file":
                (site.work / "kept").write_text("not in any commit")
            if case == "main went on":
                live = site.commit(kept="2")
            if case == "another commit was live":
                site.base = site.commit(since=site.early, changed="4")
            site.push(live)
            now = site.follow(back)
            if case == "clean":
                self.assertEqual(site.git("diff", site.base, now), "")
                site.git("merge-base", "--is-ancestor", live, now)  # no history is rewritten
            else:
                self.assertEqual(now, live)

        self.every(check, "clean", "a changed file", "main went on", "another commit was live")

    def test_the_way_back_can_be_tried_again_after_a_push_which_failed(self):
        manual, base, _out, back = MANUALS[1]
        with tempfile.TemporaryDirectory() as folder:
            site = Hub(folder, manual, base)
            site.push(site.release)
            refuse = site.hub / "hooks/pre-receive"
            refuse.write_text("#!/bin/sh\nexit 1\n")
            refuse.chmod(0o755)
            self.assertEqual(site.follow(back), site.release)
            refuse.unlink()
            self.assertEqual(site.git("diff", site.base, site.follow(back)), "")


if __name__ == "__main__":
    unittest.main()
