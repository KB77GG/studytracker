# 学生刷题网页 W0–W3 远端代码审阅

本分支供代码审阅和隔离测试，包含首页、题库、普通阅读、普通听力、交卷复盘及关联的权限和旧端适配。分支名中的微信扫码登录是后续工作，本次没有接入扫码、发布小程序或更改部署工作流。

## 审阅范围

从仓库根目录比较已提交的版本。完整历史拉取后使用下列基线。浅克隆只含一个提交时先补齐历史。

```sh
base=675e9426c49f2f2b516bb318fe3e71e6387eb61a
git diff --stat "$base" HEAD
git diff "$base" HEAD -- api services templates static/js miniprogram app.py config.py models.py toefl_practice.py
```

- 检查 `api/study_desk.py` 与 `services/practice_access.py`。新版桌面默认关闭，试点名单只约束新版入口和专用接口。请单独复核共享的旧登录、姓名核验、课堂、教师、家长、模考和微信路径。
- 检查 `services/practice_materials.py` 与 [反代示例](../student-practice-w2-20261216/practice-proxy.conf)。关注直接取件、分段取流、撤权、跨用户缓存及交卷前的答案裁剪。示例仅供审阅。实际配置需另外排查优先级更高的直出路径、重写及外层缓存。
- 检查 `services/practice_{rounds,versions,feedback}.py`、`api/practice_history.py` 及 `static/js/practice_{resume,delivery,redo,account}.js`。重点复核双页冲突、换人、回执丢失、重复点击、主动重做、错版处理，以及教师看到的篇节、来源与成绩。
- 反馈时请注明严重程度、文件与行号、复现步骤、受影响的旧入口和建议的最小改动。无需连接生产服务或使用真实账号。

## 请优先复核的兼容性问题

本分支用于审阅，暂不合入主线。关闭新版桌面不能恢复过去的姓名登录权限。请先检查以下两个原有回归用例，保持其原始的返回值要求。

1. `tests/test_reading_study_tasks_app.py` 的 `test_miniprogram_home_detail_and_webview_keep_capability_and_read_only_dates`。小程序用已登录身份拿到精读作业链接后，新打开的内嵌网页没有浏览器登录会话。原版允许按任务凭据进入，当前分支返回 403。请比较 `services/practice_materials.py` 的全局材料检查与 `services/reading_study_tasks.py` 的单任务校验。解决方案需保留任务归属、篇节、有效期、只读限制和跨账号拒绝。
2. `tests/test_reading_study_app.py` 的 `test_review_page_is_registered_and_protected`。未登录访问精读记录页，原版重定向至登录页（302），当前分支直接拒绝（403）。核对全局检查和原有登录流程的顺序。

在安装好依赖的独立检出目录复现。下述 12 项测试在基线全部通过，本分支有上述两项失败。不使用真实身份、数据库和外网服务。

```sh
"${PRACTICE_PYTHON:-.venv/bin/python}" -B docs/reviews/practice-web-batch1-20261126/run_tests.py \
  tests.test_reading_study_app tests.test_reading_study_tasks_app tests.test_reading_study_task_ownership
```

## 本地复测

使用单独的检出目录，安装项目的 Python 依赖。浏览器测试还需 Node.js、Playwright、Google Chrome、Playwright WebKit 和 FFmpeg。默认使用仓库内的 `.venv/bin/python` 和 `node_modules`，也可用绝对路径设置 `PRACTICE_PYTHON` 和 `NODE_PATH`。以下命令在临时目录生成低音量的合成音轨，测试播放、定位与交卷状态，无法验证原音与文本是否相符。

```sh
set -e
export PRACTICE_AUDIO_DIR="$(mktemp -d)"
ffmpeg -nostdin -v error -f lavfi -i 'sine=frequency=220:sample_rate=24000:duration=420' -af volume=0.02 -b:a 32k "$PRACTICE_AUDIO_DIR/ielts10_test1_s1.mp3"
docs/reviews/student-practice-w2-20261216/w2 access
node --test tests/test_practice_wx_media.js
docs/reviews/student-practice-w3-20261216/w3 check
"${PRACTICE_PYTHON:-.venv/bin/python}" -B docs/reviews/student-practice-fixes-20261216/regress.py
```

`w3 check` 使用临时 SQLite、合成身份和回环地址，依次跑账号覆盖、接口、浏览器和设备模拟。回归工具默认检查检出版本，`--baseline` 对照原始基线。模拟无法代替实体设备、真实网络和线上代理复核。

## 素材范围

本次增量不含学校标志、真实榜单数据、校园照片、试题截图、原始录音、机器环境和本机交接。未提供展示数据时登录表单仍可用，地图进入缺数据状态，首页照片留空。需要完整素材的 `w2 login` 和 `w2 screens` 不列入本次远端验收。登录图标和桌面图标使用 [Lucide](../../../static/vendor/lucide/LICENSE)，地图轮廓来自 [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/)，经 world-atlas 和 D3 投影。
