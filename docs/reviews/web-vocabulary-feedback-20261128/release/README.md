# 词汇反馈修复发布记录（进行中）

用户明确要求先上线已修好版本，停止新增中文尾字/同义表达容错。本次按既有完整义项规则发布；“合理/合理的”等进一步放宽没有加入。本报告之前的局部/扩审/complete-fix报告是历史验证事实，最终发布结果以本目录为准。

产品提交9d1387d3；正在合并origin/main@b71c85b3（含已部署的刷题批2）。13词汇产品文件及5测试文件与complete-fix已验SHA一致，只有CI整合双方步骤；两交接冲突保留双方条目。19源清单在source-manifest.json、13产品清单在product-manifest.json。

生产只读预检17/17通过：业务HEAD695f84d6，tracked clean、active/running、单worker、gthread6/5002；网页词汇仍开放，匿名入口/state返回401 identity_missing/no-store。没有变更开关、写学生记录或调用生产POST。

整合验证命令（实施树）：
```
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/run_checks.py py313
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/run_checks.py py310
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/run_checks.py node
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/final_static.py
```
整合后Python3.13/3.10各652主回归+20日期+69导航/刷题+27旧听写全部通过；精确命令/退出码在各*-commands.json及日志。此时尚未部署。Python3.10主套件使用旧datetime.UTC兼容入口，其他独立套件按其原生入口。Node243/243、退出探针9/9、拼写guard退出0；12静态检查通过。

首轮增加导航模块时误放普通unittest流程，缺少该模块明确要求的私有SQLite建表；另外本机非UTC时间让旧dictation_review.datetime.now()再经local_date产生次日任务。已保留first-harness-py313/py310失败日志，改为原有private-DB runner，独立听写套件以CI同款TZ=UTC执行，产品规则与断言没有修改。修正运行环境后两版本全部通过，产品代码与断言未改；准备推分支CI。

完整git diff --check会报告原始失败日志、main自带patch文本的尾空格；原始证据不改写，产品/测试/CI/两交接限定路径检查通过。不能声称整个历史证据树无尾空格。未完成的meaning-variants/material探查仅留本机，不随本次发布；不包含产品修改。

浏览器/IME/原生缩放/手机互切未新增验收。上轮最终真实HTTP丢回包验证与当前13产品SHA一致，但不能冒称浏览器实测。中文自由表达仍有完整列义限制，历史已保存成绩不重评。部署后应刷新网页以重新取得脚本；以公网6脚本SHA验证资源已更新。
