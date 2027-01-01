'use strict';
// In-process Flask release templates, no server, no real login or network.
const {chromium} = require('playwright');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const pages = JSON.parse(execFileSync(process.env.GALLERY_PYTHON || '.venv/bin/python', [
  '-IB', '-c', `
import runpy, json
fixture = runpy.run_path('tests/test_desktop_remember.py')['DesktopRememberTest']()
fixture.setUp()
try:
    print(json.dumps(dict(personal=fixture.home().text, rejected=fixture.post(who="student2").text)))
finally:
    fixture.doCleanups()
`,
]));

(async () => {
  const browser = await chromium.launch({executablePath:process.env.GALLERY_CHROMIUM});
  try {
    const page = await browser.newPage({reducedMotion:'reduce', serviceWorkers:'block'});
    const origin = 'http://127.0.0.1:52410';
    let body;
    await page.route('**/*', route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname === '/practice/desktop/') return route.fulfill({contentType:'text/html',body});
      if (/^\/static\/(css|js|brand)\/[a-zA-Z0-9_/-]+\.(css|js|svg|woff2|png)$/.test(url.pathname))
        return route.fulfill({path:'.'+url.pathname});
      return route.abort();
    });
    for (const [width,height] of [[1280,840], [1024,700], [768,600]]) {
      await page.setViewportSize({width,height});
      for (const [view,html] of Object.entries(pages)) {
        body=html;
        await page.goto(origin+'/practice/desktop/');
        await page.evaluate(()=>document.fonts.ready);
        const choice=page.getByRole('checkbox',{name:'在这台个人电脑上保持登录 7 天'});
        assert.equal(await choice.isChecked(),false);
        assert.match(await page.innerText('.account-note'),/共用电脑请勿勾选/);
        assert.equal(await page.locator('[role=alert]').count(),view==='rejected'?1:0);
        assert(await page.evaluate(()=>{
          const doc=document.documentElement;
          const boxes=['#password','.keep-login','.primary','.account-note']
            .map(s=>document.querySelector(s).getBoundingClientRect());
          return doc.scrollWidth<=innerWidth && doc.scrollHeight<=innerHeight && boxes.every((box,i)=>
            box.width>0 && box.height>0 && box.top>=(i ? boxes[i-1].bottom : 0) && box.bottom<=innerHeight);
        }));
        await choice.press('Space');
        assert.equal(await choice.isChecked(),true);
        assert.equal(await choice.evaluate(el=>new FormData(el.form).get('keep_login')),'1');
        if (process.env.GALLERY_PICTURES)
          await page.screenshot({path:process.env.GALLERY_PICTURES+'/'+view+'-'+width+'.png'});
        console.log(view,width,height);
      }
    }
  } finally { await browser.close(); }
})().catch(e=>{console.error(e); process.exitCode=1;});
