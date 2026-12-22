> **D1.11 历史记录** · 对应交接提交 93d57d1cff00。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path D1.11 · Mac 学习桌、阅读精读、听力同义替换和单词

[主审报告](MAIN_REVIEW.md) · [复测证据](MAIN_EVIDENCE.json) · [界面评估](UI_AUDIT.md) · [76 张新旧对照](media/Sage-Path-D1.11.html)

[设计增补](VISUAL_SPEC.md) · [学习桌](screens/reading/home-1024.png) · [有模考](screens/desk/desk-1280.png) · [精读核对](screens/reading/compare-1024.png) · [听力配对](screens/listening/compare-1280.png) · [订正恢复](screens/words/restored-1024.png) · [全部合成截图](screens)

本机工作树 `/ORIGINAL_TREE/d1-11`，分支 `codex/sage-d111-desk-20261221`，无上游，HEAD `a7c7c85cb1694abe76dfc997925aad37da07b1cd`。保持稀疏检出。未提交、推送、合并、打包、签名、部署或对外发布。单独检出 HEAD 无法取得本轮工作。

## 复跑

先在本树读取目录链约定、CLAUDE、交接与日志，核对 Git。命令均从本树根执行。Node 25.6.1、TypeScript 7.1.2、Electron 45.8.2、Python 3.13.3。只使用现有离线工具。运行期间保持产品、工具、编译输出和摘要不变。各场应用串行，若 `lsof -F pc "$R/check.py"` 显示正在使用，待该场结束后再启动。

```bash
set -euo pipefail
cd /ORIGINAL_TREE/d1-11
R=docs/reviews/student-practice-w6-20261218/d1-11
B=/ORIGINAL_TREE/daily/.venv/bin
S=/ORIGINAL_TREE/d1-10
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
git status --short --branch
git log -5 --oneline
if [ ! -e desktop/node_modules ]; then cp -cR "$S/desktop/node_modules" desktop/; fi
node desktop/node_modules/typescript/bin/tsc -p desktop/tsconfig.json
node --test desktop/test/*.test.cjs "$R/states.test.cjs" tests/test_practice_desktop_*.js tests/test_practice_{reading,listening,review}_v2.js tests/test_word_study_v2.js tests/test_practice_listening_review_v2.js tests/test_review_{pairs,words,listening,reading}.js
"$B/ruff" check --no-cache "$R" services/desktop_{reading,listening}_template.py
"$B/ruff" format --check --no-cache "$R" services/desktop_{reading,listening}_template.py
bash -n "$R/run.sh"
for f in "$R"/*.cjs static/js/{desk,desk_v2,desktop_desk,desktop_review,desktop_word_view,review_reading,review_pairs,practice_vocabulary_page,practice_vocabulary_recovery,practice_vocabulary_render,word_study_v2}.js; do node --check "$f"; done
git diff --check
git diff --cached --quiet
bash "$R/run.sh" --unit
for m in desk reading listening words; do bash "$R/run.sh" "--$m"; done
bash "$R/run.sh" --words --correct
for m in desk reading listening words; do bash "$R/run.sh" "--$m" --reduced; done
"$B/python" -IB "$R/verify.py"
"$B/python" -IB "$R/manifest.py"
```

- 日常复跑不覆盖保留截图和报告。应用场次检查 `D111_PASS`、`D111_CLEAN_EXIT` 和退出码 0。单测检查 `PRIVATE_CONFIG_OK`、`OK` 和退出码 0。离线证据自检预期 `D111_EVIDENCE_OK 9 23 102 48 54`。可单独复测任一场。
- 完整重录将替换对应截图与报告。已执行 `"$B/python" -IBu "$R/record.py" desk reading listening words words-correct desk-reduced reading-reduced listening-reduced words-reduced`，之后补充二次订正及隐窗绘制等待，重录 `"$B/python" -IBu "$R/record.py" words words-correct words-reduced`。减少动效只记录实测状态，无重复截图。
- [输入清单](inherited.json) SHA-256 为 `8b0f6f1a1359af7e7acb81a58a5bd64f2eaa52351ea8ae190417c0346bf47b3e`。来源树 D1.10 的 225 个索引条目及复制的 152 份代码、测试与说明均逐项核对。初始 43 M、110 ??。最初编译输出和临时导出摘要与 D1.10 一致。当前 [pins.json](pins.json) SHA-256 为 `44dc1cc8d43b44581295fe7aa5f3dc2ef743b95feec409c673b958dfb5b3fdf5`，含 19 项产品差异，其中 12 项调整、7 项新增。独立编译摘要保持原值，临时导出 473 份文件。修改产品后须先复查范围、离线编译，再执行 `"$B/python" -IB "$R/pin.py" --write` 和重录。
- [files.json](files.json) 列出除自身外的全部变动及用途。[delta.json](delta.json) 对比输入，排除两份生成索引。主审核验和两份交接均已完成，独立复测材料见页首。仅文档证据变化时执行 `"$B/python" -IB "$R/manifest.py" --write` 后去掉 --write 校验，无需改产品摘要。

## 复测结论

| 路径 | 实测过程 |
| --- | --- |
| [学习桌](evidence-desk.json) · [减少动效](evidence-desk-reduced.json) | 临时场次实际入口显示“考前检查”。在同一页面以合成输入调用既有渲染器，另测无任务、跨日任务、已完成、已提交待批改、桌面暂不支持、长名、草稿、五种场次。跨日样例今天完成 1 / 4，往日可用和未来任务不计。独立状态测试再验相同任务 ID 去重。未在这些展示样例开考。 |
| [阅读](evidence-reading.json) · [减少动效](evidence-reading-reduced.json) | 运行真实练习，填空、保存、交卷，1 / 2。切换复盘筛选，焦点保留。定位第 2 句、输入笔记、在输入框内按键不换句。原句方向键到第 3 句，Home 到首句，返回定位句保留笔记。核对译文、收起、末句焦点、关闭清空、重新打开、返回入口。 |
| [听力](evidence-listening.json) · [减少动效](evidence-listening-reduced.json) | 播放和暂停合成 WAV，填空、多选、交卷，3 / 4。练习复盘的选词只用于自主对照。覆盖未选、题侧单选、方向键、搜索无结果及命中一行、双侧配对、核对解析、重选聚焦、同一表达、反向选短语、关闭清空和返回。 |
| [单词首答错误](evidence-words.json) · [首答正确](evidence-words-correct.json) · [减少动效](evidence-words-reduced.json) | 键盘选项、明确提交、保留反馈。错误场订正选项刷新恢复为待提交，首次订正仍错，第二次订正成功。每个错误场 1 次答题、2 次订正、1 次结算、1 次新词浏览写入。答对场没有订正写入。下一词清除订正成功提示。 |
| [独立状态测试](states.test.cjs) · [模板隔离](boundaries.py) | Node 117 项通过，含新增 13 项。覆盖两类订正的文本、单选草稿以及失败、受阻、模型更换、旧响应提示隔离。Python 临时导出 241 项，236 通过，5 项因原有准入暂停、最低版本、分端列表、小程序能力和二维码声明跳过，网络调用 0。普通网页、PWA、小程序内页面模板未引入桌面资源或根标记。 |

## 隔离、清理和适用范围

[临时环境](lab.py) 校验只读来源链及 PWA 隔离工具，仅导出允许的代码、模板和界面资源。依赖的五项界面资源在临时导出使用，未放入稀疏开发树。所有业务树 app.py 均未原地导入。仅用临时 SQLite、合成账号、合成题目和生成的 WAV，独立 HOME、资料目录、127.0.0.1 随机端口、沙箱静音不可聚焦的 Mac Electron。未使用真实题库或录音，未运行加载真题 JSON 的 test_review_pair_data.js。没有操作用户窗口、音量、系统配置、锁屏、休眠或真实扫码。

[验收驱动](driver.cjs) 对真实编译产物检查沙箱、资料路径、窗口数、焦点和渠道头。DOM 聚焦、控件激活、键盘事件及文本插入只作用于测试隐窗。1024×700 和 1280×840 窗口实测内容区 1024×668 和 1280×808。9 场共 102 组布局和操作测量，含 48 组减少动效。横向页面溢出、抽查控件溢出、头部碰撞均为 0。54 张合成截图按场景保存于 [screens](screens)。首次改稿发现侧栏过渡会短暂遮挡字标，现宽度和正文同步。隐窗首次取图曾截到单词进度动画中间帧，重录时先重绘本窗口，核对读数与宽度后截图。未修改应用进度。

刷新订正草稿曾复现选项仍在但显示“已同步”。修复后复跑可见“待提交”。最后一题自动结算曾覆盖订正提示，现只向同一模型的下一正常画面传递一次。只改桌面提示和视图，未改判分、保存调用顺序、音频门槛、API、模考或监考。未做真人前台全键盘、读屏、真实题库、Windows、iPad、系统高倍缩放、模考长测或发布环境验收。

[清理与摘要自检](verify.py) 按最终产品对应的九份匿名证据核对 23 份子进程报告。外呼尝试、微信调用或取令牌、报告缺失、临时目录及端口未清理、残留进程均为 0。临时目录由入口脚本在正常与异常退出时回收。保留 Git 忽略的本树离线依赖与编译结果便于复验。
