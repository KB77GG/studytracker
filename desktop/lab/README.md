# Sage Path 学习桌 · D5.9 独立内测目录

仅供本机合成验收。先构建，再使用产物根部的 **Sage Path.command**。源码树同名文件是构建模板。操作、搬移、恢复和错误处理见 [使用说明](USAGE.md)，构建时会将它放到产物根部的 README.md。

## 从专用工作树构建

在已核对 D5.8 增量和本轮清单的 J 树运行。示例创建私有的一次性父目录，OUT 本身必须不存在。请用物理绝对路径，父目录不能通过符号链接访问。不要在日用树、依赖源、云盘或共享位置构建。

```zsh
cd /Users/REVIEW_USER/Desktop/sage-path-runtime-20261227
P=/Users/REVIEW_USER/Desktop/studytracker/.venv/bin/python
D=$(mktemp -d /private/tmp/sage-local.XXXXXXXX)
OUT="$D/Sage Path 本机内测"
"$P" -IB desktop/lab/build_runtime.py "$OUT"
"$OUT/Sage Path.command" --check
```

成功时输出 manifest.json 的 SHA-256。先在目标父目录内创建私有临时目录，检查材料、编译一次 TypeScript，固定两个运行环境的文件树摘要，验证解释器、关键导入、时区与入口，最后用 macOS 的独占重命名发布到新路径。已有空目录、文件和链接都会被拒绝。正常报错、Ctrl+C、TERM、HUP 时清理构建临时目录。断电、强杀可能留下隐藏的 .sage-build- 临时目录，不会把半成品放到 OUT。不要复用或扫删旧目录。

### 仅构建期需要的本机输入

- J 树的桌面源码、锁文件、合成夹具与 [逐件导出清单](export.sha256)。无需联网或安装，单独检出 HEAD 缺少增量。构建器不读取 Git 索引。更新源码要重新审阅相关条目并同步清单及其固定摘要，不能按扩展名批量纳入新文件。
- 上述 Python 3.13 虚拟环境的解释器和 [明确列出的纯 Python 发行包](runtime_inputs.py)。按版本、RECORD 和文件类型提取。SQLAlchemy、MarkupSafe、charset-normalizer 走纯 Python。没有引入原环境、入口脚本、缓存、.pth、Pillow 或整套开发依赖。
- `/Users/REVIEW_USER/.local/share/uv/python/cpython-3.12.13-macos-aarch64-none` 的 arm64 可执行文件、标准库子集与许可。SQLAlchemy 会查询 sysconfig，故只保留 ABI 字段和系统时区目录。隔离模式不依赖 PYTHONTZPATH。
- `/Users/REVIEW_USER/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/lib/python3.12/site-packages` 的 cryptography、cffi、pycparser 及两份原生扩展。检查原件的架构及哈希。原生文件与 wheel 的 RECORD 摘要有差异，单独固定本机已签原件摘要。未改变 Mach-O 或签名。
- `/Users/REVIEW_USER/.codex/worktrees/sage-claude-review-20261222/studytracker/desktop/node_modules` 中 TypeScript 7.1.2、Apple 芯片编译器、Node 类型 24.19.5 与 Electron 45.8.2。构建验证锁文件和版本，完整保留 Electron dist 及框架内部链接。编译临时链接随构建目录回收。检测到原生输入有系统隔离标记即停止。

## 运行边界和复验

约 322 MiB，其中 Electron 原件约 259 MiB。保留 macOS 13+、Apple 芯片原生终端、系统 Perl 的 Digest::SHA、JSON::PP、Fcntl、系统库和时区资料、Daniel 英音、say、afconvert 为前提。仅在本机 macOS 27.0.1 验证。启动时清空外来环境，在执行内置 Python 之前核对清单、权限、内容、文件类型和内部链接。只容许额外的普通 .DS_Store。入口自身摘要按清单声明将 pin 行还原为模板值后计算。入口与清单同属本机可信副本，无法抵御一并替换或本机同权限恶意进程。

运行时不使用 Git、编译器、外部 Python、Node 安装或历史树。每轮把已验收的编译结果复制到独立临时 app，沿用真实 D5.7 入口、批准文件、TLS 校验和 D5.8 双层监督。Python 3.12 未导出 os.waitid，使用 Darwin 的 waitid 与 WNOWAIT 保留组长直到最后一次进程组清理。只有 D0/PWA1 隔离子进程会在网络护栏、临时配置就绪后加载服务副本。服务只监听 127.0.0.1，临时证书不装入系统。

导出 216 个服务源码文件、9 个页面与片段、85 个静态资源及许可。无原配置、题库、勘误数据、数据库或个人资料。api/tts.py 含硬编码敏感配置，与 api/azure_tts.py 一并排除，临时树只为二者提供无路由蓝图。听力判分器会先读取四个勘误项，启动器只在临时树生成不会命中合成卷的占位值并核对来源。缺少占位会导致交卷失败，因此以下交卷回归必须单独验证。

```zsh
shasum -a256 -c desktop/lab/export.sha256
"$P" -IB -m ruff check --no-cache desktop/lab
"$P" -IB -m ruff format --no-cache --check desktop/lab
TMPDIR="$D" "$P" -IB desktop/lab/test_runtime.py
"$OUT/python/bin/python3.12" -IB desktop/lab/test_lab.py
"$OUT/python/bin/python3.12" -IB desktop/lab/test_submit.py
```

- 构建回归在一次性目录两次构建，比对摘要，测试中文空格路径、坏文件、缺件、越界链接、额外启动钩子、失败清理、独占创建及不写回原目录。约需额外 650 MiB。
- 启动回归使用已校验目录的解释器，覆盖中断、互斥、临时资料归属和两次真实服务恢复。交卷回归另开一次性 HTTPS 会话，提交并重看听力、阅读和词汇，核对成绩、回执和单笔落库。常规 --check 不交卷。以上均不开 Electron。
- 主审另在独立副本运行 `"$OUT/Sage Path.command" --hidden` 做真实 Mac 静音窗口和恢复复验。不要并发占用同一副本。

## 外发仍阻塞

- 未拆分服务端。app.py、模型、api/__init__.py 按原依赖关系加载，仍含小程序接口、教师与管理、试卷、监考、评分及外部服务适配代码。路由隔离不等于可公开这些源码。真实配置、云服务和正式开关不在本轮范围。
- manifest.json 的 licenses 列出随附许可，含 Python、Electron、Chromium、第三方包、两份字体 OFL、Lucide 与 Motion 两份许可。二维码库许可在源码头部。openpyxl、et_xmlfile 本地只有 MIT 元数据，缺独立许可文本。还需核实内嵌库、原生扩展来源、图像和源码再分发权。certifi/cacert.pem 是 requests 依赖的公共根证书集。原生扩展含上游 CI 编译路径字符串，未发现对本机账号目录的依赖。
- 未打包 Electron.app 原件和副本的严格签名验证均提示资源封印不完整，不能据此声明可分发。未签名、公证、封装或上传。第二台 Mac、系统安全策略、跨设备复制、音质及正式环境均待另行授权和验证。遇到系统拦截请停止，不得关闭安全校验或清除隔离标记。
