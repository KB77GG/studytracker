# 真实 HTTP 回包丢失与控制器恢复集成

仅本机 disposable fixture；没有浏览器引擎、computer use、生产访问、真实学生或外部网络操作。使用实际 `Core / Page / Client / Recovery / Timing`、Node fetch、内存 cookie jar，对根 agent 启动的 Flask + 内存 SQLite 发真实 HTTP 请求。UI/View/Events 用 stub，不伪称 DOM、中文输入法或视觉验收。

## 执行

根 agent 在 `127.0.0.1:5117` 运行：

```sh
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/complete-fix/browser/serve.py
```

另在实施树执行：

```sh
node docs/reviews/web-vocabulary-feedback-20261128/complete-fix/network/socket_drop.js
```

必须用全新 disposable fixture，`drop` 任务尚未正式作答。脚本限制 host 为 `127.0.0.1`，并断言 `/__qa/stats` 的 `synthetic_only=true`；不会自动重置或修改生产数据。原始 source fixture 由 root 管理，脚本没有停止/重启它。

## 实际结果

`socket-drop-result.json` 记录成功断言、脱敏请求 trace 与状态转换：

1. 真实选择题首答错误保存，正式记录净增 1。
2. 第一次订正错误正常返回；第二次订正已提交后，服务端真实 `socket.shutdown/close` 使初次响应丢失；Client 用同一个 attempt ID 自动重试，再次被服务端关闭响应。不是模拟 503，也不是前端随手抛错。
3. 两次网络失败后进入 `save_failed`；SQLite 的订正次数仍为 2，首答仍 false，正式记录未增加。
4. 新 Page 用原 sessionStorage 启动，真实 `state → recover` 返回原题反馈，显示完整 `intensive training/care/study` 与实际保存的错拼 `inntensive`；恢复前不结算。
5. 再新建 Page 模拟第二次刷新，只读 state 后恢复 receipt，仍停在耗尽反馈。
6. 明确继续后才 `sync → settle`，结算请求一次；正式记录仍净增 1，订正次数仍 2；结果页再刷新没有第二次结算。

cookie、bootstrap CSRF、身份 key 只在内存，没有写入报告。对“完整正确答案”的断言使用实际 `Core.displayAnswer` 和 controller model，View 是 stub；页面排版、DOM 实际显示和 IME 不在本测试范围。

独审的 Storage fallback 与 pending journal race 修复后，root 重置了 5117 的独立 fixture，本 probe **已在最终产品版本重新运行并再次通过**。最新 `socket-drop-result.json` 含执行起止时间和实际加载的 5 个 JS 模块 SHA；首次运行保留为 `socket-drop-before-storage.json`。拒绝 storage 与竞态额外由 core + timing **78/78** 及独立 actual Page/Client probe 覆盖。
