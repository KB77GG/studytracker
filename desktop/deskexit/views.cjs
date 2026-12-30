'use strict';
const assert=require('node:assert/strict');
const {entry,out,origin}=require('./session.cjs');

const html=(body,csp)=>({body,status:200,headers:{'Content-Type':'text/html; charset=utf-8',
  'Cache-Control':'private, no-store',...(csp?{'Content-Security-Policy':csp}:{})}});

function views(lang) {
  assert(['zh','en'].includes(lang));
  const t=(zh,en)=>lang==='en'?en:zh;
  const screen=(id,title,copy,actions='',go=false)=>`<!doctype html>
<html lang="${t('zh-CN','en')}"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
${go?'<meta http-equiv="refresh" content="0; url='+entry+'">':''}
<link rel="stylesheet" href="/exit.css"><title>${title} · Sage Path</title>
<body class="standalone"><main id="${id}"><small>Sage Path · ${t('本机隔离演练','Local demo')}</small>
<h1>${title}</h1><p role="status">${copy}</p>${actions}</main></body></html>`;
  const prompt=(title,copy,action)=>html(screen('exitGate',title,copy,
    '<a id="exitRetry" href="'+out+'">'+action+'</a>'));
  return {
    guest(choice) {
      assert.match(choice,/^[0-9a-f]{32}$/);
      return screen('welcome',t('选择样例学员','Choose a sample student'),
        t('只使用合成资料，试选不会交卷。换人前请先退出账号。',
          'Local reading demo. No submissions. Sign out before switching students.'),
        `<form method="post" action="/login" autocomplete="off">
        <input type="hidden" name="choice" value="${choice}">
        <button id="loginA" name="sample" value="a">${t('学员甲','Student A')}</button>
        <button id="loginB" name="sample" value="b">${t('学员乙','Student B')}</button></form><script src="/exit.js" data-guest></script>`);
    },
    blocked:()=>prompt(t('访问已暂停','Access paused'),
      t('登录状态或准入已变化。请先确认当前账号已退出。','Access changed. Sign out before switching students.'),
      t('退出当前账号','Sign out of this account')),
    uncertain:()=>prompt(t('最后的修改未确认','Last change unconfirmed'),
      t('关窗后不会自动重发修改。退出后，请原学员重新登录核对进度。',
        'Closing the window did not retry your change. Sign back in to check your progress.'),
      t('知晓风险，仍要退出','Sign out anyway')),
    retry(raw) {
      const page=decodeURIComponent(raw.slice(raw.indexOf(',')+1));
      assert.deepEqual([...page.matchAll(/href="([^"]+)"/g)].map(m=>m[1]),[origin+out]);
      if (lang==='en') return prompt('Sign-out not confirmed',
        'Restore the local connection and try again. Wait for the sign-in screen before handing over.',
        'Retry sign-out');
      return html(page.replace('<main ','<main id="exitGate" ').replace('id="retry"','id="exitRetry"')
        .replace('href="'+origin+out+'"','href="'+out+'"'));
    },
    exam(atEntry,locked) {
      if (locked) return html(screen('examGate',t('考试交接受阻','Exam handoff blocked'),
        t('原生退出仍在等待确认。请联系监考老师。','Sign-out is still pending. Contact the proctor.')));
      return html(screen('examGate',t('考试入口接管','Exam takes priority'),
        t('学习与退出已暂停。本次演练不进入考场。','Study and sign-out paused. This demo stops before the exam.'),'',!atEntry));
    }
  };
}
module.exports={views,html};
