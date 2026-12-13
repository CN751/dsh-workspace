# Tool search lite

Registers one read-only Agent tool, `search_tools`, that ranks the tools the
current Agent can call and reports their names, parameters and descriptions.

## Why it exists

`dsh-tool-search` called `ctx.tools.schemas()` during every dispatch. DSH 0.3
removed that method from `ToolRegistry` (`register`, `include`, `get`,
`getAll` remain), so the plugin threw `this.ctx.tools.schemas is not a function`
and failed the whole turn. This bundle uses `ctx.tools.getAll(exec.agent)`,
which returns the same scope-resolved catalog the model sees.

## Usage

- `search_tools {query: "web search"}` — match by keyword.
- `search_tools {}` — list every tool name (compact).
- `search_tools {query: "image", detail: true, limit: 3}` — full descriptions and
  parameter details for the best matches.

Matching is case-insensitive over tool names, description text and parameter
names. Every whitespace-separated term must match; ranking prefers an exact
name, then a name prefix, then a name substring, then description and parameter
matches. Output is plain text, bounded by `limit` (1–50, default 12).

## Limitations

- It searches the catalog only; it never calls the matched tool.
- A detailed report truncates each description at 1200 characters.
- The tool list is read per call, so tools loaded later appear without a reload.
- No UI beyond the Plugin Manager row and this document.
