# 暮色书廊 · Twilight Library

D5.27 是默认关闭的本机合成原型。先在「自由阅读」选封面，再选套题和篇名。用「回书架」或 Esc 回到刚才那一册、那一套和那一篇。封面和套题支持左右键、Home、End，正文沿用 [D5.26 精读](../reader/README.md) 的上下键、点选原句、逐词标注、收藏、译文、解析和窄屏「返回原文」。中英文各有独立的测试客户端。

| 册名 | 第 1 套 | 第 2 套 |
| --- | --- | --- |
| 潮汐来信 · Letters from the Coast | The Island Library、A Bell in the Fog | The Last Ferry |
| 山间夜记 · Nights in the Hills | A Map of the Night、The Glass Garden | Letters in the Snow |

六篇均为原创合成短文，每篇都用 A1–A4。首篇沿用 [island.json](../reader/island.json)，其余五篇见 [stories.json](stories.json)。全部有中文难点、译文和结构。第一册第一套两篇另有按完整快照绑定的英文讲解和词义。没有匹配讲解时，英文端提示缺失，保留英文结构、短语和可选中文译文。任务默认只分配首篇，按布置快照阅读，不会提交任务。

## 复跑

本机 zsh，依赖现有 Python 环境、Node、Playwright 和支持沙箱的 Chromium。测试仅用合成的内存 SQLite、独立临时进度库和 Flask 测试客户端。浏览器静音、无头、离线，精确拦截页面和 JSON 请求，通过标准输入输出交给客户端。没有监听端口或旧站登录。不要把裸模板交给静态文件服务器。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-shelf-20261228/qa/env27.sh
cd "$D27" || exit 1
zsh desktop/shelf/verify.sh
```

[verify.sh](verify.sh) 先把 D5.26 验证脚本的根目录和临时目录参数指向 D27、T27，原样跑 18 项服务测试、两端五档及长文回归。再跑书架 Ruff、JS 语法、导出排除、[13 项服务测试](test_shelf.py) 和 [双端浏览器测试](driver.cjs)。脚本打印两组截图路径。仅复跑服务或手工检查时，可在同一目录执行以下命令。

```zsh
export TMPDIR="$T27/work/tmp"
"$P" -IB -m unittest discover -s desktop/shelf -v
"$P" -IB - <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd() / "desktop"))
from shelf.lab import Lab, ISLAND, PASSAGES

with Lab() as lab:
    zh, en = lab.client("zh"), lab.client("en")
    def menu(client, scope="free"):
        return client.get("/catalog?scope=" + scope).json
    def choose(client, pid, scope="free"):
        listing = menu(client, scope)
        return client.post("/study", json=dict(
            scope=scope, ticket=listing["ticket"], passage=pid)).json
    snow = PASSAGES[-1]
    story = choose(zh, snow)
    edit = dict(ticket=story["ticket"], revision=0, scope="free", id="A3", action="select")
    assert zh.post("/change", json=edit).status_code == 200
    assert menu(zh)["resume"] == snow and menu(en)["resume"] is None
    lab.permit("a", "zh", "free", snow, False)
    assert menu(zh)["resume"] is None and len(menu(zh)["items"]) == 5
    initial = choose(en, ISLAND, "task")
    lab.publish("translation")
    assert choose(en, ISLAND)["version"] != initial["version"]
    assert choose(en, ISLAND, "task")["version"] == initial["version"]
    lab.withdraw(ISLAND, True)
    assert menu(en, "task")["items"] == []
    assert all(db.total_changes == 0 and db.serialize() == before for db, before in lab.images)
    print("Shelf checks passed")
PY
```

## 接口与授权

[service.py](service.py) 只在显式测试模式、固定端和宿主均存在时提供页面。根页面由原阅读模板插入 [书架与手绘插图](web/shelf.html)，复用原阅读脚本、样式、严格参数解析和响应保护。只提供 `/`、`/reader.css`、`/reader.js`、`/shelf.css`、`/shelf.js` 与下列 JSON 接口。未接入正式路由、导出、小程序或业务应用。

| 请求 | 协议 |
| --- | --- |
| `GET /catalog?scope=free` 或 `task` | 返回 `lang, scope, ticket, items, resume`。每项只有 `book, bookTitle, test, passage, title, position, total`。句序由 1 开始，0 表示未操作。没有可读篇目时返回空数组和 null。 |
| `POST /study` | 只接受 `scope, ticket, passage`，成功消费本端的当前目录票据。返回 `lang, scope, ticket, passage, version, revision, title, sentences, state`，换发正文票据。 |
| `POST /check` | 只接受 `scope, ticket`，复核整份目录或当前正文。通过返回 `{"ok":true}`。 |
| `POST /change` | 只接受正文的 `scope, ticket, revision, id, action`，仅 `mark` 加从 0 开始的 `word`。操作和返回沿用阅读器协议。 |

- [catalog.py](catalog.py) 在服务端逐次检查身份、账号、客户端、语言、时效、考试状态、阅读范围与逐篇许可。目录不含正文、解析、未授权标题或总册数。选篇、打开后检查和修改会重读原件。进度读取后与写事务提交前再核权。任务另验归属、状态、有效期和完整快照。自由阅读切新版后，原任务只要仍有效且该材料仍然就绪，就继续使用分配版。停用材料影响两个范围。
- 自由目录只缓存已验证的篇名及有序句 ID。缓存按不可变 Source 对象、语言、篇目、可信完整版本区分，重新建源后失效。任务每次复核原件。这里依赖测试宿主每次变更都替换整个只读内存镜像的约定，不适用于会被外部写入的连接。每个源镜像都检查只读设置、序列化字节和零写入。
- [positions.py](positions.py) 在独立临时进度库中用触发器记录成功操作的先后，和 [阅读器事务](../reader/progress.py) 一起提交或回滚。每项按账号、客户端、语言、自由或具体任务、篇目、完整版本查位置。只在当前有效集合内选最近操作的一篇，撤权或换版会跳过无效记录。单纯打开不写记录。当前位置不代表完成率。两端各一个活动票据，新列表替代旧页面，旧修改按票据与修订号拒绝。
- [shelf.js](web/shelf.js) 用文本节点呈现目录。目录、正文和修改结果展示前再检查票据。页面隐藏立即清空，恢复或刷新回目录。遇到失效显示重新打开入口。空闲时每次复核返回后约 1.2 秒再查，单次请求超时 2.5 秒。没有远程即时抹除承诺。地址只以 `#task` 或 `#free` 区分范围。浏览器不持久化正文、票据或进度。

## 宿主与测试边界

[lab.py](lab.py) 中的 `PASSAGES` 按表格顺序排列。虚构账号 a、b 各有两端权限，均从首篇初版任务开始。可调用 `login(lang, account)`（None 退出）、`allow(lang, bool)`、`exam(account, bool)`、`permit(account, lang, scope, passage, active)`、`withdraw(passage, withdrawn)`。只换首篇用 `publish(name)`，支持 original、translation、points、long。long 重复原稿到 80 句，专测排版。切换至同篇第二个任务用 `grant("a","zh","task",ISLAND,task=102)`。

`"$P" -IB desktop/shelf/bridge.py` 每行收一个 JSON 对象，如 `{"lang":"en","method":"GET","path":"/catalog?scope=free","body":null}`。测试驱动可单独发送 `{"control":"publish","args":["points"]}`，同形式支持 login、allow、exam、permit、withdraw。网页不能发控制指令。测试宿主退出即删除临时进度库。没有接真实材料、旧站记录、正式账号、成绩、作业结算、持久化或跨机同步。原有分发和材料授权问题均保留。
