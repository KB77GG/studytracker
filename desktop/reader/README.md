# Reading Study · D5.26

本机精读原型只使用原创的《The Island Library》。在中文端和英文端各开一页，选择同一句，点选单词、收藏或查看译文。另一页的选择和标注保持原样。自由阅读与任务精读也分别记住位置。用 ↑ ↓ 或上下句按钮切换。窄屏点选原句后跳到解析，点「返回原文」回到所选句。

## 复跑

从本机隔离树用 zsh 执行。只需要现成的 Python 环境、Node、Playwright 与无头 Chromium。脚本只在私有工作目录创建临时输出，不开监听端口。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-reader-20261228/qa/env26.sh
cd "$D26" || exit 1
zsh desktop/reader/verify.sh
```

验证包括 Ruff、脚本语法、旧桌面导出排除、18 项隔离测试与离线浏览器交互。终端末尾给出双端截图和 80 句长文截图目录。浏览器静音、启用沙箱，每个端各用一个离线上下文。仅拦截本页和下列 JSON 请求，通过标准输入输出送至 Flask 测试客户端。遇到外部请求会阻断并判失败。不要用 HTTP 文件服务器或双击裸模板运行。

只复跑 Python 用例或通过测试宿主演练可用下面的命令。

```zsh
export TMPDIR="$T26/work/tmp"
"$P" -IB -m unittest discover -s desktop/reader -v
"$P" -IB - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd() / "desktop"))
from reader.lab import Lab

with Lab() as lab:
    zh, en = lab.client("zh"), lab.client("en")
    free = zh.get("/study?scope=free").json
    task = en.get("/study?scope=task").json
    assert free["version"] == task["version"]
    edit = dict(scope="free", ticket=free["ticket"], revision=free["revision"],
                action="mark", id="A1", word=2)
    assert zh.post("/change", json=edit).status_code == 200
    assert en.post("/change", json=edit).status_code == 409
    lab.publish("translation")
    assert zh.get("/study?scope=free").json["version"] != task["version"]
    assert en.get("/study?scope=task").json["version"] == task["version"]
    assert not en.get("/study?scope=free").json["sentences"][0]["points"]
    lab.exam("a", True)
    assert zh.get("/study?scope=free").status_code == 403
    print("Isolation and edition checks passed")
PY
```

## 材料与授权

- [island.json](island.json) 为四句原始合成稿。[lab.py](lab.py) 用原站 `resolve_role` 增补双语结构标签，用原站 `_snapshot` 封装完整快照。测试从本机 Git HEAD 的校验与导入脚本只选取纯函数和常量，比较原稿校验、规范化、段落摘要及快照。未加载业务入口或配置。
- [source.py](source.py) 读取内存 SQLite 的就绪分析行，任务另用原站 `task_snapshot` 验证 `grading_mode` 和 `question_ids`。测试建库连接先关闭，读取连接启用 `query_only`，SQLite 授权器只放行指定列查询和只读检查。结果按白名单构建。原记录、内部任务号、账号、判分及旧站链接均不传给页面。
- [library.py](library.py) 由宿主固定客户端、语言、账号、时效、准入、任务及许可的篇目和摘要。每次打开、保活及写入都检查，读取本机进度后和提交写事务前再次检查。自由阅读必须匹配最新受信任的就绪版。原任务继续使用绑定的完整快照。撤下或破坏当前就绪资源会同时关闭两个范围。段落 `content_hash` 不能替代完整 `snapshot_hash`。
- [notes.json](notes.json) 为首版专写的英文难点及表达释义，仅在完整摘要相符时提供。换版后英文端仍可看英文原文、结构和可选的中文译文，页面提示缺少英文讲解。结构角色不明、标签不符或正文无效时拒绝提供。没有接入真实英文章节或自动翻译。
- [progress.py](progress.py) 使用单独的临时 SQLite，账号、客户端、语言、自由范围或具体任务号、篇目、完整版本共同确定一条阅读记录，句号再区分逐句状态。只保存位置、词序号、收藏和译文解析开关。每次修改都要带当前票据及修订号，串行事务内验证和更新。迟到、重复或错误票据的修改被拒。关闭窗口再开可在同一测试宿主恢复，退出 Lab 后临时库销毁。没有作答、跳过、评分、完成任务或同步动作。

## 页面协议与测试控制

[service.py](service.py) 的 `create_app()` 默认无页面和接口，只有测试模式并注入受信任的宿主与固定语言才注册。静态入口为 `/`、`/reader.css`、`/reader.js`，无通用文件路由。响应禁止缓存，浏览器不发送登录凭据。页面地址的 `#task` 只用于恢复阅读范围。

| 调用 | 参数和结果 |
| --- | --- |
| `GET /study?scope=free` 或 `task` | 返回 `lang, scope, ticket, version, revision, title, sentences, state`。同一端重开会作废前一票据，另一端不受影响。 |
| `POST /change` | JSON 仅含 `scope, ticket, revision, id, action`。选句用 `select`，当前句用 `saved, translation, analysis, clear, mark`。仅 `mark` 加从 0 开始的 `word`，按空白分词。返回递增的 `revision` 和 `state`。 |
| `POST /check` | 仅传 `scope, ticket`，成功返回 `{"ok":true}`。拒绝时无正文或学习状态。 |

`state.current` 记录句 ID，`state.pages[id]` 包含 `marks, saved, translation, analysis`。页面在接收正文和修改结果后再核权，隐藏或离页即清空正文，重新可见时重读。空闲时每次核权返回后约 1.2 秒再检查，单次请求超时 2.5 秒。换号和撤权对宿主立即生效，已显示的页面需等下一次核权或交互清屏，未接原生推送。每端以一个活动窗口为限。进度仅适用于本机同一测试进程，不包含长期保存或跨机同步。

测试客户端默认都登录虚构账号 `a`。宿主可调用 `lab.login("zh","b")`，以 `None` 退出。用 `lab.allow("zh",False)` 暂停一端，`lab.exam("a",True)` 开始模拟考试，`lab.grant("a","zh","task",active=False)` 撤销任务授权，`lab.grant("a","zh","task",task=102)` 指向另一份同版任务。换版用 `lab.publish(name)`，支持 `original`、仅改译文的 `translation`、仅改难点的 `points` 和 20 段 80 句的重复排版样例 `long`。

`"$P" -IB desktop/reader/bridge.py` 每行接收一个 JSON 对象。示例为 `{"lang":"en","method":"GET","path":"/study?scope=task","body":null}`。返回 `status, headers, body`，其中正文是字符串。测试宿主另可发送 `{"control":"login","args":["en","b"]}`，同形式支持 allow、exam、publish。[driver.cjs](driver.cjs) 根据浏览器上下文指定端，只把页面数据放入 body，宿主控制字段不对网页开放。

## 验收边界

只做独立合成原型。生产默认关闭，未挂接旧站、旧桌面路由、导出或小程序。未启动 Electron 或修改安装包。原站材料授权、真实账号与任务映射、长篇内容质量、持久存储和分发均需另行验证。本阶段结果不能作为上线依据。
