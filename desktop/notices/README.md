# D5.15 · 关于 Sage Path

**仅在本机内部审阅，不得分发。** 这是独立离线原型。Sage Path 0.5.11（511，macOS arm64）仍为预检样本。没有改动应用、预检入口或系统保护。[D5.14 的 12 项限制](../compliance/materials.json)全部保留，状态始终为 `blocked`、`deliverable=false`。本页不作法律结论。

## 查阅和演练

1. 在本机浏览器单独打开私有目录中的 `Sage-Path-D5.15.html`。可以只在本机私有位置移动、改名。无需其他文件或服务。页面要求顶层 `file:` 文档与脚本支持，首页点「第三方许可与源码」。
2. 从「许可原文」打开 Electron 45.8.2 的 MIT 文本，或按名称、编号、编号范围检索 501 条声明。可试 `FFmpeg #108`、`Symphonia #398–409`、`BoringSSL`。同名项不合并。Tab 进入目录后用上下键、Home、End，回车阅读。阅读时按 Tab 可进入正文滚动，Esc 或「返回」回到原条目。搜索框内 Esc 清空搜索，「返回关于」清空本轮状态。
3. 在「源码与取件演练」查看正式材料缺口和分发限制。归档、摘要、获取渠道、备用联系、可用期限、条款审核、独立取件及重链接验证均待补。任何取件失败都不能通过该页索取正式资料。请保持应用和系统原状。
4. 只用本页的三份纯文本。分别点击「保存文本」，保存到同一空文件夹。选择「选择文件并核验」，一次选回三件，顺序不限。展开文件名可查看内置字节数、SHA-256 和本次实测值。自动重名加后缀也会被拒绝，请换空文件夹重新保存。不要选个人文件、正式资料或其他清单。重新保存、重新选择、取消、清空演练或离开演练均清除旧结果。手动保存的文件由浏览器保留，页面无法替你删除。

演练只识别虚构的 `SIM-A / TRY-07 / PAPER`。文件为 UTF-8、LF 换行、末尾一个换行。固定值写在 [drill.js](drill.js)，和所选文件独立。目录样例也必须逐字节匹配，不能提供任何校验规则。各件独立检查标识、版本、构建号、架构、名称、长度和实际字节 SHA-256。只读一次选择中唯一同名且不超过 256 字节的候选，超过 12 件整批不读。接受结果必须恰好三件全部匹配。需要浏览器支持 File API 和 Web Crypto。演练不上传、执行、解压、重建或重新链接，无持久状态或放行功能。匹配仅说明本次选回了指定的演练文本。

## 本机生成与复验

用已有环境。在可信工作树根运行以下命令。首次生成由执行方将标准输出重定向到私有成品路径。冻结后只生成临时副本并比较，保留成品。

```zsh
N=/Users/REVIEW_USER/.local/share/studytracker/sage-notices-20261227
source "$N/qa/env15.sh"
cd "$T"
umask 077
export TMPDIR="$(mktemp -d "$N/work/recheck.XXXXXXXX")"
(cd "$N/inputs" && shasum -a 256 -c "$N/source/licenses.sha")
(cd "$C/qa" && grep '  catalog.json$' evidence.sha | shasum -a 256 -c -)
grep -Ev '  docs/(CODEX_HANDOFF|WORKLOG)\.md$' "$N/source/base.sha" | shasum -a 256 -c -
shasum -a 256 -c "$N/work/final.sha"
"$P" -IB -m ruff check --no-cache desktop/notices
"$P" -IB -m ruff format --no-cache --check desktop/notices
"$P" -IB desktop/notices/test_generate.py
"$P" -IB desktop/notices/generate.py > "$TMPDIR/check.html"
cmp "$TMPDIR/check.html" "$N/work/Sage-Path-D5.15.html"
shasum -a 256 "$N/work/Sage-Path-D5.15.html"
node desktop/notices/test_page.cjs
git diff --check
```

首次生成命令为 `"$P" -IB desktop/notices/generate.py > "$N/work/Sage-Path-D5.15.html"`。使用 Python 3.13 标准库，不接受自选路径或额外参数。先核对上述清单及主审独立保存的冻结值。失败时不得使用重定向留下的空文件。不要在仓库内生成 HTML 或复制第三方原始材料。

- [generate.py](generate.py) 固定读取同一用户私有目录下的两份原件、上阶段索引及本树的 D5.14 清单。核长度、摘要与路径，再核每项原始 `pre` 摘要、标题、编号。实体只解码一次，转义进不可执行 JSON。原始 HTML、链接、样式与脚本均不加载。正文通过 `textContent` 呈现，原文中的网址只作为文字。页面使用内联样式与脚本摘要限制可加载内容。
- [test_generate.py](test_generate.py) 独立解析正文并测试异常输入和重复生成。[test_page.cjs](test_page.cjs) 使用已有 Playwright 与指定的静音、无头、开沙箱 Chromium，在私有临时目录换名离线复验，包含保存、选回、文件错配、读失败、延迟结果与快速切换回归。只使用合成夹具。测试运行时浏览器配置和下载文件位于临时目录。
- 原件、索引、生成器、冻结清单和 HTML 本身必须有独立可信的来源。内置对照表不能证明页面本身未被替换。未验证其他浏览器、第二台设备、签名、公证、正式取件、业务集成或实际发布。详见 [D5.14 主审记录](../../docs/reviews/student-practice-w6-20261218/d5-14/README.md)。
