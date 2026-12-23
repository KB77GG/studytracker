# 作废重复场次的三组复现

在能读到 `5b7820ec` 的仓库根目录执行，使用带项目依赖的本机 Python。

```sh
P=/path/to/.venv/bin/python sh /path/to/dupproof/run.sh
```

脚本只在新建的临时目录中运行。使用仓库已有的隔离运行器及重复场次测试夹具生成合成试卷、模拟学生和教师、私有 SQLite。不开服务器端口，退出后清理临时目录。通过表示在该提交上复现了下述行为。课堂口令未设置的提示与本测试无关。

1. `test_changed_back` 在教师打开面板后，待作废场次的原答案 TRUE 改为 FALSE 再改回 TRUE。两次保存均成功，最近作答时间也有更新。原面板仍能作废该场。建议按保存版本检查。
2. `test_arrived_before_void` 用两个测试客户端和线程控制先后次序。学生的保存请求先到，在尝试获取数据库写入权前短暂停顿。老师的作废请求后到、先成功，学生保存返回 409 duplicate。暂停只改变调度，不替换业务结果。建议让已经到达的保存先完成，随后要求教师重新核对。
3. `test_writing_three_minutes_past_deadline` 完成听力、阅读并保存两篇合成作文，模拟写作已到时三分钟且未交。教师仍能作废此场，原文保留。换卷规则明确允许两分钟后操作，作废规则则写着最后一科已到时不能作废。需分别确认规则，见 `STAGE3_REPLACEMENT.md` 第 37、42 行。

全部用例还核对了被保留的场次仍为进行中。第一、二项优先核对 `services/mock_exam_duplicates.py` 的 `version`、`void` 及学生端排队处理。第三项核对 `services/mock_exam_replacement.py` 的 `over` 和 `settled`。
