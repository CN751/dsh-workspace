# archive/patches-2026-12 — 已失效的一次性补丁（仅历史）

2026-12-13 为让旧插件在 DSH 0.3.0-rc.1 启动而写的临时脚本与宿主摘录。
**不要重跑**：它们修改的是当时旧版本的 `node_modules` 文件布局，现在目标代码已不存在；
而且会直接改写已安装依赖。

| 文件 | 当时用途 | 现状 |
| --- | --- | --- |
| `patch-typert.mjs` | 给 typert dist 的 `Tool` 加 `optional` 注解，绕过 rc.1 阶段丢注入 | 已随 `@deepseek-ai/dsh-typert-protocol` 0.3.0-rc.1 修复 |
| `patch-archive-manager.mjs` | 给 archive-manager 打 1.8.2 兼容补丁 | 已随 `@michengai/dsh-archive-manager` 1.8.2 官方修复 |
| `instrument-am.mjs` | 往 archive-manager 注入调试日志（写 `am-error.log`） | 日志文件已删除；脚本仅调试用 |
| `scan-am-ctx.mjs` | 扫描 archive-manager 的上下文调用 | 只读探查 |
| `plugin-manager-index.js` | 宿主 plugin-manager 模块源码摘录 | 参考快照，随版本可能过期 |
| `pm-tools.js` | 宿主 plugin-manager 工具定义摘录 | 参考快照 |
| `pm-typert-host.js` | 宿主 typert 主机侧模块摘录 | 参考快照 |
| `widen-req.mjs` | 放宽插件 manifest 中 `@deepseek-ai/dsh-*` 版本范围（备份写到 `archive/evidence/ext/`） | 迁移期临时手段，勿用于新插件 |
| `widen2.mjs` | 放宽 `engines.dsh` / peer 范围（精简变体） | 同上；正常安装由 profile postinstall 兜底 |

核验记录：typert 包版本 0.3.0-rc.1、archive-manager 1.8.2；旧补丁标记
（`optional: true` 注入、AM 调试钩子）在当前安装中均不存在。
