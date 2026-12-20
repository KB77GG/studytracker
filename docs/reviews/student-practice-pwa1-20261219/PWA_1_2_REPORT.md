# PWA-1.2 验收工具补修报告（脱敏）

> 2026-12-19 · Claude 云端会话 · 分支 `claude/pwa-1-2-fixes`（基于交接提交 `00ab4dea1c4f72d32cba95869c8e1b35b4b33539`）· 2026-12-20 经负责人授权提交并推送到该分支（工具与本报告一个提交，交接文档另一个提交）；不合并 main，不部署。
> 只改了本目录的验收工具、正式回归和本报告，以及本地交接与日志。产品代码、网页、学习桌脚本、后端、小程序、模型、权限、评分、监考、依赖、CI、部署配置一行未动。全程只用仓库外临时目录、合成账号与材料、模拟微信、临时 SQLite、回环地址和独立无头 Chromium。没有连接生产或真实站点，没有读取真实配置或业务库，没有操作日用浏览器或系统设置。
> 下文 `$P` 为仓库外 venv 的 Python，`$N` 为本目录，`$D` 为 `codex-recheck-17f419af/`，`$R` 为 `codex-review/`，`$T` 为每轮新建的仓库外临时目录。日志和原始证据留在会话临时目录，没有进仓库。

## 1. 结论

| 项 | 修前（交接 HEAD） | 修后（工作树） |
|---|---|---|
| A 启动中断与退出码 | `interrupt_start.py` 2/2 退出 1：进程 1、状态文件 0、缺报告 1；`stop_timing.py` 2/2 退出 1：回调卡在 `Event.set` 取锁 | `interrupt_start.py` 2/2 退出 0：进程 0、状态文件 0、缺报告 0、残留 0；自检 31/31；`repeat_stop` 6/6；A 项新单测 19 项全过（同一批测试在交接工具上 18 项失败，唯一通过的是证明旧回调取锁的对照项，见 §7.3）。`stop_timing.py` 退出 0 但属空过，以单测为准（§4.3） |
| B HTTPS 异常配置与配置隔离 | `check_preflight.py` 退出 1：`null` 配置两模式无摘要（TypeError），内层非对象抛 AttributeError，依赖探针继承配置路径 | 单测 `HttpsMalformed` 3 项、`ConfigOwnership` 4 项全过（修前全部失败）；`check_preflight.py`、`config_modes.py` 在一次性本地提交上演练均退出 0（**演练，不算正式验收**） |
| C 学生成绩与模考刷新 | 原驱动对学生接口只查任务 ID 和状态；四个新反例在原驱动上 3 个漏检、1 个只在别处检出 | 四个反例在修后驱动上全部 CAUGHT（退出 1）；干净运行 6/6；完整 Chromium 64/64 |
| 完整检查 `check --worktree --require-webkit` | — | **退出 1，`PWA1_TEST_FAILED d0_acceptance`**。唯一失败是 D0 兼容比对，在交接 HEAD 的干净副本上同一时段**逐条相同**地失败，不是本轮引入（§7.2）。WebKit 为环境阻塞；其余各步全部 PASS |
| 提交后正式复跑（§12，干净副本 `891526e8`） | — | `check --worktree` 与 `check --ref` 都**退出 2，只有 WebKit 阻塞**；D0 63 项全过，证实上一行的 D0 失败来自 UTC 夜间时段的日期差；两个预检脚本都退出 0 |

另外：

- 在 S8 中发现并修了一个**交接版本就有的驱动同步问题**（偶发，不是产品缺陷），见 §6.4。
- 修后验收中自查出两处工具问题，都已先写失败测试再修，见 §4.4。
- 本轮没有发现需要改业务代码的问题。

## 2. 基线与核对

- `git fetch origin codex/pwa-1-2-handoff-20261219` 得到 `00ab4dea1c4f72d32cba95869c8e1b35b4b33539`，与预期的完整 SHA 一致。
  - 父提交 `eb746972`，其父为 `17f419af`。
  - 相对 `eb746972` 只多了 `codex-recheck-17f419af/` 下 9 个新增文件，`git diff --check` 干净。
  - 以该提交新建了 `claude/pwa-1-2-fixes`。
- 九份交接原件与交接分支都没有改动。
- 平台：
  - Linux 容器（UTC 时区）；
  - Python 3.13.18，仓库外 venv，按 `requirements.txt` 安装（没装 openai-whisper，另装了 requests）；
  - Node v22.23.5、Playwright 1.63.0、Chromium 158（无头）。
  - **本机没有 WebKit**。

## 3. 修前复现（交接 HEAD、干净工作树，逐条串行）

| 命令 | 退出码 | 关键观测 |
|---|---|---|
| `$P -B $N/pwa1.py selfcheck --out $T/…` | 0 | 26/26，约 51 秒 |
| `$P -B $D/interrupt_start.py` ×2 | 1, 1 | 确实在 starting 时发出；进程退出 1，状态文件记 0；缺子进程报告 1；端口关闭、临时目录移除、残留进程 0；约 5.5–5.9 秒 |
| `$P -B $D/stop_timing.py` ×2 | 1, 1 | 对照组退出 0 且进入等待；干预组超时，回调停在 `Event.set`，正在取锁 |
| `$P -B $D/check_preflight.py` | 1 | 普通测试步骤没拿到配置路径，依赖探针拿到了；`--worktree`、`--ref` 都退出 1，无摘要，有未处理的 TypeError；内层收到非对象结论时抛 AttributeError |
| `$P -B $D/repeat_stop.py $T/… 6` | 0 | 6/6 正常（就绪后停止本来就对），每次约 9.3–10.6 秒 |
| `$P -B $D/browser_extra.py $T/… chromium` | 0 | S3、S8、S9、S10、S11、S12 通过，67 秒 |
| `$P -B $D/browser_extra.py $T/… webkit` | 1 | FileNotFoundError，无进度文件：本机没有 WebKit，属环境阻塞 |
| `$P -B $D/retry_after_exam.py $T/…` ×3 | 1, 0, 0 | 第 1 次 S8 失败（`locator.click: Element is outside of the viewport`），X1 随之失败，X2 通过；第 2、3 次 S8/X1/X2 都通过（X1 复盘 [1,1,1]、成绩不变、请求 2 次；X2 返回登录约 14.7 秒） |

所有命令都以 `env -i` 只传 PATH、仓库外 HOME/TMPDIR、`PRACTICE_PYTHON`、`NODE_PATH`、`PLAYWRIGHT_BROWSERS_PATH`、`PYTHONDONTWRITEBYTECODE=1` 和 UTF-8 区域设置运行。每条命令前后源码树逐字节相同。

## 4. A 项：中断、信号等待、退出码与清理报告一致

### 4.1 根因

1. **信号回调里取锁**（`pwa1_child.py` 原 210–220 行）。
   - SIGTERM 回调执行 `stop.set()`，而主线程正在同一个 `Event` 的 `Condition.wait()` 里，持有同一把锁。
   - Python 的信号回调在主线程的字节码间隙运行。于是回调等主线程放锁，主线程等回调返回，形成自锁。
   - `stop_timing.py` 的干预组和新单测都能稳定复现。
2. **启动中断时，退出码与报告各说各的**（`pwa1_serve.py`、`pwa1_env.Server.start`）。
   - 在 starting、还没 READY 时收到 Ctrl-C，`Server.start` 直接 SIGKILL 子进程。子进程来不及写 outbound 报告，于是缺报告 1、residue 不通过、进程退出 1。
   - 而 `serve` 把“启动中被中断”一律当正常停止，在 residue 之前就把 `exit=0` 写进了 status.json。
3. 准备数据（seed）阶段完全不响应中断，也没有总时限。切换中的启动同样如此。

### 4.2 修复（只在验收工具里）

- **`pwa1_child.py`**：新增 `StopRequest`。
  - 回调只做一次赋值（记下第一个信号），不取锁、不做 I/O、不抛异常。
  - 主循环每 0.2 秒用 `time.sleep` 查一次标记，并检查父进程是否还在、存活期是否到期。
  - READY 之前，在载入、断言、种子、探测各处设检查点，收到停止就以 75（`CANCELLED`）退出。
  - 无论怎样退出，`finally` 都会写 outbound 报告。
- **`pwa1_env.py`**：
  - 新增 `stop_child()`：先发 SIGTERM，等宽限期（默认 30 秒，单调时钟），超时才 SIGKILL，只针对本轮自己的子进程。结果记录信号、退出码、是否强制和耗时。
  - `Run.seed()` 和 `Server.start()` 接收 `cancel` 与时限。取消发生在创建子进程之前，就不创建子进程；已有子进程，就温和停止、收齐报告，再抛 `Cancelled`。
  - `Run.stops` 记录每次停止。
  - `Server.stop()` 改为温和停止。
- **`pwa1_serve.py`**：
  - 信号回调同样只赋值。
  - 准备（600 秒）、启动（90 秒）、每次停止（宽限期）、整体（`--duration`）都有单调时限，每个阶段都可取消。
  - status.json 逐阶段写 `state/step`。
  - **退出码在 residue 检查之后只决定一次**，同时写进 status.json 的 `exit`，并作为进程退出码返回：
    - 0：只有干净停止或干净取消；
    - 1：子进程被强杀、缺报告、端口未关、残留进程、checkout 变化、READY 前 `--duration` 已到、status.json 写不进去。原因逐条列在 `reasons`。
  - 新增 `--stop-grace`（1–60 秒，仅供演练）。

### 4.3 测试

- 单测（`pwa1_unit.py`）：
  - `StopSignalTiming` 3 项：对照组；信号落在等待中且按时结束；同一时序让 PWA-1.1 的写法死锁。
  - `StopHandler` 3 项：用 `sys.setprofile` 证明新回调不调用任何函数，旧回调会进入 `Event.set` 并取锁。
  - `ServeExitCodes` 8 项：用替身覆盖以下情形：
    - 启动中取消（干净 / 被迫强杀）；
    - 还没建子进程时取消；
    - 种子中取消；
    - 切换中取消；
    - READY 前时限到、就绪后时限到；
    - status.json 不可写。
- 自检新增 5 项真实演练，总数 26 → 31（`pwa1_check.SELFCHECK_MIN` 同步提到 31）：
  - `serve_cancel_preparing_no_child`
  - `serve_cancel_seeding`
  - `serve_cancel_starting`
  - `serve_cancel_switching`
  - `serve_unresponsive_backend_fails_loudly`：用 SIGSTOP 冻住本轮自己的后端，先核对父进程号，宽限 2 秒。
- **修后结果**（§7.1 最终串行，均为新目录）：
  - 自检 31/31，退出 0；
  - `interrupt_start.py` 2/2 退出 0：在 starting 时发出，进程退出 0、状态文件 0、state `stopped`、缺报告 0、端口关闭、临时目录移除、残留 0；
  - `repeat_stop.py` 6/6 正常，每次约 8.9–9.7 秒；
  - 单测 71/71。
- **`stop_timing.py` 修后退出 0，但它不再能证明什么。** 该脚本只在 `Condition.wait(0.5)` 处注入信号，修后的循环已不再调用它（两组都显示 `entered wait False`），所以这个通过是空过。信号时序以单测 `StopSignalTiming` 为准：它在 `time.sleep` 轮询中注入，并用同一时序证明 PWA-1.1 写法会死锁。该脚本是交接原件，没有改。

### 4.4 修后验收中自查发现的两处问题（都已先写失败测试再修）

1. **早停竞态（本轮 A 修复引入的窗口）**
   - **现象**：第一轮修后完整检查中，内层自检的 `serve_cancel_switching` 失败 1 次：process 1、status 1、缺报告 1。工具如实报了失败，没有伪装。完整检查按“失败即停”拦下了后续步骤。那一轮作废，全部改用新目录重跑（§7.1）。
   - **根因**：替换后端刚被创建、解释器还没装好停止回调时，监督进程转发了 SIGTERM（创建后 0.00 秒）。子进程按默认动作以 −15 结束，来不及写报告。
   - **修复**：
     - 监督进程创建子进程时临时屏蔽 SIGTERM/SIGINT（`pwa1_env.spawn_stoppable`）。屏蔽字跨 fork/exec 继承，本线程随即恢复原屏蔽字。
     - 子进程在 `StopRequest.install()` 装好回调后解除屏蔽。期间到达的停止信号只是挂起，解除后交给回调处理。
   - **单测** `StopBeforeHandler` 4 项（在已含 A 修复、尚无屏蔽启动的版本上 1/4，只有展示竞态本身的对照项通过）：
     - 不屏蔽时早停得到 −15；
     - 屏蔽启动后得到 75，且不强杀；
     - `Run.spawn` 创建子进程时信号确实在屏蔽中；
     - `install()` 解除屏蔽。
   - **只重复该演练**（仓库外驱动脚本，每次新目录，串行）：
     - 屏蔽启动之前的版本 12 次中 11 次干净，1 次 −15、缺报告、status 1；
     - 修后两组共 47 次到达切换的演练全部干净，被取消的后端都以 75 退出并留下报告。
2. **切换请求非原子写入（PWA-1 原有）**
   - **现象**：修后第一组 24 次重复中有 1 次，serve 循环读到正在写入的空 `switch.request`，答复 "unknown preset"，演练因此没有发出中断。serve 到时正常停止，退出 0，不是清理失败。该组记为 23/24。
   - `pwa1.py switch` 命令一直就地写入，存在同一窗口。
   - **修复**：改为先写临时文件再原子改名（`pwa1_serve.write_request`），`switch` 命令与演练共用。
   - **单测**：`ServeLifetime` 新增 1 项（修前失败：写入列表里出现了 `switch.request` 本身）。修后再重复 24 次，24 次干净。

## 5. B 项：HTTPS 异常配置与普通子进程隔离

### 5.1 根因

- `pwa1_https.preflight` 在确认配置是 JSON 对象之前就按字段取值。合法 JSON `null` 会触发 TypeError，两种模式都没有摘要。
- `pwa1_check` 内层收到非对象结论时抛 AttributeError。
- 入口没有接管配置。`step_env` 隔离了普通测试步骤，但直接启动的子进程（依赖探针、git、ps、openssl、node）继承了 `os.environ` 里的配置路径。

### 5.2 修复

- **分段判定**：存在 → 可读 → UTF-8 → JSON → 对象 → 字段齐全 → 字段类型。
  - 每段先判后读，任一段失败即 blocked。各段的 check 名为 `config_present`、`config_readable`、`config_decodes`、`config_parses`、`config_object`、`fields_present`、`field_types`。
  - 原因只写阶段或字段名，不带路径或文件内容；握手错误里的输入路径换成 `<path>`。
  - 未设置配置仍为 pending（待验）。正确的合成配置仍只表示“预检就绪”，不连接任何站点。
- **入口接管**：`pwa1.py` 所有命令的入口都先调用 `claim_https_environment()`，把配置路径和内层结论从本进程环境里取走。
  - 只有 `check` 以参数形式拿到它们；`selfcheck`、`serve`、`switch`、`browser` 拿不到。
  - `pwa1_check.run` 被直接调用时，同样先取走。
  - `--ref` 由外层自己判定，只把判定结论（一个结论文件）交给内层那一个 check 进程。
- **纵深防御**：工具里每个直接启动子进程的地方，另外显式传 `ordinary_env()`。包括：
  - `pwa1_check` 的 git、ps、openssl、node、依赖探针；
  - 自检的演练进程；
  - `input_manifest` 的 git。
- **兜底**：
  - `handed_https_outcome` 校验结论的结构，读不出或类型不对一律 blocked。
  - `https_site` 步骤和 check 的每个步骤都兜底：意外异常记为 fail “tool error <类型>”，摘要与清理状态照常输出。
- D0 原件（`checkout_guard` / `isolated_env`）没有改。它们在入口接管之后运行，所以同样拿不到配置。

### 5.3 测试

- `HttpsMalformed` 3 项。在 `--worktree` 和 `--ref` 交接两条路径上，每种错误配置都得到同一个 blocked 结论，且失败的 check 名符合预期。覆盖的配置有：
  - 不存在、目录、不可读、非 UTF-8、非 JSON；
  - `null`、数字、布尔、数组、字符串、空对象、缺字段；
  - 每个字段类型错误，以及 `test_hosts` 中有非字符串项。

  另外核对了：输出里没有路径或文件内容的标记；未设置仍为 pending；合成 READY 配置仍为 pass；非对象的交接结论也是 blocked。
- `ConfigOwnership` 4 项，拦截所有 `Popen`（包括 `subprocess.run`）：
  - 每个入口（selfcheck / serve / switch / browser / check，以及直接调用 `check.run`）开始前，环境里都已没有这两个输入；
  - `check --worktree` 启动的所有进程（包括 D0 守卫）都看不到输入，`https_site` 行仍为 blocked；
  - `check --ref` 只有内层 check 这一个进程拿到判定结论，没有任何进程拿到配置路径；
  - 各调用点自己也传干净环境。
- **修后结果**：
  - 两类单测全过。
  - 完整检查中 `https_contract` PASS：正确的测试配置为 READY，9 种错误配置为 REFUSED，设备仍为待验。
  - `https_site` 为 PENDING（未设置测试站）。
- **演练（不算正式验收）**：`check_preflight.py` 与 `config_modes.py` 要求已提交的干净内容。我在仓库外临时克隆里，把当前改动做成一个一次性本地提交（从未推送，克隆已删除），在上面各跑了一次：
  - `check_preflight.py` 退出 0：普通测试步骤与依赖探针都没拿到路径；`--worktree` 与 `--ref` 都退出 2、`['blocked']`、有摘要、无未处理的 TypeError。
  - `config_modes.py` 退出 0：两种模式下错误配置都是 blocked，部分检查退出 2。

## 6. C 项：学生成绩、错题顺序与模考刷新纳入正式回归

### 6.1 正式断言（`pwa1_browser.cjs`，64 个声明场景不增不减，原断言全部保留）

- `crossCheck` 独立读取学生自己的 `detail.body.task[kind + '_test_result']`，逐项对照临时库、尝试明细和已知作答，都是严格相等：
  - 结果存在；
  - `correct_count`、`total_count` 与库一致；
  - `attempt_count` 等于尝试条数；
  - `wrong_numbers` 与库中的有序错题深度相等。

  任务 ID、状态的原有断言保留；教师接口的断言原样保留，不依赖学生端。
- **S9**：阅读主动重做后，学生端也是 2 次，学生与教师读到同一分数和顺序（0/13，错题 14–26）。
- **S11**：旧听力第 2 段空卷刷新后，学生端 0/10、1 次、错题 11–20。
- **S12**：非空卷时学生端 3/10、1 次、错题 14–20。
- **S8**：填完第 6、7、9 题、模拟暂离恢复之后，在点“退出章节”之前**真正执行一次 `page.reload()`**，然后核对：
  - 同一会话、同一阅读路径；
  - 三个答案逐项还在；
  - 倒计时为正，且不大于刷新前（不重置）；
  - `mock_sessions` 数量不变。

  之后照原样继续：主动退出、返回、交卷、成绩和监考检查。以下原断言全部仍通过：听力 4/40、阅读 2/40、模拟暂离 1 次、只有两次交卷确认对话。实测倒计时为：第一次 3599、第二次 3597、刷新前 3592、刷新后 3592、第三次 3592。模拟暂离仍是模拟，不等于真机切窗通过。

### 6.2 反例（`pwa1_mutations.py` 的 `BROWSER_MUTATIONS`，与比较器的四个反例分表，`EXPECT` 未动）

用 `pwa1.py browser --mutation NAME` 运行。反例只在本轮隔离服务子进程中注册，不改任何产品文件。判定方式仿照 `pwa1_compare`：

- 所列场景都以指定断言失败、其余场景通过，才算 CAUGHT（退出 1）；
- 漏检（MISSED）或在别处失败（WRONG_REASON）都算失败（退出 3）；
- 运行本身不干净（residue、证据扫描、浏览器残留）时退出 1，并带 `PWA1_BROWSER_FAILED (run not clean)` 前缀。

| 反例 | 只改了什么 | 修后驱动 | 交接原驱动 |
|---|---|---|---|
| `student_wrong_order` | 学生任务详情中的 `wrong_numbers` 倒序，教师端不动 | CAUGHT，退出 1：S9、S11、S12 以 “student wrong question numbers, in order” 失败，S3、S10 通过 | MISSED，退出 3：S9、S11、S12 全部通过 |
| `student_correct_plus_one` | 学生任务详情中的 `correct_count` + 1，教师端不动 | CAUGHT，退出 1：S9、S11、S12 以 “student correct count” 失败 | MISSED，退出 3 |
| `exam_reload_loses_answers` | 只有阅读页是“刷新”打开时，才不还原本地与服务器草稿；从链接打开不受影响 | CAUGHT，退出 1：S8 “answer 6 kept after reload” | MISSED，退出 3：S8 通过 |
| `exam_timer_resets` | 每次重新打开阅读页都重置开考时间 | CAUGHT，退出 1：S8 “countdown resumes after reload, not reset (3592 -> 3599)” | WRONG_REASON，退出 3：只被原有的 “countdown resumes, not reset” 在退出再返回时发现 |

只在刷新时丢答案的回归，原驱动发现不了；新增的刷新断言让计时重置在刷新这一步就暴露。

单测 `BrowserCounterexamples` 4 项，核对：

- 反例表与比较器表互不重叠，且 `EXPECT` 仍是原来四项；
- 判定逻辑；
- 学生反例只改学生端；
- 刷新反例只注入阅读页。

### 6.3 模考后重试补测（修后）

`retry_after_exam.py` 退出 0：

- S8、X1、X2 通过；
- X1 复盘 [1,1,1]、成绩不变、请求 2 次；
- X2 在 1.5 秒后重试仍可见，返回登录约 14.7 秒。

### 6.4 发现：S8 的既有偶发失败（驱动同步问题，已修）

- **现象**：交接版本上，第二次开始阅读（主动退出、回到概览页之后）偶发失败，表现为以下两种之一：
  - `Element is outside of the viewport`；
  - 点击后没有导航（`waitForURL` 10 秒超时）。

  交接 HEAD 上未加等待的 S8 共 28 次，失败 3 次：

  | 来源 | 失败 / 次数 |
  |---|---|
  | `retry_after_exam` | 1/3 |
  | 循环 | 1/8 |
  | 只在失败时取证的循环 | 1/16 |

  加了取证等待的 13 次全部通过。
- **根因**（已用仓库外临时克隆插桩确认，插桩只在该克隆里，克隆已删除）：
  - 学生从考试页退出回到概览页时，`practice_shell.js` 的 `installListContext` 会在脚本运行后的第二个动画帧执行 `scrollTo(0, 已存位置)`，恢复列表滚动。
  - 实测这次恢复发生在驱动开始操作后约 12 毫秒。原驱动在导航 commit 后立即强制点击，恢复动作正好插在 Playwright“滚到可见”和“点击”之间。
  - 这是页面的正常行为，不是产品缺陷。
- **修复**：只在 `startSection` 点击前等待页面 `load` 再加三个动画帧（2 秒兜底），像人一样等页面稳定后再点。点击方式、断言和预期都没有改。
- **修后同一场景单独循环 16 次，S8 每次都通过。**
  - 其中第 3 次进程退出 1，原因不在 S8：清理检查发现 `repo_state_changed`。这是我在该次运行期间编辑了 `pwa1_unit.py`，被工具如实拦下。之后运行期间不再改仓库。
  - 最终串行验收中，S8 在 `browser_clean`、`retry_after_exam` 和完整检查里也都通过。

## 7. 修后完整验收（工作树，严格串行，每条新目录）

### 7.1 最终一轮

运行前先保存 `git status --short --ignored -uall`，运行后逐字节比对。

| 步骤 | 实际命令（脱敏） | 退出码 | 秒 | 结果 |
|---|---|---|---|---|
| selfcheck | `$P -B $N/pwa1.py selfcheck --out $T/fixed-iso` | 0 | 86.0 | 31/31，`PWA1_SELFCHECK_OK` |
| interrupt_start ×2 | `$P -B $D/interrupt_start.py` | 0, 0 | 9.5, 9.1 | 进程 0、状态 0、缺报告 0、残留 0 |
| repeat_stop | `$P -B $D/repeat_stop.py $T/fixed-drills 6` | 0 | 54.7 | 6/6 ok |
| stop_timing ×2 | `$P -B $D/stop_timing.py` | 0, 0 | 1.5, 1.5 | 空过，见 §4.3 |
| runner_checks | `$P -B $R/runner_checks.py` | 0 | 1.7 | 内含刻意制造的自检失败，D0 被拦下；迟到回报 0.052 秒拒绝 |
| verify contract | `$P -B $R/verify.py contract` | 0 | 0.1 | 5 个 DETECTED |
| verify extra | `$P -B $R/verify.py $T/fixed-extra` | 0 | 44.9 | CX1–CX4 通过；CX4 30 秒时 retry=true |
| retry_after_exam | `$P -B $D/retry_after_exam.py $T/fixed-retry` | 0 | 84.1 | §6.3 |
| **check** | `$P -B $N/pwa1.py check --worktree --require-webkit --out $T/fixed-work` | **1** | 1153.6 | 见下表 |
| compare | `$P -B $N/pwa1_compare.py --base 201afbddf70830db723d3e692eb73e0c5bab7ff7 --worktree --out $T/vs201-work` | 0 | 55.6 | `PWA1_COMPARE_CLEAN` |
| browser clean | `$P -B $N/pwa1.py browser --out $T/cx-clean --only S3,S8,S9,S10,S11,S12` | 0 | 65.7 | 6/6 |
| 4 个反例 | `$P -B $N/pwa1.py browser --out $T/cx-NAME --mutation NAME` | 1, 1, 1, 1 | 29.0, 29.5, 35.2, 35.2 | 全部 CAUGHT（§6.2） |
| 收尾 | `git status … \| cmp`；`git diff --check` | — | — | status 逐字节相同；diff --check 干净 |

总计约 28 分钟。`check --worktree --require-webkit` 各行如下：

| 行 | 结果 | 秒 | 说明 |
|---|---|---|---|
| pwa1_selfcheck | PASS | 89.2 | 31/31，终端与 selfcheck.json 一致 |
| pwa1_unit | PASS | 24.9 | 71 项，无跳过 |
| d0_acceptance | **FAIL** | 260.8 | 60 条 PASS，应为 63；失败的是 `compat_main_vs_candidate`（rc 1）、`compat_ok`、`compat_no_stale_rules`。见 §7.2 |
| pwa1_server_tests | PASS | 6.3 | 5 项，PRIVATE_CONFIG_OK |
| browser_chromium | PASS | 475.2 | 64/64 声明场景 |
| browser_webkit | BLOCKED | — | 本机没有 WebKit 可执行文件 |
| compare_clean | PASS | 60.3 | F0/F5 各自对比，0 差异（responses 249、db 184、c1_cases 6、pwa1_values 89） |
| 4 个比较器反例 | PASS | 55.7–60.0 | `install_flag_leaks`、`old_link_wrong_passage`、`today_value_changed`、`c1_error_only_when_on` 全部 CAUGHT |
| legacy_cdn_hosts | PASS | — | 5 个主机都在 2f3b106e 中被引用；本轮拦截了 3 个 |
| https_contract | PASS | — | 正确配置 READY，9 种错误配置 REFUSED |
| https_site / devices | 待验 | — | 不计通过 |
| cleanup ×5 | PASS | — | 临时根目录已删、无残留进程、无残留浏览器目录、checkout 未变、证据扫描干净 |

结论为 `PWA1_TEST_FAILED d0_acceptance`，退出 1。即使 D0 通过，本机这条命令也会因 WebKit 阻塞退出 2，不会是 0。

### 7.2 D0 兼容比对失败：交接版本同样失败，不是本轮引入

- **对照**：在仓库外新克隆的交接 HEAD 干净副本上，单独跑 D0 验收（UTC 17:19–17:23，即北京时间次日 01:19–01:23）：
  - 退出 1，60 条 PASS；
  - 同样是这 3 条 FAIL；
  - 排序后的 179 条 UNEXPECTED 差异与修后工作树**逐条相同**。

  本轮只改了本目录的 PWA-1 工具，D0 原件和产品代码都没动。
- **差异分布**：teacher 61 条，w5、plain、desktop 各 39 条，另有 `count:study_plan` 7 → 4。集中在“今日任务”的状态与字段、学习计划条数。
- **可能原因（未证实）**：日期窗口。
  - 本容器为 UTC。16:00–24:00 UTC 之间，北京已是次日。
  - D0 用 `beijing_today()` 造数，而被比对的主线版本有部分接口用服务器本地日期 `date.today()` 取“今天”。两边的“今天”不一致，就会出现这类差异。
  - Codex 在 Mac 上的两轮完整检查中 D0 为 63 项全过（见 RECHECK.md），与这一推测相符。
  - 我没有改系统时区，D0 原件也没给子进程传 `TZ`，所以本轮无法在同一时段证实。
- **建议**：在 00:00–16:00 UTC（北京时间 08:00–24:00）之间，或在北京时区的 Mac 上，复跑 `check --worktree` 和同一 D0 对照。
- 此项没有放宽或跳过任何断言，也不计为通过。

### 7.3 新旧对照：同一份新单测跑在交接工具上

把修后的 `pwa1_unit.py` 放进交接 HEAD 的临时克隆（工具保持原样）：

- 71 项中，原有 41 项全部通过；
- 新增 30 项中 29 项失败或报错（failures 9、errors 39，失败的子测试逐个计数，摘要为 23/71）。唯一通过的是 `StopHandler` 中证明 PWA-1.1 回调会取锁的对照项。

修后工具上 71/71 通过。

## 8. 清理证据

- **每次运行**：工具自身的 residue 检查都为 ok（唯一例外见 §6.4 第 3 次，为我本人干扰，已如实记录）。检查项包括：
  - 临时根目录已删；
  - 端口已关；
  - 非回环连接尝试 0；
  - 缺报告 0；
  - 残留进程 0；
  - checkout 未变。

  完整检查的 5 项 cleanup 全部 PASS。
- **收尾核对**：
  - 进程表里没有本轮的 Python、gunicorn、Node、Chromium 进程；
  - 回环地址上没有本轮的监听端口；
  - `git worktree list` 只有主工作树。
- **删除的临时克隆**：本轮在仓库外建的 6 个临时克隆（交接 HEAD 干净副本、插桩副本、旧驱动副本、旧单测副本、演练副本、ruff 对照）已全部删除。演练副本里的一次性本地提交随之删除，从未推送。
- **保留的内容**：会话临时目录里还留着仓库外的 venv 和日志目录，供获准后复跑，不进仓库。
- **仓库状态**：九份交接原件与交接分支未动；仓库里没有新增未跟踪或被忽略的文件（本报告除外），也没有 `__pycache__`。

## 9. 未测与待验（不计通过）

- ~~D0 兼容比对~~：已在提交后正式复跑中确认通过（§12），不再待验。
- **WebKit**：本机没有。`--require-webkit` 在本机为环境阻塞。以下请 Codex 在 Mac 上补验：
  - I3/I14 的 Mac Safari 路径；
  - 全部 64 个场景的 WebKit 版；
  - `browser_extra.py … webkit`。
- **未测**：独立 HTTPS 测试站、真实微信、Mac 系统安装与图标冷启动、Windows、iPad。
- **仍按 DEVICE_CHECK.md 待验**：真实切窗时的监考记录、真实弱网。
- ~~两个预检脚本与 `check --ref`~~：已在提交后正式复跑（§12）。

## 10. 改动文件

全部在 `docs/reviews/student-practice-pwa1-20261219/`，另有两份交接文档。

| 文件 | 增 / 删 | 改动 |
|---|---|---|
| `pwa1.py` | +20 / −1 | `--stop-grace`；`browser --mutation`；所有入口先接管 HTTPS 输入 |
| `pwa1_browser.cjs` | +45 / −3 | 学生端严格核对（S9/S11/S12）；S8 真刷新；`settled()` 点击前等页面稳定 |
| `pwa1_browser.py` | +40 / −4 | `--mutation` 运行与 `counterexample_verdict` |
| `pwa1_check.py` | +63 / −28 | 自检下限 31；`ordinary_env`；交接结论校验；`claimed` 参数；逐步兜底 |
| `pwa1_child.py` | +115 / −41 | `StopRequest`（只赋值、启动后解除屏蔽）；检查点；75 退出；`finally` 写报告 |
| `pwa1_env.py` | +183 / −36 | `stop_child`、`spawn_stoppable`、`Cancelled`、温和停止、可取消的 seed/start、HTTPS 输入接管 |
| `pwa1_https.py` | +67 / −8 | 分段预检与路径脱敏 |
| `pwa1_mutations.py` | +121 / −1 | 4 个浏览器反例与预期表（原 `MUTATIONS`/`EXPECT` 未动） |
| `pwa1_selfcheck.py` | +149 / −2 | 5 项中断演练；原子切换请求 |
| `pwa1_serve.py` | +189 / −90 | 各阶段时限与取消；residue 后单一退出决定；`write_request` |
| `pwa1_unit.py` | +793 / −1 | 30 项新单测（41 → 71），原有 41 项未删未改断言 |
| `PWA_1_2_REPORT.md` | 新增 | 本报告 |
| `docs/CODEX_HANDOFF.md`、`docs/WORKLOG.md` | 顶部各加一条 | 本地交接 |

合计 11 个工具文件 +1785 / −215（相对交接 HEAD）。删除行均为被替换的实现或文档字符串，没有删除任何断言。`ruff check --no-cache` 对改动的 Python 文件全部通过；`git diff --check` 干净。

## 11. 下一步

1. 负责人审阅本报告。获得授权后提交两次，并推送到 `claude/pwa-1-2-fixes`（推送仍需明确授权）：
   - 一个修复提交：本目录工具与报告；
   - 一个纯文档提交：交接文档。
2. 提交后，按任务书第 6 节在干净副本上串行复跑：
   - `selfcheck`；
   - `check_preflight.py`、`config_modes.py`；
   - `check --worktree` 与 `check --ref <FIX> --require-webkit`；
   - `201afbdd → FIX` 对照。

   D0 那一步请选 00:00–16:00 UTC 之间，或在北京时区的 Mac 上跑。
3. Codex 在 Mac 上用 `--require-webkit` 补验 WebKit，并独立复验。
4. 停在 PWA-1.2：不合并 main，不部署，不上传或发布小程序，不进入 PWA-2。

## 12. 提交后正式复跑（2026-12-20，修复提交 `891526e81596c51ca96dbfffed89a1d3d8e272dc`）

按任务书第 6 节“获得提交授权后”执行：

- **环境**：仓库外新克隆一份，检出修复提交（分离 HEAD）。工作树干净，`git diff --name-status H FIX` 只有本目录 12 个文件，`git diff --check H FIX` 干净。
- **运行方式**：新临时目录，严格串行。UTC 00:05–00:43（北京时间 08:05–08:43）。

| 步骤 | 实际命令（脱敏） | 退出码 | 秒 | 结果 |
|---|---|---|---|---|
| selfcheck | `$P -B $N/pwa1.py selfcheck --out $T/committed-iso` | 0 | 85.5 | 31/31 |
| check_preflight | `$P -B $D/check_preflight.py` | 0 | 7.6 | 普通步骤与依赖探针都没拿到路径；`--worktree`、`--ref` 都退出 2、`['blocked']`、有摘要、无未处理的 TypeError |
| config_modes | `$P -B $R/config_modes.py` | 0 | 7.1 | 两种模式下错误配置都是 blocked，部分检查退出 2 |
| check worktree | `$P -B $N/pwa1.py check --worktree --require-webkit --out $T/committed-work` | **2** | 1053.8 | `PWA1_ENV_BLOCKED browser_webkit`，唯一非通过项是本机没有 WebKit |
| check ref | `$P -B $N/pwa1.py check --ref $FIX --require-webkit --out $T/committed-ref` | **2** | 1050.1 | 同上 |
| compare | `$P -B $N/pwa1_compare.py --base 201afbddf70830db723d3e692eb73e0c5bab7ff7 --candidate $FIX --out $T/vs201-ref` | 0 | 49.0 | `PWA1_COMPARE_CLEAN` |
| 收尾 | `git status --short --ignored -uall \| cmp` | — | — | 逐字节相同 |

两次完整检查的各行结果一致：

- **全部 PASS**：
  - 自检 31/31；
  - 单测 71/71；
  - **D0 63 项全过**（`W6_D0_ALL_PASS`，compat rc 0，4 个 D0 反例 rc 1）；
  - 服务端 5 项；
  - Chromium 64/64（432.0 / 442.0 秒）；
  - 比较器 0 差异，4 个反例全部 CAUGHT；
  - CDN；
  - HTTPS 契约；
  - 清理 5 项。
- **BLOCKED**：WebKit。
- **待验**：`https_site`、`devices`。

**D0 结论**：§7.2 的失败发生在 UTC 17:xx（北京次日凌晨）。代码不变，换到北京白天时段，D0 就 63 项全过。这证实了失败来自运行时段造成的日期差，不是 PWA-1.2 的改动。被比对的主线版本混用北京日期与服务器本地日期，这是既有问题，不在本轮范围内，也没有改产品代码；是否另开任务由负责人决定。

复跑结束后：

- 没有本轮残留进程或端口；
- 仓库外的克隆已删除；
- 本地仓库工作树仍干净。

仍待验（不计通过）：

- WebKit：请 Codex 在 Mac 上用 `--require-webkit` 补验；
- 独立 HTTPS 测试站、真实微信、Mac 安装、Windows、iPad、真实切窗与弱网。
