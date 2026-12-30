# D5.31 精读标词回看

在[长篇精读](../paragraph/README.md)的同一套阅读器和八篇合成稿上试用。这个测试宿主默认关闭，初始没有标词。目录直接提供「标过的词」，无需先收藏句子。

## 试读

1. 在自由阅读中搜 `C18T1P2`，打开 *The Glass Garden*。点第一句，在解析中分别点两个 **roof**。再读 `C18T2P1`，在第一句点 **roof.**。回书架，选一本常用的册套，或保留目录检索。
2. 点「标过的词」，输入 `“ROOF.”`，按回车或点「查找」。第一篇第 1 句的第 4、7 词和第二篇第 1 句的第 10 词分别占一行。改输 `roofs` 则没有匹配。按完整单词匹配，忽略大小写、两端空白和外附标点，保留内部连字符与所有格。输入尚未提交时先隐藏原结果。
3. 选中第二处 **roof**，原文定位到该句。深绿底、浅色下划线标出这一个，其他标词保持原来的金色。宽屏看右栏，宽度不超过 800 像素时点原句看解析，短篇回看也一样。点解析中对应的词只取消这一处。想删本句全部标词才用「清除标注」。原有收藏独立保留。
4. 窄屏先回原文，再回标词页。按钮、Esc 和 `window.SageShelf.back()` 共用返回逻辑。恢复查词、页、焦点和可恢复的行位置。删项后优先选邻行，删空末页回上一页。Esc 或宿主返回先清空查词，再回原目录。也可以直接点「回结果」或「回书架」退出，保留目录检索及手选册套。
5. 在 `C12T5P1` 的第 16 句试标 **water**、**boat** 和末词 **bolt.**。超过 16 词的列表摘录在命中词左右各保留最多 5 词，省略处显示省略号，短句完整显示。长篇名最多占两行，可访问名称含全名和词序。点一行可读完整原句和所在段落。浏览、定位、点当前句看解析、跳段和返回不改续读。主动换句、编辑标词或收藏、切换译文或解析开关才更新进度。

## 测试宿主与请求

在 D31 根目录用 `"$P" -IB`，先把 `str(Path.cwd() / "desktop")` 加入 `sys.path` 首位，再 `from marks.lab import Lab, ISLAND, PASSAGES, PENDING`。在 `with Lab() as lab:` 内用 `lab.client("zh")` 或 `lab.client("en")`。沿用 [D5.30 宿主](../paragraph/lab.py) 的原始材料、虚构账号 a 和 b、首篇任务及换版等控制。`"$P" -IB desktop/marks/bridge.py` 使用同一条逐行 JSON 测试管道。页面没有宿主控制权限。

保留原 [书架](../shelf/README.md)、[检索与收藏](../find/README.md)、[编号目录](../catalog/README.md) 及长文协议。仅新宿主增加 `/marks.css` 与 `/marks.js`，脚本按 marks、shelf、reader 顺序加载。新增两个 POST 接口，均要求严格 JSON，无 URL 参数。每端单活动票据，页面切换成功即换票。

| 接口 | 请求 | 返回 |
| --- | --- | --- |
| `/marks` | `scope,ticket,page,query`，从目录、标词页或定位正文进入。页码从 1 开始，查词最多 120 字符，空串查看全部 | `lang,scope,ticket,page,pages,items`，每页 6 处，空按 1 页，越界取末页。每处包含 `passage,book,bookTitle,number,test,part,title,id,position,sentence,word,version,revision` |
| `/locate` | `scope,ticket,passage,id,word,version,revision`，只接受当页实际出现的该项 | 与 `/study` 相同，另有 `word`。临时将 `state.current` 设为原句。正文用原有 `/check`、`/change`，回看完用 `/marks` 再取原页 |

- [检索](occurrences.py) 按授权目录顺序、原始句序和从 0 开始的 `sentence.split()` 词序读取既有 `page.marks`。句序 `position` 从 1 开始。服务端首次沿用已授权原件校验，只额外保留每个版本各句的词数。普通列表只抽取本页原句。整词查询按篇每批最多 48 个有标记句的 ID 和原文，临时分词匹配，再提取本页摘录。翻页重新筛选，没有常驻正文或检索词表。冷目录仍需原件校验，页面不会提前请求任何一篇正文。
- [票据与回看](library.py) 按账号、客户端、语言、自由或具体任务、篇和完整快照版本核验。列表只读当前有效集合。词序、句 ID、版本和修订须一致，首次编辑还在[阅读事务](../reader/progress.py)内检查原标记，失效则回滚。源是不可变的只读合成镜像。临时进度只留原有位置、标记和开关，宿主退出删除。查词只在页面内存和 `/marks` 请求体中。没有推断词义、加入背词、任务结算或写回原站。
- [列表](web/marks.js) 用 `#openMarks`、`#markSearch`、`#findMark`、`#clearMark`、`#markList button[data-passage][data-id][data-word]`、`#markEmpty`、`#markPrev`、`#markPage`、`#markNext`、`#closeMarks`。原文用 `.line[aria-current=true] mark.targetWord`，解析用 `#current button.targetWord`，均带 `data-word`。窄屏解析用 `#back`，正文用 `#toShelf`。

## 本机复跑

使用已保留的虚拟环境、Node、Playwright 和沙箱无头 Chromium，只用临时合成 SQLite、Flask 测试客户端和全拦截的离线静音浏览器。没有监听端口，不启动 Electron。临时输出在 `T31/work/tmp`。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-marks-20261228/qa/env31.sh
cd "$D31" || exit 1
D27="$D31" T27="$T31" zsh desktop/shelf/verify.sh &&
  D28="$D31" T28="$T31" zsh desktop/find/verify.sh &&
  D29="$D31" T29="$T31" zsh desktop/catalog/verify.sh &&
  D30="$D31" T30="$T31" zsh desktop/paragraph/verify.sh &&
  zsh desktop/marks/verify.sh
```

前四条原样运行 D5.26 至 D5.30，最后一条含 Ruff、JS 语法、导出排除、[13 项隔离测试](test_marks.py) 和[浏览器交互](driver.cjs)。两端均以 320、390、820、1024、1280、1440 宽检查同句两处、末词可见、原位返回、查词与册套恢复。另验取消、删空、切号、撤权、考试、换版、迟到和错位响应、空状态与浏览器存储。空闲复核在上次响应约 1.2 秒后发起，单次请求超时 2.5 秒，检测撤权有间隔。未接真实材料、正式账号、原生返回、跨机保存或发布。
