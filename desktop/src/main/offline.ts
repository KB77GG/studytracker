import { entry } from './policy';

// Only a validated numeric loopback origin goes into the fixed retry link.
// No IPC, local file access, failed request parameters or form resubmission.
export function offlinePage(origin: string): string {
  const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'">
    <title>连接中断</title>
    <style>
      body{display:grid;place-items:center;min-height:100vh;margin:0;background:#f5f8f7;
        font:16px/1.6 system-ui;color:#193331;text-align:center}
      small{color:#006e67;font-weight:600;letter-spacing:.06em}
      h1{font-size:26px;margin:16px 0 4px}
      p{margin:0 0 26px;color:#536765}
      a{display:inline-block;background:#006e67;color:white;font-weight:600;
        text-decoration:none;border-radius:10px;padding:10px 28px}
    </style><main><small>Sage Path Lab · 隔离测试版</small>
    <h1>暂时无法连接学习桌</h1><p>请确认本机测试服务已启动，再试一次。</p>
    <a id="retry" href="${origin}${entry}">重试</a></main></html>`;
  return 'data:text/html;charset=utf-8,' + encodeURIComponent(html);
}
