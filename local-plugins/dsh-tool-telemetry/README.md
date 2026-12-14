# dsh-tool-telemetry

Tool-call telemetry for [DSH](https://github.com/deepseek-ai/deepseek-harness): read the host's own session logs and see how the agent actually uses its tools — call counts, error rates, latency percentiles, payload sizes, token and cache-read usage, repeated identical calls and oversized results. No instrumentation in the agent loop, no network, no writes.

## Why

A long agent session hides its own costs. A tool that fails every third time, a `read` that returns 20k characters, the same `grep` issued four times in a row, or a turn that took 40 minutes are all visible in the session log — but only if something aggregates it. This plugin reads `sessionQuery` logs (the same data `session_search` uses) and turns them into four reports:

| Tool | Answers |
| --- | --- |
| `tool_telemetry` | Which tools do I use most, which fail, how slow are they, how much context do their results cost, and how much cache am I hitting? Aggregated over the N most recent sessions. |
| `telemetry_session` | What happened inside one session: slowest calls, largest results, errors, repeated calls, unfinished calls, token spend. Defaults to the current session. |
| `telemetry_outliers` | Which concrete sessions contain wasted work: repeated identical calls, error clusters, oversized results, very long turns, calls that never returned. |
| `telemetry_plugins` | Which plugin (or MCP server) owns each tool, and how much result text each owner costs — "which plugin eats my context". Owners are inferred from installed bundle sources; `map:true` prints the whole tool → owner mapping. |

## Example

```text
tool telemetry · 10 session(s) · 2026-12-13 09:12 → 2026-12-14 12:21
window   cwd contains "C:/Users/LENOVO/Downloads/DSH"

sessions 10 (9 with events) · turns 64 · steps 412 · calls 386 · errors 9 (2.3%) · unfinished 2
prompt 1,234,567 tok (cache read 1,100,000 = 89.1%) · output 45,678 tok · reasoning 9,012
turn time p50 42.0s · p95 3m 12s · total 28m 04s · aborted 3

tool        calls  err   err%    p50    p95  args    out
----------  -----  ---  -----  -----  -----  ----  -----
read          120    3   2.5%  180ms   1.2s   142  2,340
bash           88    6   6.8%  1.1s    8.4s   310  12,900
grep           54    -      -   95ms   420ms    61    680
...

largest payloads
  bash       total 1.1M chars · avg 12.9k
  read       total 280.8k chars · avg 2.3k

warnings
  bash: 6 of 88 calls errored (6.8%)
  bash: average result 12.9k chars — large payloads dominate context
```

Attribution answers the next question — who owns those calls:

```text
tool attribution · 20 session(s) · 2026-12-12 21:33 → 2026-12-14 12:34
mapping  39 bundle(s) scanned · 31 of 31 tool(s) attributed

owner                  calls  err     out  share  avg out
---------------------  -----  ---  ------  -----  -------
host                     749   28   1.45M  75.0%     1.9k
@xiaoso/dsh-tool-plus    466    5  421.2k  21.8%      903
dsh-tool-telemetry        23    -   38.0k   2.0%     1.7k
dsh-undo-savepoint         4    -   11.0k   0.6%     2.7k
billion-context            9    -    7.8k   0.4%      871
...
```

Owners are inferred: `mcp__<server>__*` goes to that server; other tools go to the single installed bundle that declares them (statically, or by matching the live tool description when the bundle registers the tool dynamically); `host` means the tool definition ships inside DSH itself; `unknown` means nothing could prove the owner, and the tool is never guessed into a plugin. `map:true` prints the tool → owner mapping with its evidence file.

## Install

```bash
# inside the DSH checkout, from a profile that can resolve the plugin:
# 1. link the folder from the profile package.json
#    "dsh-tool-telemetry": "link:<path-to>/dsh-tool-telemetry"
# 2. the bundle's cordis.patch.yml inserts the plugin automatically
#    (or add the same id/name/config insert to your profile patch)
# 3. recombine the profile, no restart needed:
#    plugin_manager set_plugin target=include:dsh-tool-telemetry enabled=true
```

Or install it as a package with `plugin_manager install_bundle`.

Requirements:

- DSH `>=0.3.0-0 <0.4.0-0`.
- The `dsh-session-search` bundle (provides the `sessionQuery` service). Without it the tools return a clear message instead of failing registration.
- Node 20+.

## Guarantees

- **Read-only.** The tools never write files, never change a session, never call the model.
- **Local only.** Everything comes from the local session store.
- **Degrades gracefully.** A missing service, an unreadable log or an unknown session id becomes a one-line message, not an exception.
- **Bounded work.** At most 50 sessions per call (default 10); aggregation is O(events) with one pass.

## Limits

- Token counts and cache shares are only as accurate as the usage reported in the log; messages without usage are skipped.
- "Repeated call" means byte-identical `arguments` (after JSON serialisation by the model), not semantic equivalence.
- Latency is measured from `tool/call` to `tool/result` timestamps in the log, so it includes queueing and any approval wait.
- Reading 50 long sessions can take several seconds; lower `sessions` for interactive use.
- Owner attribution scans installed bundle sources (and the host's `app.asar` tool definitions) once per 10 minutes; the first call takes a few seconds, `fresh:true` rescans. Tools whose definition cannot be matched unambiguously are reported as `unknown`, not guessed.

## Development

```bash
node --test                 # 36 unit tests over the pure analysis/format layers
node scripts/verify-plugin.mjs   # registers the tools against a fake ctx + fake sessionQuery
node --check index.js       # or: npm run check
```

Layout: `lib/stats.js` extracts per-session statistics from raw events, `lib/agg.js` aggregates and detects outliers, `lib/render.js` formats, `index.js` wires the tools. All analysis code is pure so it is testable without a DSH runtime.

MIT licensed.
