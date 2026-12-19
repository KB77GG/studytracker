# PWA-1 隔离后端操作单（自动生成，不含任何口令或身份材料）

- 地址：http://127.0.0.1:<port>/practice/app/ （仅本机回环）
- 预设：F3: D=on L=a I=on Q=off
- 测试库：本次临时目录内的 SQLite，停止后连同目录删除
- 自动停止：2026-12-19T05:49:01+00:00（UTC）
- 进程：supervisor pid <pid>；状态见同目录 status.json

## 停止

1. 在运行 serve 的终端按 Ctrl-C；或在另一终端执行 `kill -INT <pid>`。
2. 等待终端打印 residue 结果，status.json 的 state 变为 stopped，且 residue.ok 为 true。
3. 浏览器里仍打开的页面会变为无法连接，这不代表账号退出。

## 切换预设（同一端口、同一临时库、同一密钥，相当于一次服务重启）

`$P -B docs/reviews/student-practice-pwa1-20261219/pwa1.py switch --out <tmp>/serve-ex --profile off|desk|install|qr|F6-revoke-a|F6-no-list|F6-all-off`

## 合成账号

只在启动 serve 的交互终端显示，不写入本文件或任何日志、截图、报告。
