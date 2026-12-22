# Sage Path 学生桌面端 · 合成复测

从干净的 Git 检出根目录执行，适用于 Linux 和 macOS。仅使用仓库跟踪的代码、网页资源和合成数据。工作树不能放置 .env、app.db 或 instance。需要 Bash、Git、ps、Python 3.13 及仓库 requirements.txt 对应的环境。默认使用本仓库 .venv/bin/python，也可设置 PRACTICE_PYTHON 为已准备好的解释器绝对路径。Node 校验另需 Node ≥22.13 和 desktop/package-lock.json 对应的本机开发依赖，包括 TypeScript、Node 与 Electron 类型。脚本不安装依赖，不启动 Electron。

```bash
set -eu
R=docs/reviews/student-practice-w6-20261218/d1-12/portable
bash "$R/run.sh" units
for mode in reading listening exam; do bash "$R/smoke.sh" "$mode"; done
bash "$R/node.sh"
```

- Python 选集在临时目录运行，使用合成 SQLite 和网络拦截。仅在模板开关测试中读取 Git HEAD 的 config.py 默认值。检查 PRIVATE_CONFIG_OK、跳过项及排除的写作素材用例。
- 启动检查复用仓库内 PWA-1 和 W6 D0 工具。每场只在 127.0.0.1 随机端口验证合成服务及桌面入口，检查 ENTRY 200、LAB_OK 和清理记录。没有登录或完成练习。
- Node 在临时目录编译，测试用事件替身模拟桌面窗口与电源。检查 ORDER_CHECKS 3912、SUBJECTS_OK 和测试失败数为零。未覆盖真实前台切换、休眠、锁屏或全时长模考。
- 每次成功结束应有 D112_CLEAN_EXIT。若依赖、端口或权限不具备，请记录具体阻塞及未执行项目。勿替换为实际服务或真实材料。
