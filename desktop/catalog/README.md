# D5.29 原书编号精读目录

这是本机测试台。两种系列只借用编号格式。标题、原句与讲解均为虚构示例，不代表该编号的真实内容、可读状态或授权范围。原来的 [D5.28 样书](../find/README.md) 仍用原宿主运行。两种目录共用同一套页面、阅读器、收藏、进度与权限检查。

## 试读与返回

- 中文端搜 `剑雅 18 · Test 2 · Passage 3`、`C18T2P3`、`ielts18_test2_p3` 或「雪中来信」。按 Enter 直接读，↓ 先聚焦首个可读结果。搜 `18-2-3` 会同时出现剑雅和阅读机经，按出处选择。搜 `JJ18T2P3`、`阅读机经18`、`ZYZ18`、`reading_jijing_18_test_2_p3` 或「午夜电台」只找机经。英文端也认中文检索词。另支持整套试卷 ID、`B18 T2 P3`、`第18册 第2套 第3篇`、英文篇名及全角数字。
- 先在剑雅 12 的 Test 5 收藏一句，再手选剑雅 18 的 Test 2。进收藏再回书架，仍停在手选册套。此处搜 `C12T5P1` 进正文，返回到刚才的结果行，再清除仍回剑雅 18 的 Test 2。收藏回看优先回原页与原句，删掉原句后选邻行，删空末页退至仍有内容的一页。只回看不改变续读。
- 页面返回、Esc 与测试宿主调用的 `window.SageShelf.back()` 走同一按钮逻辑。返回值表示是否处理，页面切换仍需等接口完成。没有绑定正式宿主或浏览器历史。当前页离开前记录手选册套、检索词、结果或收藏行、视口与行距顶部的距离。原布局尽量保持滚动值，新增续读区时按行位置补偿。尺寸变化优先让焦点可见。D5.28 没有手动选择时仍可从检索清除后直接读刚才命中的样书。
- 4 册及以内直接点选。超过 4 册用 `#bookPicker` 原生下拉，值为当前 `book`，可用 Home / End 选首末册。无需先点封面。长标题在目录、结果和正文完整换行，只有续读卡片限两行。英文讲解缺失时保留原文、结构、可选译文与明确提示。资料的内部字段、旧页面入口与操作记录不展示。

## 编号与样例

本地 Git 对象 `c360474d` 的 `scripts/build_reading_test_practice.py` 中 `test_id_for`、`passage_id_for` 与 `test_title_for` 定义编号。另核 `templates/reading/jijing_index.html` 中册号和 Test 号分别取自 `book.book` 与 `test.test`，`api/teacher_practice_catalog.py` 使用 ZYZ 作机经简称。原桌面做题接口 `api/desktop_reading.py` 仅认剑雅 Test 1–4，未改。只按文件名交叉核对剑雅 12 的 Test 5–8、机经 11 的 Test 103 和机经 78 的 Test 102。文件名只证明编号出现过，未打开任何真实材料。

[编号校验](coordinates.py) 同时检查来源类型、卷 ID、篇 ID。剑雅用 `reading_test`、`ielts18_test2_reading`、`ielts18_test2_p3`。第 12 册只能为 Test 5–8，其余册为 1–4。机经用 `reading_jijing`、`reading_jijing_18_test_2`、`reading_jijing_18_test_2_p3`。此样机支持一至两位正整数册号、机经一至三位正整数套号和篇号 1–3。拒绝前导零、错系列、错卷、重复或不规范编号。按系列和册、套、篇整数排序，原始稿件用名称键显式映射，数组位置不参与编号。

| 模拟书目 | Test | Passage | 英文样题 | 中文检索名 |
| --- | ---: | ---: | --- | --- |
| 剑雅 12 | 5 | 1 | The Island Library | 岛上图书馆 |
| 剑雅 12 | 6 | 2 | A Bell in the Fog | 雾中钟声 |
| 剑雅 12 | 7 | 3 | The Last Ferry | 末班渡船 |
| 剑雅 12 | 8 | 1 | A Map of the Night | 星夜地图 |
| 剑雅 18 | 1 | 2 | The Glass Garden | 玻璃花园 |
| 剑雅 18 | 2 | 1 | A Notebook Above the City… | 屋顶雨量站 |
| 剑雅 18 | 2 | 2 | 仅有获准的位置提示 | 无 |
| 剑雅 18 | 2 | 3 | Letters in the Snow | 雪中来信 |
| 阅读机经 18 | 2 | 3 | Midnight Radio | 午夜电台 |

[样例](samples.py) 沿用六篇原创稿，补写两篇。首两篇仅在原始样稿和配套摘要一致时，将原英文讲解绑定到只改编号的新快照。更新译文或难点后不会挪用该讲解。自由阅读跟随已授权新版，任务继续使用分配快照。任务仅分配首篇。停用原件、归属或时效错误、错位及摘要不符均拒绝读取。

## 测试接口与边界

- 从 D29 根目录用下方隔离环境，在 `"$P" -IB` 进程中把 `str(Path.cwd() / "desktop")` 插到 `sys.path` 首位，再 `from catalog.lab import Lab, PASSAGES, ISLAND, PENDING`。在 `with Lab() as lab:` 内取 `lab.client("zh")` 或 `lab.client("en")`。虚构账号 a、b 和 `permit`、`withdraw`、`login`、`allow`、`exam`、`publish` 沿用 [书架测试宿主](../shelf/README.md)。`lab.notice("a","zh",PENDING,False)` 撤去单端位置提示，True 恢复。仅测试宿主能执行。测试台默认关闭。
- `GET /catalog?scope=free|task` 仅含获准可读条目。沿用 `POST /check` 的 `scope,ticket,index:true` 请求，新增可选 `pending` 数组，每项仅有 `book,bookTitle,number,test,part`。只有 a 的两个自由端预授权该位置，b 和任务为空。与正文记录冲突时不显示。禁止按编号缺口推测。提示行没有正文 ID、标题、链接或操作按钮。旧宿主不发这个数组。其余接口、HTML 资源与加载次序沿用 [D5.28](../find/README.md)。编号模式普通正文也用绑定票据的 `POST /return`。旧样书无检索词的普通阅读仍用 GET 返回，原票据失效时先丢弃手选位置和焦点，再从当前身份的初始目录开始。
- 检索只在本页授权数据中完成，查询与导航状态不进请求、URL、进度库或浏览器存储。仅地址片段区分自由和任务。清屏、隐藏、切换、失效即销毁当前页面状态，迟到响应不能重建旧页。每端单活动票据，空闲复查约在上次响应后 1.2 秒，单次超时 2.5 秒，撤权检测有间隔。
- 源是只读不可变 SQLite 镜像。首次按授权逐篇校验全文并缓存标题、句 ID 顺序或不可用标记。换镜像失效。新模式任务另按完整授权键、任务版本与当前版本隔离元数据，每次复核归属、状态和期限。热目录不重扫正文，收藏只对本页提取原句，打开时重新校验原件。不可直接用于可写或被外部更新的源。账号、客户端、语言、任务或自由范围、篇 ID 与完整版本共同区分进度。进度临时库随宿主关闭删除。
- 未接真实书库、原站会话、正式账号、外部服务或小程序。未验证真实授权、内容质量、英文讲解覆盖、长期保存与跨机同步。未写回成绩或任务。原站缺篇、导语和英文讲解问题仍见 [D5.25 审查](../../docs/reviews/student-practice-w6-20261218/d5-25/README.md)。

## 本机复跑

仅用既有环境。Flask 测试客户端、合成 SQLite、沙箱静音无头 Chromium、全请求白名单拦截和标准输入输出管道。无监听端口，不启动 Electron。临时资料写入私有 `T29/work/tmp`。

```zsh
source /Users/REVIEW_USER/.local/share/studytracker/sage-catalog-20261228/qa/env29.sh
cd "$D29" || exit 1
D27="$D29" T27="$T29" zsh desktop/shelf/verify.sh &&
  D28="$D29" T28="$T29" zsh desktop/find/verify.sh &&
  zsh desktop/catalog/verify.sh
```

前两条原样回归旧阅读器、书架、检索与收藏。[新增脚本](verify.sh) 运行 Ruff、JS 语法、导出排除、[服务测试](test_catalog.py) 与 [浏览器回归](driver.cjs)。验证 256 种可见集合、双端隔离、旧稿校验器、撤权和过期、任务换版、受损与错位原件、空闲复核、同号系列、长标题、跨页回看及首个续读区出现前后的行位置。[测试管道](bridge.py) 默认加载上述 8 篇。`--wide` 用 78 和 103 两个套号验证数值排序。`--large` 以重复虚构样文扩至 59 册 317 篇，检查首篇位置和选册。两种变体只用于测试。
