> **D1.9 历史记录** · 对应交接提交 a2a491e97e72。原环境路径已脱敏，旧命令与摘要仅供追溯。请从[跨机交接](../d1-12/README.md)进入当前分支的复测流程。

# Sage Path · D1.9 桌面听读模考界面评估

[打开两版实机对照](media/Sage-Path-D1.9.html)，可选 9 个步骤、2 种窗口尺寸，点击任一画面可放大。共 36 张真实合成场景截图，全部嵌入本地 HTML。原始 PNG 和几何测量保存在 `/ORIGINAL_MAC/visuals/d19/{old,new}/`。页面内的分数、时间、姓名和题目仅用于自动化核对。

## 取舍

延续学习桌的暖白、墨蓝和青绿。把学生最常找的信息放在视线稳定的位置。考前明确两科顺序和时限，考试中区分本机已答与服务器确认，交卷后先看两科，再进入 80 道明细。不引入 React 和第三方运行时，保留原有独立页面与水印。桌面端新增样式和状态变化均在模考路径内。没有改造普通阅读、背词、听力练习及其他产品页面。

## 逐步观察

### 1. 学习桌 · 找到这场模考

旧版把名称和说明都放进了原给图标留出的 36 像素列。即使在 1280 像素宽的窗口里，也只读到「Sy…」和「听力…」。现在图标有独立的一列，完整场次名和科目状态排在中间。右侧直接标明下一步。

看完整名称和操作是否同时可见，键盘焦点是否清楚。 [原版](media/old/01-desk.png) · [新版](media/new/01-desk.png)

### 2. 考前检查 · 先确认时限和规则

规则、时限和设备检查挤在同一段落里，第一次参加模考的学生要逐行寻找下一步。分科显示时长，按「计时与交卷」「窗口与监考」「隐私」组织规则。设备试听单独成行。

需要能读出锁定阈值。试音通过与本人确认分开。 [原版](media/old/02-check.png) · [新版](media/new/02-check.png)

### 3. 确认开考 · 知道什么时候开始计时

原来的「登记设备并检查」和「开始听力并计时」在同一位置替换，步骤变化不够显眼。已确认的试听和承诺保持可见，设备检查通过后显示「开始听力并计时」，右侧仍可返回学习桌。

操作必须有文字，单靠颜色不足以表达是否已核验。 [原版](media/old/03-ready.png) · [新版](media/new/03-ready.png)

### 4. 听力作答 · 分清正在播放和正在查看的部分

旧版选项与音量控件分散。学生可在看其他题组时继续听音频，两个位置容易混淆。左边标明当前查看的 Part，右边显示实际播放段落。底部将已答数量配合进度条，避免把已答误解为已保存。

选中、悬停和键盘焦点应可区分。不要用持续闪动表示播放。 [原版](media/old/04-listen.png) · [新版](media/new/04-listen.png)

### 5. 科目切换 · 确认听力已经交卷

阅读准备页重复提醒接好耳机、不能重播。此时学生已经完成听力，更需要知道能否回退、阅读何时开始。科目条将听力标为已交卷，只保留阅读所需的规则和确认操作，无需再试听。

核对提示不会暗示能重新进入听力。 [原版](media/old/05-read-check.png) · [新版](media/new/05-read-check.png)

### 6. 阅读作答 · 让文章和答题位置保持稳定

文章和题目左右并列，方向正确。旧版统计主要依靠底部一行数字。保留两栏和水印，将视线集中在选中的 Passage。题区独立滚动，底部显示已答进度。

保留题内滚动和焦点标识。此处合成短文仅用于布局核对。 [原版](media/old/06-read.png) · [新版](media/new/06-read.png)

### 7. 断网重试 · 分清已答与已保存

旧版提示出现后，两个尺寸下交卷按钮下沿都超出内容区 10 像素。断线期间仍会继续计时。提示出现后，作答区给提示让出空间，底栏仍完整可见。页面说明计时继续和截止时采用的草稿。

警告必须持久可读，不以一闪而过的提示代替。 [原版](media/old/07-offline.png) · [新版](media/new/07-offline.png)

### 8. 锁定恢复 · 看懂锁定原因与处理办法

旧版锁定与普通提示用相近的视觉层级。上方同时提醒保持在窗口，容易分散注意。用深红色和标题强调锁定，写明原因、联系监考人员以及剩余时间的处理方式。「重新核验」仅查询状态。

锁定必须由服务端拒写。真实原因应同时有文字，避免只靠红色。 [原版](media/old/08-locked.png) · [新版](media/new/08-locked.png)

### 9. 交卷回执 · 先看两科，再核对每道题

原版只在首屏显示听力和综合分，必须翻过 40 行明细才看得到阅读成绩。两科分数和提交状态提至明细之前，使用分数卡可直接定位到该科的答案表。

表格需保留题号、自己的答案、参考答案和得分。 [原版](media/old/09-receipt.png) · [新版](media/new/09-receipt.png)

## 参考来源

- [React Bits · Stepper](https://reactbits.dev/components/stepper)。借鉴步骤和当前阶段的区分。已交卷的科目不做成可返回的按钮。
- [Aceternity UI · Tabs](https://ui.aceternity.com/components/tabs)。借鉴清晰的选中区。切题组时不翻动正文，减少视线重新定位。
- [Motion Primitives · Animated Background](https://motion-primitives.com/docs/animated-background)。把反馈限制在当前选择上。仅核对官网索引说明，未实测演示动画。
- [Cult UI · Dynamic Island](https://www.cult-ui.com/docs/components/dynamic-island)。同一位置承接不同状态。锁定或断线时用稳定的文字区，避免浮层挡题。
- [Animate UI · Save button / Progress](https://animate-ui.com/)。借鉴保存过程和进度反馈。服务器确认前不能显示已保存。
- [Libraries.dev · Border beam / Liquid metal](https://libraries.dev/)。考场内不采用常驻流光和液态材质。此类效果更适合以后在下载页单独试验。

React Bits 的步骤指示、Aceternity 的标签切换、Motion Primitives 的选中背景、Cult UI 的状态提示和 Animate UI 的保存过程用于评估交互选择。Libraries.dev 的持续高亮、金属质感等不适合作答区。Motion Primitives 官网直连受限，仅从其对应文档的检索摘要核对。未取用任何示例源码、组件包或外部图片。

## 色彩与可读性

| 文字或状态 | 前景 | 背景 | 对比度 |
| --- | --- | --- | --- |
| 基础正文 | `#152137` | `#fffefa` | 15.95∶1 |
| 辅助说明 | `#526073` | `#fffefa` | 6.35∶1 |
| 主要按钮 | `#ffffff` | `#006e67` | 6.13∶1 |
| 断线提示 | `#8c470b` | `#fff3dc` | 6.32∶1 |
| 锁定标题 | `#982929` | `#ffffff` | 7.82∶1 |
| 计时器 | `#ffdf9f` | `#103f3d` | 9.06∶1 |
| 焦点边线 | `#b47311` | `#ffffff` | 3.89∶1 |

以上为样式表中指定色值的相对亮度比。悬停、焦点和保存反馈采用短过渡，系统要求减少动态效果时取消过渡，倒计时和题目不做持续动画。没有切换用户的系统设置。未对所有背景组合、真实键盘切换、屏幕阅读器、长篇真题和高倍缩放作完整验收。

## 独立测量与复跑

- 学习桌标题原可用宽度均为 36 像素，现为 784 / 696 像素（大 / 小窗口）。本次标题不再溢出。考前检查与开考确认在两种窗口中完整显示，阅读准备不再重复听力设备要求。考试正文保留独立滚动，桌面选项按钮用 `aria-pressed` 表达选中。
- 在 1280 × 808 与 1024 × 668 实际内容区，断线时旧版交卷按钮下沿分别在 818 和 678，超出 10 像素。新版按钮下沿为 795 和 655，均留 13 像素，底栏下沿留 12 像素，整页没有新增纵向滚动条。复核已恢复、锁定、解锁再答及重新锁定，解除锁定后没有残留等待解锁文案。两科成绩均可见，依次点击阅读与听力，两次焦点都落在对应标题，距内容区上缘 20 像素。
- 另行用同一组题号和两条新编选项检查多选题。读屏名称包含题号、各选项字母及内容，两个选项的起始纵坐标相差 40 像素。此测试在听力初始截图之后临时渲染同一组件，测量后即移除，未参与答题或截图。
- 前期双尺寸采样的一次 D1.8 运行中，主动刷新附近出现一条监考 POST 收到 200 后报告 ERR_ABORTED，原运行按失败处理。个别截图滞后一帧，也未采用。最终驱动先等监考请求完成再刷新，额外请求重绘并等待画面稳定。D1.8、D1.9 最终对照短场均保留严格网络断言并通过，分别只收到 4 条主动停服期间的拒绝连接。两场均用 D1.8 的自编试题和四段 5 秒音轨，各 60 秒的两科完整自动收卷，锁定时拒绝写入 3 次，解锁后恢复并重锁，回执 80 行，复盘 1 份。D1.9 通过自己的隔离导出与短场种子入口加载，追加多选和焦点断言。
- 使用应用自带的 Electron 测试窗口采集，静音、不可见且不能获取前台焦点。测试切换两种窗口尺寸时未操纵其他应用。组合页面自检逐一加载了 18 组对照，验证全部 36 张图可解码、选中状态、打开与关闭大图。只保存测试应用页面，未捕获操作系统桌面。

下方脚本通过本机 [main_capture.py](media/main_capture.py) 复跑，输出目录需采用未使用的名称。脚本与静态对照页均为本机附件。更换电脑需重新准备工作树、依赖、私有导出工具与这些附件。页面内所有图像已内嵌，可离线对照。

<details><summary>逐场抓取两个版本。将 mode 分别设为 before 与 after</summary>

```bash
set -eu
cd /ORIGINAL_TREE/d1-9
# before 或 after，两次执行必须串行。使用新的输出目录，不覆盖已有报告。
mode=after
set -eu
umask 077
p=/ORIGINAL_MAC/visuals/d19
root=$(mktemp -d /private/tmp/spd17.XXXXXXXX)
cleanup() { rm -r -- "$root"; test ! -e "$root"; }
trap cleanup EXIT
mkdir "$root"/{home,temp} "$root/home"/{profile,session,logs,crashes,downloads}
python=/ORIGINAL_TREE/daily/.venv/bin/python
cd /ORIGINAL_TREE/pwa2h-nav-20261221/studytracker
env -i PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin HOME="$root/home" TMPDIR="$root/temp" LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8 GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1 PRACTICE_PYTHON="$python" "$python" -IBu "$p/main_capture.py" "$p/$mode-copy" "$mode"
cleanup
trap - EXIT
echo AUDIT_CLEAN_EXIT
```

</details>

<details><summary>本机离线对照网页交互自检。只在当前树内执行</summary>

```bash
cd /ORIGINAL_TREE/d1-9
set -eu
umask 077
here=/ORIGINAL_MAC/visuals/d19
root=$(mktemp -d /private/tmp/d19viewer.XXXXXXXX)
cleanup() { rm -r -- "$root"; test ! -e "$root"; }
trap cleanup EXIT
mkdir "$root"/{home,temp,profile}
cp "$here/Sage-Path-D1.9.html" "$root/page.html"
cat > "$root/local.cjs" <<'JS'
const {app,BrowserWindow,session}=require('electron'),path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
app.setActivationPolicy('prohibited');app.enableSandbox();app.commandLine.appendSwitch('host-resolver-rules','MAP * ~NOTFOUND');
app.on('browser-window-focus',()=>app.exit(2));
app.whenReady().then(async()=>{
 const contents=session.fromPartition('ui-report-review');
 contents.webRequest.onBeforeRequest((details,cb)=>cb({cancel:!details.url.startsWith('file:')&&!details.url.startsWith('data:')}));
 const w=new BrowserWindow({show:false,focusable:false,width:1440,height:1130,webPreferences:{session:contents,sandbox:true,contextIsolation:true,nodeIntegration:false,backgroundThrottling:false}});
 const wc=w.webContents;wc.setWindowOpenHandler(()=>({action:"deny"}));await w.loadFile(path.join(__dirname,'page.html'));
 const run=s=>wc.executeJavaScript(s);
 for(const size of [0,1])for(let i=0;i<9;i++){
    const ok=await run(`(async()=>{const id=x=>document.getElementById(x);id("size").children[${size}].click();id('steps').children[${i}].click();const both=[id('old'),id('new')];await Promise.all(both.map(m=>m.decode()));return both.every(m=>m.naturalWidth>=1024)&&id("title").textContent.length>0&&document.documentElement.scrollWidth<=innerWidth&&document.querySelectorAll("button[aria-pressed=true]").length===2;})()`);
    assert(ok);if(size===0&&i===1){await new Promise(resolve=>setTimeout(resolve,280));fs.writeFileSync(path.join(__dirname,'audit.png'),(await wc.capturePage()).toPNG())}
 }
 assert(await run(`(()=>{const z=document.getElementById("zoom");document.getElementById('new').click();const a=z.open;document.getElementById('close').click();return a&&!z.open})()`));
 assert(!w.isVisible()&&!w.isFocused());console.log('D19_VIEWER_OK 18 comparisons 36 frames zoom close no focus');app.quit()
}).catch(e=>{console.log(e.name,e.message.slice(0,150));app.exit(1)})
JS
env -i HOME="$root/home" TMPDIR="$root/temp" PATH=/usr/bin:/bin LANG=en_US.UTF-8 desktop/node_modules/electron/dist/Electron.app/Contents/MacOS/Electron --no-activate --use-mock-keychain --mute-audio --disable-background-networking --user-data-dir="$root/profile" "$root/local.cjs" 2>"$root/stderr"
cp "$root/audit.png" "$here/preview.png"
sips -Z 960 "$root/audit.png" --out "$here/preview-small.png" >/dev/null
cleanup
trap - EXIT
echo D19_VIEWER_CLEAN
```

</details>
