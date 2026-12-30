# D5.33　把句子结构对回原文

沿用 [D5.32 的八篇原创样文、任务和同词回看](../contexts/README.md)。新增的 [测试宿主](lab.py)默认关闭，只有隔离测试客户端启用。初始书架没有阅读记录。

## 试读

1. 搜 `C12T5P1`，打开 *The Clock at Lantern Pier*。第 1 句先交代时间和地点，主语 **Mina** 在第 8 词。点解析里的一行，蓝色下划线标出对应原词。黄色仍指自己的标词，深绿仍指从标词列表定位的词。
2. 点 D 段第 16 句。先看第二个 **she** 和紧跟的 **noticed**，再看前面的从句和伴随动作。选「主语」定位到第 34 词，第 2 词仍属于开头的 14 词。选「宾语补足语」看 **rising steadily towards a rusty bolt**。上方左右按钮只换成分。中间的「回结构」回到所选行。第 17 句只有 4 词。
3. 键盘可从「对照结构」直接到第一行，用 Tab、Enter 或空格选成分，用左右键对照相邻成分，Home 和 End 看首尾，Enter 回到对应行。↑ ↓ 仍读上下句。对照不会占用 Esc 或宿主返回。窄屏先回原文，再退回书架、检索、收藏或标词的原入口。
4. 试标第 10 和第 16 句的 **boat**，收藏第 16 句，再读到第 21 句。回书架，分别从收藏和标词检索 `oat` 进入。顶部「上一处 / 下一处」只走同词标注，底部「上一句 / 下一句」继续读正文。打开当前句、对照结构、回看同词和返回均不写进度。主动换句、标词、收藏、切换译文或解析沿用原保存规则，仍按账号、语言端、自由阅读或具体任务及版本隔离。
5. `C12T6P2` 第 1 句两端都提供 **a brass bell** 的解释。`C18T1P2` 第 1 句的 **the roof of the greenhouse** 指第二个 **roof**。本版无可靠的英文释义时只展示核准的英文表达。英文端只用对应版本的英文讲解，初版长文第 16 句没有英文难点。中文译文由读者通过 **Show Chinese** 主动开启，状态沿用原有逐句设置。

## 复现缺项

在 D33 根目录用下文环境。整段命令只在本机创建合成临时库并走 Flask 测试客户端。

```zsh
"$P" -IB - <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / "desktop"))
from notes.lab import Lab, ISLAND
with Lab() as lab:
    lab.publish("gaps")
    for lang in ("zh", "en"):
        client = lab.client(lang)
        for scope in ("free", "task"):
            menu = client.get("/catalog?scope=" + scope).get_json()
            view = client.post("/study", json=dict(
                scope=scope, ticket=menu["ticket"], passage=ISLAND
            )).get_json()
            for row in view["sentences"][:5]:
                print(lang, scope, row["id"], [k for k in
                    ("translation", "structure", "points", "expressions") if row[k]])
PY
```

| `gaps` 自由阅读 | 译文 | 结构 | 中文难点 | 备注 |
| --- | --- | --- | --- | --- |
| 第 1 句 | 缺 | 有 | 有 | 隐藏译文按钮 |
| 第 2 句 | 有 | 缺 | 有 | 英文端仅译文 |
| 第 3 句 | 缺 | 缺 | 缺 | 两端只保留原文、提示和阅读操作 |
| 第 4 句 | 有 | 缺 | 缺 | 只有译文可展开 |
| 第 5 句 | 有 | 拒用 | 有 | `in` 是 `Mina` 内部片段，错误结构和表达都省去 |

缺项版无英文伴读，不借用初版讲解。任务仍为指定初版。用 `lab.publish("original")` 恢复初版。原来的 `translation` 与 `points` 修订继续可用。也可在 QA 管道 `"$P" -IB desktop/notes/bridge.py` 发送 `{"control":"publish","args":["gaps"]}` 后重新打开。切版只供测试宿主控制，网页没有切版接口。

## 校验和边界

- [合成缺项版](fixtures.py)把要省略的可选内容清单纳入单独快照。源的必填字段、版本、来源、段落、词位、权限、任务归属和时限仍经原有校验。先完成校验，才按核准版本做展示删减。未知版本、损坏的必填字段、重复键、错篇错句、撤权或失效票据均拒绝。没有放宽原始数据格式，不接受任意缺字段的源。
- [对应方法](alignment.py)沿用标词的空白分词、大小写及首尾标点归一，保留词内撇号和连字符。结构按原给定顺序分别从两端求不重叠的最早与最迟整词范围。两解一致才展示。可跳过未分析的连接词，不推断其成分。重复歧义、错序、交叠或子串匹配时省略该组结构。重点表达逐条独立验证。此方法不能判定语法、译文或讲解本身是否正确，不适合未经审核的嵌套解析或其他分词方式。
- [只读源](source.py)锁定原始版本清单及两份英文伴读摘要。没有伴读时保留其他可读内容。伴读存在但损坏或被调换时拒绝受影响的英文篇，中文仍用原稿。宿主 `lab.refresh()` 替换只读镜像，同时撤销范围内伴读发生变化的英文票据，包括返回列表与邻项。稳定镜像只复核权限、时限和临时定位，无需为心跳重新解析文章。每端单活动会话，约 1.2 秒后发起下一次空闲复核，单次请求限 2.5 秒，撤权到清屏有间隔。
- [页面](service.py)在旧模板上加 `/notes.css`、`/notes.js` 和一处缺项提示。原 POST 请求不变。读篇响应的结构和表达各加零起点、左闭右开的 `start,end` 词位。缺译文为 null，其余缺项为空数组。读篇 `/check` 返回核准的语言、篇和版本。浏览器按 `notesHash` 检查正文、标题、段落和逐句解析在响应中是否一致，授权仍由服务端票据决定。没有新进度表、查词历史或网络请求类型。
- 选择器沿用 `#current button[data-word]`、`#structure .part`、`#translate`、`#explain` 和 `#contextPrev/#contextNext`。新增 `#jumpParts`、`#partGuide`、`#partLabel`、`#missingNotes`。`.part[aria-pressed=true]` 的 `data-start/data-end` 对应 `#current .partFocus` 和原文当前行的 `.partFocus`。

## 复跑

只使用本机已有依赖、临时合成 SQLite、进程内测试客户端和全拦截离线静音沙箱 Chromium。首条旧验证含 D5.26。旧脚本不变。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-notes-20261228/qa/env33.sh
cd "$D33" || exit 1
D27="$D33" T27="$T33" zsh desktop/shelf/verify.sh &&
  D28="$D33" T28="$T33" zsh desktop/find/verify.sh &&
  D29="$D33" T29="$T33" zsh desktop/catalog/verify.sh &&
  D30="$D33" T30="$T33" zsh desktop/paragraph/verify.sh &&
  D31="$D33" T31="$T33" zsh desktop/marks/verify.sh &&
  D32="$D33" T32="$T33" zsh desktop/contexts/verify.sh &&
  zsh desktop/notes/verify.sh
```

[客户端测试](test_notes.py)逐句比对两端 60 句、检查缺项、错配、权限、伴读变化和编辑回滚。[浏览器](driver.cjs)覆盖两端 320、390、820、1024、1280、1440 宽，另测 320×480 和 844×390 的同词回看。临时截屏只在 `$T33/work/tmp`。未接真实书库、账号、原站或正式宿主，未验证长期保存、跨机同步或系统返回。
