# 网页阅读到时收卷，真实 Chromium 复现

在能读到 `c03a0c42` 的仓库根目录，准备本机已有的项目 Python、Node、Playwright 和 Chrome for Testing。把以下四个路径改为本机绝对路径。

```sh
export P=/path/to/.venv/bin/python
export PW=/path/to/node_modules/playwright
export CHROME="/path/to/Google Chrome for Testing"
sh /path/to/realweb/run.sh
```

脚本按文件白名单导出该提交到临时目录。使用仓库隔离测试运行器、合成两题卷、临时 SQLite 和独立的无界面浏览器。浏览器发出的站内请求由 Playwright 全部拦截，经标准输入输出交给 Flask 测试客户端，站外请求取消。没有打开服务器端口，没有加载本地配置。结束后移除临时导出。

倒计时来自临时库设置的真实截止时间，无浏览器假时钟。两组均先保存第 1 题 FALSE，剩余约 5 秒时改成 TRUE，随后键入第 2 题。第一组每字符间隔约 299ms，第二组约 210ms。打印的 WRITE.remaining 单位为秒，负数表示已经到时。STATE.remaining_ms 是页面当时的剩余毫秒数。

退出码 0 表示复现成功。第一组预期只保存初稿，持续显示 Saved，到时后自动交卷得 0/2。第二组预期截止前又保存了一次，自动交卷得 2/2。机器负载可能影响真实输入间隔，请同时核对最后一次输入仍在截止前，且第一组最后一次输入后不足 450ms 即达到截止时间。修复后应改成对新行为的正向测试。

到时后的收卷可能由 POST 触发，也可能先收到迟到的 PUT（409）。两者都按截止前存下的稿件结算。脚本分别核对截止前和截止后到达的请求。
