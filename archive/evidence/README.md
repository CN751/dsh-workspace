# archive/evidence — 宿主与迁移现场证据

排查期间从 DSH 安装包、CLI 包和 profile 中导出的参考材料与截图。只作证据保留，
内容对应当天的安装版本，之后可能过期。

| 内容 | 说明 |
| --- | --- |
| `dsh-pkg.json` | `@deepseek-ai/dsh` 包快照（CLI 侧） |
| `asar-dsh-package.json` | `app.asar` 内 `dsh/package.json` 快照，确认版本 0.3.0-rc.1 |
| `ext/api-catalog.js`、`ext/dsh-cordis-host-runner.js` | 宿主 Cordis 运行时/API 目录摘录 |
| `ext/tools-lib-*.js`、`ext/tools-src-*.ts` | 宿主 tools 模块的编译产物与类型源码摘录 |
| `ext/host-typert-package.json` | typert 包信息（当时 0.3.0-rc.1） |
| `ext/widen-*.json` | 运行 `widen-req.mjs` 前备份的插件 manifest（改名后） |
| `ext/gui-after-upgrade.png` 等 | DSH GUI 升级/对话验证截图（3 张） |

2026-12-13 清理：`ext/host-cordis.json`、`ext/host-dsh-pkg.json`、
`ext/host-typert.json` 三个 0 字节抓取失败文件已删除。
