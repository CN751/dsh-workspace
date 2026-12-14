# DSH 工作区（Downloads\DSH）

DSH 0.3.0-rc.1 的实验与取证工作区。**唯一可交付代码**是
[`local-plugins/dsh-tool-search-lite`](local-plugins/dsh-tool-search-lite)，
其余内容都是历史脚本、现场证据或与本任务无关的归档。

这里没有根 `package.json`；每个脚本都硬编码了本机绝对路径，
只适合在当前机器上使用。目录已纳入 git（`main` 分支），大体积的
`archive/pubg/` 截图被忽略。

## 目录

- [目录结构](#目录结构)
- [环境要求](#环境要求)
- [安装](#安装)
- [插件：dsh-tool-search-lite](#插件dsh-tool-search-lite)
  - [开发命令](#开发命令)
  - [线上装载与同步（重要）](#线上装载与同步重要)
- [测试与验证](#测试与验证)
- [工具脚本](#工具脚本)
- [归档说明](#归档说明)
- [恢复方式](#恢复方式)
- [当前健康状态](#当前健康状态)

## 目录结构

```
DSH\
├─ local-plugins\dsh-tool-search-lite\   ★ 唯一源码：search_tools 插件
│   ├─ index.js                          工具注册适配层
│   ├─ lib\core.js                       纯函数：匹配、排序、报告
│   ├─ test\core.test.js                 13 个 node:test 用例
│   ├─ scripts\verify-plugin.mjs         假 ctx 冒烟（注册 + 三类调用）
│   ├─ README.md / docs\DETAIL.md        插件说明与细节文档
│   └─ package.json / cordis.patch.yml / locale\（en、zh）/ icon.svg
├─ tools\
│   ├─ README.md                         脚本用法与读写性质
│   ├─ asar\                             app.asar 只读检查工具（8 个）
│   └─ compat\                           插件版本兼容查询（4 个；widen-* 已归档）
├─ archive\
│   ├─ backups\                          重构前插件快照（tar.gz）
│   ├─ patches-2026-12\                  已失效的一次性补丁 + widen 脚本（仅历史）
│   ├─ pubg\                             PUBG/BattlEye 排障残留（与 DSH 无关，git 忽略）
│   └─ evidence\                          宿主源码摘录、widen 前 manifest、截图
└─ README.md
```

## 环境要求

- Windows：Junction 装载和下文所有绝对路径都按本机配置，换机需同时改路径。
- DSH 运行时 `0.3.0-0 ≤ x < 0.4.0-0`（`engines.dsh`；本机 0.3.0-rc.1）。
  `engines.dsh` 不满足时 profile 会拒绝加载，低于 0.3.0-0 的运行时装不上。
- Node.js ≥ 20（`engines.node`；本机实测 v26.14.0）。只用于跑下面的
  `check` / `test` / `verify`，DSH 本体用自带运行时，不读这里的 Node。
- **不需要 `npm install`**：插件零运行时依赖，目录里没有 `package-lock.json`
  也没有 `node_modules`；`@deepseek-ai/dsh-tools` 只是 optional peer，运行时由
  DSH 宿主解析提供（app.asar 内置一份），profile 与插件目录都不安装它。
- git：工作区在 `main` 分支，回滚依赖它。

## 安装

本仓库没有独立安装脚本；「安装」指把插件登记进 profile。三步在当前机器上
已经做过，重装或换机时照做：

1. 先把源码同步到 canonical 的 Documents 副本（与「线上装载与同步（重要）」同一条
   命令；`cp -a` 是 Git Bash/MSYS 写法，纯 PowerShell 用
   `Copy-Item -Recurse -Force` 代替）：

```powershell
cp -a local-plugins/dsh-tool-search-lite/. C:/Users/LENOVO/Documents/dsh-plugins/dsh-tool-search-lite/
```

2. 在 profile 清单 `C:\Users\LENOVO\.dsh\profiles\desktop\package.json` 里登记
   两处，缺一不可（片段，其余 bundle 省略）：

```json
{
  "dependencies": {
    "dsh-tool-search-lite": "link:C:/Users/LENOVO/Documents/dsh-plugins/dsh-tool-search-lite"
  },
  "dsh": { "profile": { "bundles": ["...", "dsh-tool-search-lite"] } }
}
```

3. 在 profile 的 `node_modules` 下建 Junction（已存在就跳过；`mklink` 是
   cmd 内建命令，PowerShell 里要经 `cmd /c` 调用）：

```powershell
cmd /c mklink /J "C:\Users\LENOVO\.dsh\profiles\desktop\node_modules\dsh-tool-search-lite" "C:\Users\LENOVO\Documents\dsh-plugins\dsh-tool-search-lite"
```

装完重启 DSH，再用 `plugin_health` 和下面「测试与验证」里的
`search_tools` 各确认一次。

## 插件：dsh-tool-search-lite

只注册一个只读工具 `search_tools`，按关键词搜索当前 Agent 能调用的工具目录
（名称 / 描述 / 参数名），用来替代在 DSH 0.3 中因 `ctx.tools.schemas()` 被移除
而无法加载的 `dsh-tool-search`。

- 代码入口：[`index.js`](local-plugins/dsh-tool-search-lite/index.js) ——
  `export default { name, inject: ['tools'], apply }`，`apply` 内动态 import
  `defineTool` 并注册；注册失败只写 debug 日志，不影响整轮。
- 纯逻辑：`lib/core.js` 导出 `parameterNames` / `scoreToken` / `rankTools` /
  `clampLimit` / `summarize` / `describe` / `searchReport`，不依赖 DSH 运行时。
- 打包：`package.json` 的 `dsh.bundle.patch` 指向 `cordis.patch.yml`（单条 insert）。

### 开发命令

```powershell
cd local-plugins\dsh-tool-search-lite
npm run check    # node --check index.js lib/core.js scripts/verify-plugin.mjs
npm test         # node --test（13 个用例）
npm run verify   # 假 ctx 冒烟：注册 + list/match/detail
```

### 线上装载与同步（重要）

线上 profile 通过 Junction 装载，指向的是 **Documents 下的副本**，不是本目录：

```
C:\Users\LENOVO\.dsh\profiles\desktop\node_modules\dsh-tool-search-lite
  → C:\Users\LENOVO\Documents\dsh-plugins\dsh-tool-search-lite
```

- 约定：**Documents 副本是 canonical（线上生效）**，本工作区是 staging。
- 改完本目录后必须同步并核验：

```powershell
cp -a local-plugins/dsh-tool-search-lite/. C:/Users/LENOVO/Documents/dsh-plugins/dsh-tool-search-lite/
diff -r local-plugins/dsh-tool-search-lite C:/Users/LENOVO/Documents/dsh-plugins/dsh-tool-search-lite
```

`diff -r` 无输出即为一致。不要反向把 Junction 指到 Downloads。

## 测试与验证

沿用「开发命令」里的三条脚本（`check` / `test` / `verify`，须在
`local-plugins\dsh-tool-search-lite` 下执行），预期结果：

- `npm run check` 除 npm 自身回显外无输出、退出码 0（只做语法检查）。
- `npm test` 汇总行是 `ℹ tests 13` / `ℹ pass 13` / `ℹ fail 0`（勾选符号可能
  随 Node 版本变化，数字应为 13）。
- `npm run verify` 打印
  `verify-plugin: ok (search_tools registered; list/match/detail calls passed)`。

同步是否到位（staging 与线上副本逐文件比对，无输出即一致）：

```powershell
diff -r local-plugins/dsh-tool-search-lite C:/Users/LENOVO/Documents/dsh-plugins/dsh-tool-search-lite
```

线上验证（在 DSH 会话里，不是 shell）：

- `plugin_health`：应为 0 error / 0 warning。
- `search_tools {}`：首行 `All <N> tools:`。
- `search_tools {query: "read", detail: true, limit: 3}`：首行形如
  `Matched N of M tools for "read"`（结果被截断时末尾带 `(showing K)`），
  命中项出现 `## read` 小节。

覆盖范围提醒：13 个用例只测 `lib/core.js` 的纯函数，`verify` 只走注册与三类
调用的成功路径；`index.js` 里注册失败只打 debug 日志的分支没有测试覆盖。

## 工具脚本

完整用法与读写性质见 [`tools/README.md`](tools/README.md)。摘要：

- `tools\asar\asar-list.mjs [regex]` —— 列出 ASAR 条目（实测 23,168 条）。
- `tools\asar\asar-read.mjs <path>` / `asar-grep.mjs <needle>` —— 读取与检索。
- `tools\compat\check-plugin-updates.mjs` —— 联网比对已装插件版本。
- `widen-*` 已移至 `archive\patches-2026-12\`：0.3 迁移期临时手段，勿用于新插件。

## 归档说明

- `archive\pubg\` —— PUBG 黑屏/BattlEye 排障脚本与 17 张截图，与 DSH 无关，
  确认不再需要后可整体删除（约 26 MiB），git 已忽略。
- `archive\patches-2026-12\` —— 2026-12-13 的一次性补丁脚本与 widen 迁移脚本。
  补丁效果已随 `@deepseek-ai/dsh-typert-protocol` 升到 0.3.0-rc.1、
  `@michengai/dsh-archive-manager` 升到 1.8.2 而消失，**不要重跑**。
- `archive\evidence\` —— 宿主源码摘录、widen 前 manifest、GUI 截图；3 个 0 字节
  抓取失败文件已删除。

## 恢复方式

- 配置/插件代码回滚：快照 `20261213-192333-1fa1`（manual，
  reason: Refactor dsh-tool-search-lite and tidy the Downloads\DSH workspace）。
- 插件源码回滚：`archive\backups\dsh-tool-search-lite-pre-refactor-20261213.tar.gz`。
- 文件级回滚：`git checkout -- <path>` 或 `git reset --hard <commit>`。

## 当前健康状态

- `plugin_health`：0 error / 0 warning / 0 info。
- `search_tools` 在线可用（2026-12-14 实测 174 个工具中按关键词检索）。
- 版本控制：git，`main` 分支，初始提交见 `git log`。
