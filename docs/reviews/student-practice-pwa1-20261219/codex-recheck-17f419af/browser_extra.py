"""Functional checks for the PWA-1.1 candidate, run only from an isolated checkout.
Use after the regular selfcheck. No real accounts or external sites.
"""

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT / "docs/reviews/student-practice-pwa1-20261219"))
import pwa1_browser as b


def inject(src, anchor, additions):
    assert src.count(anchor) == 1, anchor
    return src.replace(anchor, additions + "\n" + anchor)


def main(out, engine):
    if out.exists() or out.is_relative_to(ROOT):
        raise SystemExit("Use a fresh directory outside the repository")
    if engine not in ("webkit", "chromium"):
        raise SystemExit("Expected webkit or chromium")
    src = b.DRIVER.read_text()
    src = inject(
        src,
        "  const score = result.body.practice_result;",
        """
  const studentScore=detail.body.task[kind+'_test_result'];
  assert.ok(studentScore, 'student result exists');
  assert.strictEqual(studentScore.correct_count,stored.correct_count,'student correct');
  assert.strictEqual(studentScore.total_count,stored.total_count,'student total');
  assert.strictEqual(studentScore.attempt_count,attempts.length,'student attempts');
  assert.deepEqual(studentScore.wrong_numbers,JSON.parse(stored.wrong_numbers_json||'[]'),'student ordered errors');
""",
    )
    src = inject(
        src,
        "    // Leave the section by the page's own exit (Back is caught by the exam page on purpose).",
        """
    const priorTime=await clockSeconds(page);
    const priorPath=new URL(page.url()).pathname;
    await page.reload();
    await field(9).waitFor();
    const postTime=await clockSeconds(page);
    assert.ok(priorTime>=postTime && postTime>0,'timer did not reset on reload');
    assert.ok(new URL(page.url()).pathname===priorPath, 'reading session after refresh');
    for(const [num, expected] of Object.entries(typed)) {
      assert.ok(await field(+num).inputValue()===expected,'reader answers survive refresh');
    }
    assert.equal((await db('mock_sessions',{exam:boot.exam.id})).length,before,'refresh did not add session');
""",
    )
    with tempfile.TemporaryDirectory(prefix="extra-reading-") as temp:
        b.DRIVER = Path(temp) / "driver.cjs"
        b.DRIVER.write_text(src)
        only = "S3,S8,S9,S10,S11,S12"
        rc = b.standalone(SimpleNamespace(out=out, engine=engine, only=only))
        rows = [
            json.loads(line)
            for line in (out / f"browser-{engine}.progress.jsonl").read_text().splitlines()
        ]
        assert [r["id"] for r in rows] == only.split(",")
        return rc


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), sys.argv[2]))
