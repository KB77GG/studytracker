# 词汇反馈修复已部署（2026-11-28）

用户明确要求先上线已修好版本，停止新增中文尾字/同义表达容错。本次按既有完整义项规则发布；“合理/合理的”等进一步放宽没有加入。本报告之前的局部/扩审/complete-fix报告是历史验证事实，最终发布结果以本目录为准。

产品提交9d1387d3；合并origin/main@b71c85b3（含已部署的刷题批2）后，发布提交为`f2ed254d11bfbcbcd56ca3d2ef9c178ed9013886`。13词汇产品文件及5测试文件与complete-fix已验SHA一致，只有CI整合双方步骤；两交接冲突保留双方条目。19源清单在source-manifest.json、13产品清单在product-manifest.json。

生产只读预检17/17通过：业务HEAD695f84d6，tracked clean、active/running、单worker、gthread6/5002；网页词汇仍开放，匿名入口/state返回401 identity_missing/no-store。没有变更开关、写学生记录或调用生产POST。

整合验证命令（实施树）：
```
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/run_checks.py py313
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/run_checks.py py310
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/run_checks.py node
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/release/final_static.py
```
整合后Python3.13/3.10各652主回归+20日期+69导航/刷题+27旧听写全部通过；精确命令/退出码在各*-commands.json及日志。本地与分支CI通过后已正式部署。Python3.10主套件使用旧datetime.UTC兼容入口，其他独立套件按其原生入口。Node243/243、退出探针9/9、拼写guard退出0；12静态检查通过。

首轮增加导航模块时误放普通unittest流程，缺少该模块明确要求的私有SQLite建表；另外本机非UTC时间让旧dictation_review.datetime.now()再经local_date产生次日任务。已保留first-harness-py313/py310失败日志，改为原有private-DB runner，独立听写套件以CI同款TZ=UTC执行，产品规则与断言没有修改。修正运行环境后两版本全部通过，产品代码与断言未改；分支CI已通过。

完整git diff --check会报告原始失败日志、main自带patch文本的尾空格；原始证据不改写，产品/测试/CI/两交接限定路径检查通过。不能声称整个历史证据树无尾空格。未完成的meaning-variants/material探查仅留本机，不随本次发布；不包含产品修改。

浏览器/IME/原生缩放/手机互切未新增验收。上轮最终真实HTTP丢回包验证与当前13产品SHA一致，但不能冒称浏览器实测。中文自由表达仍有完整列义限制，历史已保存成绩不重评。部署后应刷新网页以重新取得脚本；以公网6脚本SHA验证资源已更新。

## 实际发布结果

- `f2ed254d11bfbcbcd56ca3d2ef9c178ed9013886` 已推任务分支及main；使用普通fast-forward，无force push，没有在旧资料树切分支或提交。
- [分支CI 46161434783](https://github.com/KB77GG/studytracker/actions/runs/46161434783) overall success，test/account-provisioning/task-planner全部success；advisory lint仍失败，沿仓库现有continue-on-error，不称全仓lint干净。
- [Deploy 46162013488](https://github.com/KB77GG/studytracker/actions/runs/46162013488) success，生产于 **2026-11-28 23:51:31 CST** 启动新版本。
- [main CI 46162013385](https://github.com/KB77GG/studytracker/actions/runs/46162013385) 同一业务SHA overall success，三个业务job全部成功；advisory lint仍为非阻断failure。
- 只读生产后验 **48/48**：HEAD一致、tracked clean、active/running、NRestarts0，实际1worker，配置gthread/threads6/5002；13产品文件和公网6个JS的SHA与候选一致。现有目录、写作/后台门禁保持；词汇页面和state匿名401 identity_missing/no-store，已开启状态保留。未改.env或开关，未手工更改历史学习记录，没有生产POST、学生会话或数据库读取/写入。
- 精确SSH stdin源码/参数/退出码在production-postdeploy-command.json，结果在production-postdeploy.json。预检17/17保留。以部署脚本正常应用代码并重启服务为本轮生产变更，没有另起worker/本地模型或微信前端发布。

现在刷新网页即可重新获取静态脚本；当前仍是完整列义判分，“合理/合理的”宽容度没有因本轮发布自动加入。真实浏览器/IME/原生缩放/手机互切仍未新增验收，完全禁Storage跨整页刷新不能保留本地反馈的限制保持。

收尾证据与规范交接通过独立`[skip ci]`文档提交同步任务分支/main，避免重复部署；生产业务HEAD保持上述f2ed254d。暂停的`meaning-variants/material/probe.py`与`result.json`仅本机未跟踪，属于未完成材料研究，不是未部署的产品代码。旧资料树/联合树只镜像两交接，业务/既有脏改动保留。
