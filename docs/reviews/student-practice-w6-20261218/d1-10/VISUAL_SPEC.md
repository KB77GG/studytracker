> **D1.10 历史记录** · 对应交接提交 b055c22c7198。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path 桌面视觉规范 v1

学生从学习桌进入作业和模考，应能看出正在做什么、答案存在哪里、下一步能做什么。听力和阅读的正文、题号、倒计时始终放在稳定的位置。页面重绘后仍能找到刚用过的筛选项。

## 使用范围

[共享样式表](../../../../static/css/desktop_theme.css) 由桌面服务最后加载。学习桌检查专属入口，单词检查服务端 boot 数据，听读在桌面专用模板生成器中加入链接，模考使用独立模板。页面根标记是第二道边界。普通网页、PWA 和小程序不引入这份样式。模考中的样式白名单只允许 desktop_exam.css 和 desktop_theme.css。

| 页面 | 根标记和主要组件 | 应当保持的行为 |
| --- | --- | --- |
| [学习桌](screens/online/desk-1024.png) | data-desktop-home，heroGo，examSchedule | 场次、阶段和下一步同列对齐。题名允许两行，操作保持完整。当前任务和历史入口允许整页滚动。 |
| [阅读练习](screens/reading/paper-1024.png) | data-desktop-reading，spTop，spProgress，spActions | 文章与答题面板独立滚动。保留字号选择、计时、题卡和底栏。 |
| [听力练习](screens/listening/paper-1280.png) | data-desktop-listening，spPlayer，spActions | 播放状态、时间和倍速来自已有播放器。切题不重置进度。 |
| [单词](screens/words/choice-1024.png) | .pv[data-desktop-words]，pv-opt，pv-save，pv-bar | 当前选项有选中标记和内侧强调边。反馈、改正、下一步沿用原有操作和顺序。 |
| [阅读复盘](screens/reading/review-1280.png) · [听力复盘](screens/listening/review-1024.png) | spReview，data-mode，spGrade | 每次重绘只有当前筛选按钮按下。按键触发后恢复焦点，移开后去掉焦点边线。答案用标签、文字和图标区分正误。 |
| [模考](screens/online/reading-1024.png) · [回执](screens/online/receipt-1024.png) | data-desktop-exam，clock，save，notice，blocked，receipt | 时间和题号使用等宽数字。正文与工具条分开，提示进入文档流。两科成绩先于逐题回执，交替行底色便于对照。 |

## 三层 CSS 变量

首层给出颜色、字体和尺寸，第二层表达含义，第三层让组件复用同一组决定。已有视图变量在各自桌面根节点映射，不需在每个按钮重新指定颜色。

| 用途 | 基础值 | 语义或组件变量 |
| --- | --- | --- |
| 暖白页面、墨蓝正文、辅助文字 | #fffefa，#152137，#526073 | --sage-page，--sage-text，--sage-subtle |
| 主要操作、悬停、已选底色 | #006e67，#00554f，#e2f4ef | --sage-action，--sage-action-hover，--sage-selected |
| 已确认、已恢复 | #00554f 配 #e2f4ef | --sage-saved，--sage-selected |
| 待保存、断线、核验 | #8c470b 配 #fff3dc | --sage-pending，--sage-notice |
| 错误、阅读锁定 | #982929 配 #fceae7 或白色 | --sage-error，--sage-error-bg |
| 禁用 | #53615f 配 #edf0ee | --sage-disabled，--sage-disabled-bg |
| 键盘焦点 | 3 px 实线 #b47311，距离 3 px | --sage-ring，--sage-ring-gap。横向滚动区域改用内描边，避免裁切。 |
| 间距 | 4、8、12、16、24 px | --sage-1、2、3、4、6。相邻状态与标签间 4 px，按钮内部 8 / 12 px，面板间通常 16 px。 |
| 圆角 | 小标记 6、按钮 9、正文面板 13 px | --sage-status-radius，--sage-button-radius，--sage-card-radius |
| 控件高度 | 桌面主操作至少 40 px | --sage-control-min。保留原有较大的触控区和多行选项。 |

## 排版与反馈

- 中文界面用系统无衬线体并回退到苹方。常规正文 16 px，行高 1.55。状态文字 13–14 px，标题 28 px，二级标题 21 px。小窗口模考标题保留 25 px。英文长文用 Georgia 和 Times New Roman 回退。模考文章 19 px、行高 1.8，题文与复盘解析行高 1.75。普通阅读保留当前字号缩放与 1.67 行高，避免让文章重新换行。
- 主要按钮用青绿底白字，悬停用深青。选中态同时使用背景、边线和 aria-pressed 或 aria-checked。选中与焦点可同时存在。禁用保留文字可读性，阻止操作用原生 disabled 或 inert。
- 听读练习底栏显示「本机」和保存状态。未交卷草稿限本次应用运行，完全退出后清除。模考用「正在保存到服务器…」「已保存到服务器」或「已恢复服务器草稿」。已答数量只反映本页填写情况，收卷必须收到服务端回执。单词按原有保存和恢复流程展示，失败保留重试入口。
- [离线核验](screens/wake/recovering-1024.png) 明示计时是否继续、何时能答、到时采用哪份草稿。[锁定](screens/wake/locked-1280.png) 标出原因、联系监考人员和核验入口。听力只警告。阅读在有效离开返回或到时检查累计次数和时长。未满 2 秒不计。收到恢复确认再显示可继续作答。
- 沿用短状态过渡。系统请求减少动效时取消主要按钮、进度、选项、提示及学习桌的过渡与变形。正文、计时和水印不引入循环动画。验收未切换系统设置。

## 验收

按 [README](README.md) 的命令复跑。重点检查 1024×700 与 1280×840 两种窗口的可用内容区、操作边界和保存状态颜色。练习测试会输入答案、播放合成听力、查看回执、切换两个筛选项、打开错题精读或原文对照。单词测试覆盖到期复习、错误反馈、改正和新词学习。模考测试还检查冻结、重新核验、解锁与回执跳转。隐窗使用 DOM 焦点和控件激活测试，真实全键盘、读屏、长篇材料及高倍缩放仍需另测。

## 对比度核对

按 sRGB 相对亮度计算。正文对暖白 15.95∶1，辅助文字对暖白 6.35∶1，白字对青绿 6.13∶1，已保存 7.64∶1，警告 6.32∶1，错误 6.73∶1，禁用 5.64∶1，琥珀焦点边框对选中底色 3.41∶1，倒计时 9.06∶1。此表只覆盖列出的组合，不代表整站无障碍认证。

```bash
/ORIGINAL_TREE/daily/.venv/bin/python -IB - <<'PY'
def light(c):
 x=[int(c[i:i+2],16)/255 for i in [0,2,4]]
 return sum(w*(t/12.92 if t<.04045 else ((t+.055)/1.055)**2.4) for t,w in zip(x,[.2126,.7152,.0722],strict=True))
for a,b in [('152137','fffefa'),('526073','fffefa'),('ffffff','006e67'),('00554f','e2f4ef'),('8c470b','fff3dc'),('982929','fceae7'),('53615f','edf0ee'),('b47311','e2f4ef'),('ffdf9f','103f3d')]:
 l,h=sorted((light(a),light(b)));print(a,b,round((h+.05)/(l+.05),2))
PY
```
