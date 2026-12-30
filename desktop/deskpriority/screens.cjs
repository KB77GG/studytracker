'use strict';
const {html,views}=require('../deskexit/views.cjs');
const {entry,out}=require('../deskexit/session.cjs');

function screens(lang) {
  const t=(zh,en)=>lang==='en'?en:zh;
  const notes=t('最后的保存、保留或清除可能未确认，请稍后核对。试选不会提交，离开后需重选。',
    'Check any pending save or change to your records later. Trial answers will be cleared, never submitted.');
  const info=t('试选不会交卷。离开学习桌后请重新试选。','Trial answers are cleared on leaving the desk. Nothing is submitted.');
  function block(reason,issue=false,recheck=entry) {
    const fixed=['locked','changed','review'].includes(reason);
    const retryExit=reason==='exit';
    const messages={
      review:t('考试入口已变化。请联系监考老师确认下一步。本次演练不支持从考场交还学习桌，请勿换人。',
        'The exam entrance changed. Ask the proctor what to do next. This demo cannot return to study after an exam. Do not switch users.'),
      locked:t('退出尚未确认，无法安全进入考试。请立即联系监考老师，不要换人。',
        'Sign-out is pending. The exam cannot open safely. Contact the proctor now. Do not switch accounts.'),
      changed:t('本次登录已失效或账号已变化，已停止学习。请联系老师核对账号，不要换人。',
        'Your sign-in expired or changed. Study is paused. Ask your teacher to check the account. Do not switch users.'),
      exit:t('尚未确认退出。请检查连接，确认后再换人。不会自动重试退出。',
        'Sign-out is not confirmed. Check your connection. Do not switch users until confirmed. Sign-out will not retry automatically.'),
      unavailable:t('暂时无法核对登录与考试。请检查网络后重试。若需升级或已暂停，请联系老师。',
        'We cannot check your login and exam. Check your connection and retry. Ask your teacher if access is paused or an update is needed.'),
      exam:t('考场尚未打开。考试可能仍在计时，请立即检查连接并重试，或联系监考老师。',
        'The exam has not opened. The clock may still be running. Check your connection and retry now, or ask the proctor.')
    };
    const action=retryExit?t('确认重试退出','Retry sign-out'):t('重新核对','Check again');
    return html(`<!doctype html><html lang="${lang}"><meta charset="utf-8">
      <meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/exit.css">
      <title>Sage Path</title><body class="standalone"><main id="priorityBlocked" data-reason="${reason}">
      <small>Sage Path</small><h1>${t('已暂停','Paused')}</h1><p role="alert">${messages[reason]}</p>
      <p>${issue?notes:info}</p>${fixed?'':`<a id="priorityRetry" href="${retryExit?out:recheck}">${action}</a>`}
      </main></body></html>`);
  }
  return {...views(lang),block,notes,info};
}
module.exports={screens};
