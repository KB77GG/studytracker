# 网页阅读模考的最后五秒

仅适用于 `c03a0c42`。以下是复现断言，运行成功表示已复现。请在该提交的临时隔离导出根目录执行，使用支持 Node 内置测试的环境。把 `D` 设为本目录的绝对路径。

```sh
node "$D/last-seconds.cjs"
```

脚本引用原仓库的交卷测试时钟及阅读页函数。模拟草稿已读取、网络正常，把测试时钟步长改为 50ms。第 1 题先存 FALSE，收到 200，剩余 5 秒改为 TRUE，接着每 300ms 输入第 2 题的一个字符。余 2 秒和到时都显示 Saved，但唯一的 PUT 仍是 FALSE。TRUE 和第 2 题只出现在到时的 POST 中。

若还要核对计分，请在一次性导出中使用仓库隔离运行器。将 `P` 设为已配好项目依赖的 Python 绝对路径。

```sh
cp "$D/last-seconds.cjs" "$D/test_last_seconds.py" tests/
"$P" -IB docs/reviews/practice-web-batch1-20261126/run_tests.py tests.test_last_seconds.LastSecondsProbe
```

两项都用合成两题卷，回放上面输出的请求体。相同交卷数据提前送达得 2/2，到时送达得 0/2。此处用测试夹具推进后台截止时间，没有把浏览器模拟与后台说成一次端到端实测。修复建议是输入后立即撤下 Saved，并给持续输入时的送存设置最长间隔，越接近截止时间越快保存。保留服务器按实际到达时间裁定的规则。
