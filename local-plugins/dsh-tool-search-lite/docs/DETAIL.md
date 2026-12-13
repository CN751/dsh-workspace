# Tool search lite

Adds `search_tools`, a read-only Agent tool that searches the Agent's own tool
catalog.

## What it does

`search_tools` ranks every tool the current Agent can call and returns the best
matches:

- tool name, parameter names and a one-line description by default;
- full descriptions and per-parameter details with `detail: true`.

Matching is case-insensitive over tool names, descriptions and parameter names.
Whitespace-separated terms are combined with AND; an exact name beats a name
prefix, which beats a name substring, then description and parameter matches.

## Calls

| Call | Result |
| --- | --- |
| `search_tools {query: "browser"}` | Best-matching tools, up to 12 |
| `search_tools {}` | Every tool name, compact |
| `search_tools {query: "office", detail: true, limit: 4}` | Full details for four tools |

## Limits

- Read-only: it inspects the catalog and never invokes a matched tool.
- Detailed descriptions are truncated at 1200 characters per tool.
- The catalog is resolved per call, so tools added later are searchable without
  a reload.

## Replacement note

This bundle replaces `dsh-tool-search`, whose `ctx.tools.schemas()` call no
longer exists in DSH 0.3 and aborted turns with
`this.ctx.tools.schemas is not a function`.
