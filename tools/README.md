# tools — 可运行脚本

所有脚本都硬编码了本机绝对路径（DSH 安装目录、profile 目录），只能在当前机器使用。
「读」= 只读取；「改」= 会写入文件，运行前确认目标。

## asar/ — 检查 `app.asar`

只读，解析 Electron ASAR 头后按需读取条目。

| 脚本 | 用法 | 作用 |
| --- | --- | --- |
| `asar-list.mjs` | `node tools/asar/asar-list.mjs [pathRegex]` | 列出 ASAR 条目与大小（实测 23,168 条） |
| `asar-read.mjs` | `node tools/asar/asar-read.mjs <path-in-asar>` | 打印单个条目 |
| `asar-grep.mjs` | `node tools/asar/asar-grep.mjs <needle> [pathFilter]` | 搜索文本条目并打印上下文 |
| `asar-grep2.mjs` | `node tools/asar/asar-grep2.mjs <needle> [max=10] [context=240]` | 原始字节扫描（latin1 视图） |
| `asar-find.mjs` | `node tools/asar/asar-find.mjs [needle]` | 找包含指定文本的行；默认 `cannot get property` |
| `asar-scan.mjs` | `node tools/asar/asar-scan.mjs` | 头部/大小概览与候选文件列表 |
| `asar-extract.mjs` | `node tools/asar/asar-extract.mjs <path-in-asar> <output-file>` | **写出**单个条目（header offset 12 变体） |
| `asar-extract2.mjs` | `node tools/asar/asar-extract2.mjs <path-in-asar> <output-file>` | **写出**单个条目（header offset 4 变体） |

## compat/ — 插件版本兼容性

| 脚本 | 用法 | 作用 | 性质 |
| --- | --- | --- | --- |
| `check-plugin-updates.mjs` | `node tools/compat/check-plugin-updates.mjs` | 比对已装插件与 npm registry 的 latest/兼容版本 | 读 + 联网 |
| `check-specific.mjs` | `node tools/compat/check-specific.mjs <pkg[@ver]...>` | 检查指定包的 `engines.dsh` / peer 兼容性 | 读 + 联网 |
| `reg-check.mjs` | `node tools/compat/reg-check.mjs` | 查询固定插件列表的 tags/engines | 读 + 联网 |
| `reg-check2.mjs` | `node tools/compat/reg-check2.mjs` | 检查 4 个插件的指定历史版本 | 读 + 联网 |

> `widen-req.mjs` / `widen2.mjs` 已移至 `archive/patches-2026-12/`：这是 0.3 迁移期的
> 临时手段，正常安装由 profile 的 `postinstall`（`~/.dsh/scripts/widen0.3.mjs`）兜底，
> 不要用于新装插件。
