# D5.32　按部分拼写找回标词，切换同词原句

[原书架和标词页](../marks/README.md)仍使用八篇合成稿，任务沿用第一篇的指定版本。仅本目录的测试宿主启用新功能，初始无标词。默认关闭，不连接真实书库或学生账号。

## 试读

1. 在自由阅读里打开 `C12T5P1`。点第 9 句，在解析中标出 **boatbuilder**。再分别标第 10、16 句的 **boat** 和第 28 句的 **floating**。在 `C12T6P2` 第 2 句再标 **boat.**，然后回书架。
2. 点「标过的词」。输入 `oat`，按回车或点「查找」。每行都有完整拼写、出处和原句摘录。输入 `boat` 后，三个整词命中排在 **boatbuilder** 前。勾「仅整词」直接按当前输入查找，清空恢复默认。编辑中的输入会先隐藏旧结果。只检索当前账号、端、自由阅读或具体任务及版本中已标的词位。
3. 打开第一处 **boat**，点「下一处」看第 16 句，再点一次看另一篇。位置数只算归一后完整拼写相同的标词。边界按钮禁用，只有一处时省去整行控件。「上一句」「下一句」仍用来继续读文章。浏览段落、打开当前句解析和切换同词原句都保留续读及收藏。主动换句、编辑标词、切换收藏、译文或解析会更新进度。
4. 在 `C18T1P2` 第 1 句标两个 **roof**，在 `C18T2P1` 第 1 句标 **roof.**。搜 `roo`，同句两处分别写明第 4、7 词。点第二处，再看前一处及后一篇。窄屏从解析切换仍显示解析，先回原文。随后点「回标词」、按 Esc 或调用 `window.SageShelf.back()`，一次回到初始列表行，保留查询、整词开关、页和可恢复的滚动位置。
5. 在解析里取消标注。若进入行仍存在，因删掉其他行移至相邻页时跟随该行。进入行已删除则优先看原位邻行，末页删空退到有效页，查不到时保留搜索框。点「回结果」或「回书架」恢复原检索与所选册套。列表内 Esc 和宿主返回先清查词，再退出。

## 测试宿主与接口

在 D32 根目录用 `"$P" -IB`，把 `str(Path.cwd() / "desktop")` 放在 `sys.path` 首位，再 `from contexts.lab import Lab, ISLAND, PASSAGES, PENDING`。在 `with Lab() as lab:` 内用 `lab.client("zh")` 或 `lab.client("en")`。测试管道 `"$P" -IB desktop/contexts/bridge.py` 复用原控制协议，页面不能发宿主控制命令。页面用 [contexts.service.page](service.py) 在原模板上加 `/contexts.css` 和 `/contexts.js`，脚本先后为 marks、contexts、shelf、reader。

| POST 接口 | 请求与结果 |
| --- | --- |
| `/marks` | 沿用 `scope,ticket,page,query`，可加布尔 `exact`，默认 false。空串按目录、句序、词序列全部。非空时先列整词，其余字面包含的命中按原顺序排列。每页至多六个位置，返回各自原句和来源，逐项加布尔 `exact` 表示整词命中。长句只在列表显示目标词前后各最多五词。 |
| `/locate` | 仍限当前页的 `scope,ticket,passage,id,word,version,revision`。返回原文及临时定位，加 `source` 的册套篇、句序与 `context` 的 `index,total,previous,next`。位置计数从 1 开始，词位从 0 开始。两侧各为相邻位置的篇、句、句序、词位、版本、修订，边界为 null。 |
| `/context` | 仅 `scope,ticket,direction`。方向只允许整数 -1 和 1。由服务端复核同词、邻接、在标、修订及权限，成功换票，响应同定位。前端比对目标位置、回指、顺序和完整拼写。 |
| `/change` | 定位页编辑沿用原有请求，响应加最新 `context`，取消定位词时为 null。在同一写事务内算出新邻项并复核权限，失败回滚并保留原票据。 |
| `/check` | 请求不变。合成源保持不变时，空闲复核只查权限、任务时限和标记状态。每端单活动会话，约 1.2 秒后发起空闲复核，单次请求限 2.5 秒，撤权检测有间隔。 |

[检索](search.py)沿用 [D31 拼写归一与批量读取](../marks/occurrences.py)。按 NFKC、大小写折叠、弯撇号及外侧标点归一，保留词内标点。不做词形推断或通配符解释。只读取获准篇目中有标记的句子，每批至多 48 句。部分匹配为排序暂存命中坐标，查询结束即释放。定位、切换和仍保留目标的编辑会重新筛查标词。票据不保留查询词或文章正文。没有新增进度表、词义、背词或同步写入。

列表选择器沿用 `#openMarks`、`#markSearch`、`#findMark`、`#clearMark`、`#markList button[data-passage][data-id][data-word]`、`#markPrev`、`#markNext`、`#closeMarks`，另有 `#markExact`。阅读器的 `#contextPrev`、`#contextCount`、`#contextNext` 与逐句的 `#prev`、`#next` 分开。原文目标为 `.line[aria-current=true] mark.targetWord`，解析为 `#current button.targetWord`。

## 本机复核

只使用已安装依赖、临时合成 SQLite、进程内 Flask 测试客户端和全拦截的离线静音沙箱 Chromium。没有端口或 Electron。原版验证脚本保持不变。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-contexts-20261228/qa/env32.sh
cd "$D32" || exit 1
D27="$D32" T27="$T32" zsh desktop/shelf/verify.sh &&
  D28="$D32" T28="$T32" zsh desktop/find/verify.sh &&
  D29="$D32" T29="$T32" zsh desktop/catalog/verify.sh &&
  D30="$D32" T30="$T32" zsh desktop/paragraph/verify.sh &&
  D31="$D32" T31="$T32" zsh desktop/marks/verify.sh &&
  zsh desktop/contexts/verify.sh
```

首条含 D5.26。新增 [Flask 测试](test_contexts.py)验证分组、跨篇跨页、同句双词、票据、授权、到期和回滚。[浏览器](driver.cjs)在两端各用 320、390、820、1024、1280、1440 宽检查可见性、焦点和返回位置，另验编辑、连续切换、迟到和错位响应、换号、换版、撤权与模拟考试。截图和临时目录仅在 `$T32/work/tmp`。真实材料、长期保存、跨机同步、正式宿主及系统返回键均未验证。
