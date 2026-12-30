# D5.17 主审 · Electron macOS arm64 原件的构建来源

2026-12-28。**官方主 ZIP 的构建来源验签通过。Sage Path 仍禁止分发。** 对照[执行报告](../../../../desktop/provenance/README.md)、[核验器](../../../../desktop/provenance/verify.py)和 [D5.16 主审](../d5-16/README.md)。此次解决了缺可信根导致的验签未完成。保留历史记录，不把本次结果回填为 Apple 签名、源码审核或重新链接通过。

## 独立结论

1. D5.12 留存的 `electron-v45.8.2-darwin-arm64.zip` 经主审重新计算 SHA-256 为 `4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e`。用 [GitHub 声明页 83247560](https://github.com/electron/electron/attestations/83247560)公布的 HTTPS 下载入口，执行和主审分别取得同一声明。匿名 REST 查询遇到 403，未使用登录、令牌或新 ZIP。未保存签名跳转链接。
2. 两侧分别以空 HOME 和本机 GitHub CLI 2.87.3 运行 [gh attestation trusted-root](https://cli.github.com/manual/gh_attestation_trusted-root)，只用了公共 Sigstore 的一行 JSONL。与官方默认 TUF 目标逐字段相等，原目标摘要、长度、缓存四份元数据版本及时间均已核对。多行缩进的单一 JSON 目标直接作为 JSONL 时未通过解析，以官方命令输出的单行形式完成验证。未改变系统信任。信任起点为本机已有工具及其默认 TUF 配置，工具自身供应链未另外审计。
3. 主审在禁止联网、隔离 HOME、限制写入的子进程用 [gh attestation verify](https://cli.github.com/manual/gh_attestation_verify) 分别按精确证书身份和签发工作流验证，两次都退出 0。另核证书实际内容，检查签发方、仓库及组织 ID、入口与复用工作流、GitHub 托管运行器、提交、标签和任务，对照签名载荷及时间戳。执行核验器在独立取件后使用精确证书身份并核对 22 个证书字段。只认 verificationResult 内经验证的证书、时间和声明。未把匹配规则当作证书。
4. [任务 50204567296](https://github.com/electron/electron/actions/runs/50204567296/attempts/1) 第 1 次执行，macos-publish.yml 调用 pipeline-segment-electron-publish.yml。来源、构建配置和签发提交均为 `829b69e8cb3579771a0412e5ba35f46aabc55de8`，标签 `refs/tags/v45.8.2`。Rekor 时间 `2026-12-18T03:21:24Z`，即北京时间 11:21:24。8 项签名输出与[发布清单](https://github.com/electron/electron/releases/expanded_assets/v45.8.2)逐项一致，只核验主 ZIP 的实际字节。其余七份含独立 FFmpeg 包均未下载。
5. 这是历史快照。公共 TUF timestamp 的有效期至 `2027-01-03T13:19:49Z`。离线重放不能反映未来变化。做新的交付决策应另取当时有效的信任元数据，按新版工具及对象重新审核并保留旧快照。

## 上游材料询证

[任务页](https://github.com/electron/electron/actions/runs/50204567296#artifacts)另外显示八项运行工件，名称与签名语句中的八项发布产物完全不同。只留存公开名称、显示大小和摘要，未登录或下载运行工件。阶段目录 B 下 `qa/public.json` 可查完整对照。

| arm64 非商店版 | 能做什么 | 尚缺什么 |
|---|---|---|
| `object-checksums.darwin_arm64.json`，12.5 MB，页面摘要 `23b83d11…` | 按[构建统计脚本](https://github.com/electron/electron/blob/v45.8.2/script/build-stats.mjs#L186-L195)按路径列对象的字节数与 SHA-256。获得后可供候选复建比对。 | 摘要不能用于链接，也不能单独确认哪些对象参与最终目标。归档本身未检查。 |
| `generated_artifacts_darwin_arm64`，524 MB，页面摘要 `54d6dca9…` | [收集脚本](https://github.com/electron/electron/blob/v45.8.2/script/actions/move-artifacts.sh#L107-L126)按存在性归集发布包、头文件和若干构建日志等，另有条件收集的源码类工件。 | 该发布配置关闭测试工件。不能由总量或名称断言有完整树、响应文件或可重链接对象。 |

旧版[构建参数问答](https://github.com/electron/electron/issues/48097#issuecomment-3195755852)与[一般许可讨论](https://github.com/electron/electron/issues/34236#issuecomment-1209935274)不能作为本版本回执。按 [Electron 官网](https://www.electronjs.org/community)选一般询证邮箱，请项目组将问题转交发布维护者。用户确认的主题和正文冻结于 `B/inquiry.txt`，SHA-256 `43dd138ae8f22c69402b75a98df72166f5cd460c8395ee60d3061c265c79960c`，不附文件或内部信息。执行树 [inquiry.md](../../../../desktop/provenance/inquiry.md) 是内部备选与回件判读说明，不能代替确认稿。

截至主审，Gmail 插件已显示安装，但读取资料与发件身份返回 USER_NOT_LOGGED_IN。**邮件未发送**。用户选择连接的邮件插件并指定发件账户，未授权改用其他身份。后续核连接和账户，先检索相同收件人及主题的已发件，确认没有已发副本后按确认稿仅发一次。不得自动转为公开帖子。答复、来源、是否允许转交、真实取件及独立重建分别核验。

## 重放与边界

```zsh
B=/Users/REVIEW_USER/.local/share/studytracker/sage-provenance-20261228
cd "$B/qa"
source ./env17.sh
shasum -a 256 -c evidence.sha
(cd "$B/work" && shasum -a 256 -c evidence.sha)
"$P" -IB seal17.py full
"$P" -IB audit17.py full
zsh run17.sh
(cd "$V" && shasum -a 256 -c "$B/qa/full.sha")
```

- 主审 `qa/review17.py` 双策略通过，14 组真实 gh 拒绝，另一个相同签名载荷的 JSON 排版对照通过。`qa/cli17.py` 核验器黑盒 3 组正例均确认来源且保持阻断，48 组反例均拒绝。Ruff、9 组专项、D5.16 的 7 组及 D5.14 的 8 组回归通过。核验器退出 2 表示已验来源仍然阻断，退出 1 表示验证失败。两侧结果逐字节相等，输出摘要 `4c7fd73b77c3662b46a30d82793d5cf1fed7b6758cf296fee8d44c3eb20705e9`。
- `B=/Users/REVIEW_USER/.local/share/studytracker/sage-provenance-20261228`。`B/Sage-Path-D5.17.html` 离线验签回执，SHA-256 `23ced2c827d052d061c696517ac9be0aa6303456138402a6fc8b0e217563551e`。Chromium、WebKit 各测 1200、390、320 像素，键盘、文本、无外部请求及无发送入口均通过。重放不联网。另行查公开信息时，`"$P" -IB fetch17.py` 与 `"$P" -IB public17.py` 从官方公开页面复核声明和任务资料，未纳入默认离线测试。
- `qa/evidence.sha` 39 件，摘要 `5f072fd6fe3b402e7a657916842f68553bcdf6110cec71ef148bd04e17fb1a03`。`work/evidence.sha` 22 件。`qa/reviewed-source.sha` 165 件，摘要 `97f346cf921d828f6344821f76bb00067f263204ed2182bf153268fee37ac7ef`。加两份交接及本报告共 168 件。
- 仅本机。声明的 resolvedDependencies 只列 Electron 提交。完整构建回执仍 0/5，接收者证据 0/8，保留 12 项阻断。无真实重建、重链接、Apple 签名、公证、生产或分发动作。后续允许的独立开发先做离线回件检查与合成演练，不能从回信或文件名自动批准任何事项。
