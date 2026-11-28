# 网页词汇反馈问题：修复及发布记录

> **发布更新（2026-11-28）**：修复已随 `f2ed254d` 部署，生产48/48只读核验通过，词汇入口保持开启。当前状态及中文规则边界以 [发布记录](release/README.md) 为准；下面保留当时的本机/审计验证记录。

> **当前状态（2026-11-28）**：原反馈及扩审确认缺陷已完成本机修复和验证，详见 [完整修复报告](complete-fix/README.md)。下面保留此前局部修复记录，其“仍待修复/恢复不支持”等描述仅适用于当时版本；当前补丁尚未提交、推送或部署。

> **后续扩审更新（2026-11-28）**：下面是上一轮局部搭配修复的记录。用户要求排查同类问题后，另确认中文判分、订正格式、重放反馈、题干显示等缺陷，含影响正式首答的 P1；详见 [扩展审计](extended-audit/README.md)。此前测试通过不代表整套解答逻辑可放行，局部补丁尚未发布；扩审发现仍待修复。

实施树 `/private/tmp/studytracker-web-vocabulary-feedback-20261128`，分支 `codex/web-vocabulary-feedback-20261128`，从本轮fetch后的 `origin/main@9c211ee807fa1084017cbf8e8a05c1c9fe95de77` 新建；没有在旧Mac资料树或并行批2树上开发。本轮只收到检查问题的要求，未新增commit/push/deploy。

## 两个表现与同一条错误链

1. **正确答案留空**：搭配选择题后端保存正确选项ID，揭示值为原选项标签（如`impose a ____`）。网页原样显示为“正确答案”，没有把目标词补回。截图与代码一致。
2. **正确单词第一次被拒，第二次放行**：订正页改用输入框，但旧前端只会将“整条带下划线的标签”转换为选项ID。输入`intensive`、`portrait`、`removal`、`penalty`这些正确单词均未转换，于是被判错。第二遍仍判错，只是达到2次订正上限，后端标为待复习并放行；旧前端没有说明而直接跳到下题。这不是同一答案的随机判分，也不是第二遍真正判对。

`reproduce_collocation.py`用固定9c211ee8的实际JS、真实题目生成器/判分和订正策略复现四例；修复后再使用当前JS复验。`baseline-reproduction.json`四例第一遍false、第二遍仍false且exhausted，`current-reproduction.json`四例第一遍即true。

录屏180和182拍到第二遍后前进；181末帧仍在portrait第二遍输入框，没有拍到提交后结果。三段开头已经在“不计分”的订正页，不足以确认另一种“首答提交后无人操作自动跳题”。首答反馈代码与回归验证均保持反馈页；本轮确证并修复的是答案行留空、订正误判及耗尽后无说明推进。详见`media-observations.md`。原视频/照片及提取帧未复制到仓库。

## 修复边界

产品只改5文件：

- `services/practice_vocabulary_web.py`：安全保留题目生成器已有的`kind`，使前端区分搭配选择和词义选择；没有增加未作答答案。
- `static/js/practice_vocabulary_core.js`：已揭示的搭配订正接受目标词、完整正确搭配及旧挖空标签；只映射至已揭示正确选项ID，错误词和错误搭配不映射。首答`answerValue()`保持原样。统一完整搭配展示，兼容kind/context_kind。
- `static/js/practice_vocabulary_render.js`、`practice_vocabulary_render_details.js`：完整显示正确搭配并提示输入要求；显示订正耗尽的明确结果。
- `static/js/practice_vocabulary_page.js`：两次订正仍错时停留反馈页，展示正确答案/待复习状态，独立点击或按键继续才推进，任务和自主复习行为一致。

共享题目生成、首答判分、订正上限、重测/复习安排、计时、身份和数据库结构未改。没有修改真实学生的历史记录；订正本身不计首答分。已有错误订正/待复习标记没有批量更改。若后续要求校正某人的记录，须先唯一定位并单独复核，不得用合成复现推断其历史分数。

## 验证

在实施树分别执行：

```sh
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/run_checks.py py313
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/run_checks.py py310
/Users/zhouxin/Desktop/studytracker/.venv/bin/python docs/reviews/web-vocabulary-feedback-20261128/run_checks.py node
```

- Python3.13：579 unittest +20日期pytest +57批1私有SQLite回归，全通过。
- Python3.10：同样579+20+57通过；579大套件沿用已审的旧测试datetime.UTC兼容入口，不能写成无兼容。新增反馈+现有web呈现/路由46项另用**原生3.10**直接unittest运行，全部通过；独立审查13项也原生3.10通过。
- Node206/206；独立退出9/9、拼写guard退出0。
- 5个新增Python测试跨真实builder→web sanitizer→实际Node correctionValue→HTTP路由→SQLite，涵盖四例组任务/自主复习、刷新订正、首答记录不变、正确词第一遍通过、错误词两遍仍错、六词组经过5题间隔的真实重测不泄露答案。新增Node用例验证完整显示、错误映射拒绝、首答反馈停留、耗尽停留和独立继续、服务端重放答案优先。
- 产品/测试定向Ruff、Python3.10原生编译、4个JS语法及diff检查通过；7文件manifest与验证完版本一致。独立审查无阻断问题，见`independent-review.md`。

所有精确argv/cwd/退出码/原日志在本目录。新增测试修复前失败保留：Node40项中5失败、Python4项因kind缺失失败；中间Python测试错误假设单词组会立即再测，已改为六词真实调度，并保留失败日志。不把中间失败删掉或宣称从未失败。现有套件仍有datetime弃用、合成JWT短key及SQLite资源warning，无测试失败。

## 线上只读核对与未验证项

`production-readonly-state.json`确认生产仍 `efeac80c468cc47a6347d6136b6736c1ddbd0996`，flag=true、active/running、1worker、NRestarts0；此修复尚未上线。公网与5002登录/刷题页200，词汇匿名页面/state为401 identity_missing，门禁正确。没有重启、改配置或生产写入。

仅对用户给定姓名尝试了mode=ro + query_only的唯一身份查询，未取得唯一匹配即停止，没有据此读取/修改该人的学习历史。因此本报告的判分复现是脱敏合成证据，不声称确认其具体历史记录。后续不得把该生个人信息写入交接。

公网静态JS HEAD为200/Cache-Control:no-cache，部署后刷新应重新校验脚本。Mac Python默认urllib证书链检查曾失败，系统curl正常校验通过，未禁用证书校验；没有将此环境现象作为生产TLS故障。

没有新增真实浏览器/Windows输入法实测，不能将Node/HTTP测试写成电脑端手工验收。若订正回包已保存但丢失后整页刷新，旧恢复机制可能直接恢复服务器最新位置；本次不增加跨刷新持久反馈确认门禁。

## 交接与发布状态

本树开工clean；本轮5产品+1既有Node测试+2交接为8M，新Python测试和本报告目录为2顶层U，0staged。旧资料树`/Users/zhouxin/Desktop/studytracker`仍main@6ded77d2原8M/27顶层U；联合树`/private/tmp/studytracker-practice-web-joint-release-20261127`仍9c211ee8原2M/1顶层U；本轮这两树只追加交接镜像。并行批2树没有改动，批2仍是另一项未发布工作。

代码、测试、报告和本轮交接全部仅本机，未commit/push/deploy；小程序没有上传/提审/发布。下一步：用户授权发布后，先核对最新main和当前manifest，在本修复分支提交推送、等CI通过，再合main按标准部署；开关保持true。部署后核对新JS SHA并刷新验证四词、错误耗尽反馈。不要自动改旧学习记录或合并批2。
