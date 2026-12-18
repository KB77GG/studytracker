#!/bin/bash
# Local, synthetic Mac Chrome restarts. No install or Launch Services registration.
set -euo pipefail
[[ "$(uname -s)" == Darwin ]]
P="${PRACTICE_PYTHON:-$PWD/.venv/bin/python}"
[[ "$P" == /* && -x "$P" ]]
J=docs/reviews/student-practice-w5-20261218
export NODE_PATH="${NODE_PATH:-$PWD/node_modules}"
X="$(mktemp -d "${TMPDIR:-/tmp}/w5-cold.XXXXXXXX")"
trap 'rm -rf -- "$X"' EXIT
mkdir -m 700 "$X/base"
git archive 5359d30684f93561e55c3f60358030ee342244c3 | tar -xf - -C "$X/base"
[[ ! -e "$X/base/.env" && ! -e "$X/base/app.db" ]]
cat > "$X/cold.cjs" <<'ENDJS'
// Append in a disposable archive only. Never install or register a desktop icon.
async function restartChecks(home) {
  await state({});
  const dir=path.join(home,'cold-profile');
  let submits=0;
  for(let n=0;n<3;n++) {
    const shell=await chromium.launchPersistentContext(dir,{
      channel:'chrome',args:['--no-first-run','--disable-background-networking',
      '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1','--app='+boot.origin+start],
      env:{...process.env,HOME:home,CFFIXED_USER_HOME:home},
      headless:true,baseURL:boot.origin,viewport:null,timeout:15000
    });
    try {
      await shell.route('**/*',r=>new URL(r.request().url()).origin===boot.origin?r.continue():r.abort());
      shell.on('request',r=>{if(new URL(r.url()).pathname.endsWith('/submit') && r.method()==='POST') submits++;});
      shell.setDefaultTimeout(9500);
      const matching=p=>p.url().startsWith(boot.origin);
      const page=shell.pages().find(matching)||await shell.waitForEvent('page',{predicate:matching});
      await page.locator('#username,#content[aria-busy=false]').first().waitFor();
      const loginNeeded=await page.locator('#username').isVisible();
      if(loginNeeded){
        await page.fill('#username','w4_a');
        await page.fill('#password',boot.password);
        await page.locator('button.primary').click();
      }
      await desk(page);
      assert.equal(new URL(page.url()).pathname,start);
      assert.ok(await page.evaluate(()=>matchMedia('(display-mode: standalone)').matches));
      log('COLD_START',n+1,'relogin',loginNeeded,'standalone',true);
      await page.locator('[data-route=words]').click();
      await page.getByText('我的生词').waitFor();
      await page.locator('[data-route=mock]').click();
      await page.getByText('暂无雅思模考场次').waitFor();
      await page.locator('[data-route=home]').click();
      await desk(page);
      const read=page.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/submission'));
      await page.locator('[data-task-id]').first().click();
      assert.equal((await read).status(),200);
      const box=page.locator('input.answer-unit[data-kind=text]').first();
      await box.waitFor();
      await page.waitForFunction(()=>!document.querySelector('#taskCheckBanner').classList.contains('visible'));
      const expected=n===0?'':'synthetic-'+n;
      assert.equal((await box.inputValue())===expected,true);
      log('DRAFT',n+1,n===0?'empty':'restored','paper standalone',await page.evaluate(()=>matchMedia('(display-mode: standalone)').matches));
      if(n<2){
        await box.fill('synthetic-'+(n+1));
        await page.waitForTimeout(1300);
      }
      assert.equal(submits,0);
    } finally {await shell.close();}
  }
  log('PASS full Chrome restarts, saved draft and zero unrequested submits');
}
ENDJS
cd "$X/base"
"$P" -B - "$J" "$X" <<'PY'
import sys
from pathlib import Path
folder=Path(sys.argv[1])
s=(folder/'browser.cjs').read_text()
assert s.count('await realInstall();await appWindow(home);')==1
s=s.replace('await realInstall();await appWindow(home);','await restartChecks(home);')
(folder/'cold.cjs').write_text(s+'\n'+(Path(sys.argv[2])/'cold.cjs').read_text())
(folder/'cold.py').write_text((folder/'run.py').read_text().replace('"browser.cjs"', '"cold.cjs"'))
PY
env -i PATH="$PATH" HOME="$HOME" LANG=en_US.UTF-8 TZ=UTC NODE_PATH="$NODE_PATH" "$P" -B "$J/cold.py" install >"$X/cold.log" 2>&1 || { echo 'Chrome check failed';exit 1; }
cat "$X/cold.log" |cut -c1-140
grep -q '^PASS full Chrome restarts' "$X/cold.log"
