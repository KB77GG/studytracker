"""Exercise a delayed task list after a synthetic exam and after ordinary logout.
Use a clean isolated checkout, an off-repository output directory and a temporary browser HOME.
"""

import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path.cwd().resolve()
sys.path.insert(0, str(ROOT / "docs/reviews/student-practice-pwa1-20261219"))
import pwa1_browser as b

CASES = """
test('X1','X','A manual retry leaves submitted scores and the review row unchanged',async()=>{
  await use('F5');
  const ctx=await context();
  let state;
  try{
    const page=await appPage(ctx,NO_NATIVE);
    await login(ctx,'a');
    const exam={exam:boot.exam.id};
    const before=await db('mock_scores',exam);
    assert.equal(before.length,1);
    assert.equal(before[0].status,'submitted');
    const rowsBefore=await db('review_counts',exam);
    const writes=writesOf(page);
    state=await holdFirstTasks(page);
    await page.goto(START);
    const retry=page.locator('#content button',{hasText:'重试'});
    await retry.waitFor({timeout:WINDOW_MS});
    const rowsFirst=await db('review_counts',exam);
    await retry.click();
    await desk(page,'a');
    assert.equal(state.requests,2);
    const rowsAfter=await db('review_counts',exam);
    const after=await db('mock_scores',exam);
    assert.ok(JSON.stringify(before)===JSON.stringify(after),'no score or answer change');
    assert.deepEqual(rowsFirst,rowsAfter,'no second review created');
    assert.equal(writes.length,0);
    guard(ctx);
    return {reviews:[rowsBefore[0].n,rowsFirst[0].n,rowsAfter[0].n],score_unchanged:true,requests:state.requests};
  } finally{if(state) await release(state);await ctx.close();}
});
test('X2','X','Retry after ordinary logout routes back to login without showing tasks',async()=>{
  await use('F5');
  const ctx=await context();
  let state;
  try {
    const page=await appPage(ctx,NO_NATIVE);
    await login(ctx,'a');
    state=await holdFirstTasks(page);
    await page.goto(START);
    const retry=page.locator('#content button',{hasText:'重试'});
    await retry.waitFor({timeout:WINDOW_MS});
    const out=await ctx.request.get('/practice/app/logout',{maxRedirects:0});
    assert.ok([302,303].includes(out.status()));
    const started=Date.now();
    await retry.click();
    await pause(1500);
    const pending=path(page)===START && await retry.isVisible();
    assert.equal((await shownTasks(page)).length,0);
    await page.waitForURL(url=>url.pathname==='/login',{timeout:65000});
    return {retry_still_visible_after_1_5s:pending,login_after_ms:Date.now()-started};
  } finally{if(state) await release(state);await ctx.close();}
});
"""


def main(out):
    if out.exists() or out.is_relative_to(ROOT):
        raise SystemExit("Expected a new directory outside checkout")
    b.QUERIES["review_counts"] = (
        "SELECT count(*) AS n FROM mock_exam_review r JOIN mock_exam_session s ON s.id=r.session_id WHERE s.exam_id=:exam"
    )
    src = b.DRIVER.read_text()
    anchor = "async function main() {"
    assert src.count(anchor) == 1
    with tempfile.TemporaryDirectory(prefix="retry-mock-") as tmp:
        b.DRIVER = Path(tmp) / "check.cjs"
        b.DRIVER.write_text(src.replace(anchor, CASES + "\n" + anchor))
        result = b.standalone(SimpleNamespace(out=out, engine="chromium", only="S8,X1,X2"))
        rows = [
            json.loads(row)
            for row in (out / "browser-chromium.progress.jsonl").read_text().splitlines()
        ]
        assert [row["id"] for row in rows] == ["S8", "X1", "X2"]
        for row in rows[1:]:
            print(row["id"], row["observed"])
        return result


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve()))
