import { entry, serviceOrigin } from './policy';

const notices = {
  connection: ['暂时无法连接学习桌', '请检查网络后重试。仍然无法连接时，请联系老师。'],
  disabled: ['学习桌暂未开放', '请等老师通知后再登录。'],
  incompatible: ['学习桌版本不匹配', '请联系老师确认要使用的版本。'],
  recovery: ['页面意外关闭', '请重新打开学习桌，再从作业列表继续练习。'],
};
export type Failure = keyof typeof notices;

// Only fixed local text and one destination. No request data, IPC, storage,
// scripts or external assets are available on a connection failure.
export function offlinePage(origin: string, signingOut = false, reason: Failure = 'connection'): string {
  const [heading, explanation] = notices[reason];
  const trial = origin !== serviceOrigin;
  const message = trial && reason === 'connection'
    ? '试用版需要在这台电脑上启动配套服务。请联系老师确认后重试。' : explanation;
  const exit = '尚未确认退出账号。请重试退出，看到登录页后再把电脑交给下一位同学。';
  const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
    <title>${heading}</title>
    <style>
      body{margin:0;min-height:100svh;display:grid;place-items:center;color:#fbf4e6;
        background:radial-gradient(ellipse at 85% 8%,#293654,transparent 63%),#0b1220;
        font:16px/1.75 system-ui,sans-serif}
      main{width:min(82vw,32rem);padding:clamp(28px,8vh,88px) 0}
      b{font:clamp(34px,6vw,52px)/1.15 Georgia,serif;letter-spacing:-.04em}
      small{display:block;color:#dbbb85;letter-spacing:.1em;margin-top:12px}
      h1{font:600 clamp(24px,4vw,34px)/1.45 "Songti SC",serif;
        margin:28px 0 10px;border-top:1px solid #806f54;padding-top:28px}
      p{color:#e0dcd5;margin:0 0 28px;text-wrap:pretty}
      a{display:inline-block;background:#fbf4e6;color:#1c2440;font-weight:600;
        text-decoration:none;border-radius:99px;padding:11px 26px}
      a:hover{background:#dbbb85}
      a:focus-visible{outline:3px solid #efca87;outline-offset:5px}
    </style><main data-reason="${reason}"><b lang="en">Sage <i>Path</i></b><small>${trial ? '学习桌 · 试用版' : '学习桌'}</small>
    <h1>${heading}</h1>
    <p>${signingOut ? exit : message}</p>
    <a id="retry" href="${origin}${entry}${signingOut ? 'logout' : ''}">${signingOut ? '重试退出账号' : '重试'}</a>
    </main></html>`;
  return 'data:text/html;charset=utf-8,' + encodeURIComponent(html);
}
