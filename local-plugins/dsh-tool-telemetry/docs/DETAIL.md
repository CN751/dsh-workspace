# dsh-tool-telemetry — how it works

## Data source

The plugin registers three tools and, at call time, asks the host for the optional `sessionQuery` service (`ctx.get('sessionQuery')`). If that service is missing, each tool returns a one-line explanation instead of failing registration, so the plugin can be installed on profiles without the session-search bundle.

Calls used:

| Method | Purpose |
| --- | --- |
| `listSessions(signal)` | newest-first session records (`header`, `live`, `persisted`) |
| `readSession(id)` | full raw event log (`{ header, events }`) with `data` payloads |
| `readTitle(id)` | cosmetic session title for reports |

Filters run on `header` before any log is read: `cwd` (case-insensitive substring of `header.cwd`), `days` (created within N days), `session` (exact id). At most 50 sessions are read per call.

## Event derivation

Only the events below are consulted; everything else is ignored, so a schema addition cannot break the tools.

| Event | Used for |
| --- | --- |
| `turn/start` | turn count, turn start time |
| `turn/end` | turn duration; `reason.kind !== 'completed'` counts as aborted |
| `step/start` | step count |
| `assistant/message` | `usage` → prompt/output/cache/reasoning token totals |
| `tool/call` | call count, tool name, `arguments.length` (arg bytes), start time, identical-call grouping |
| `tool/result` | match by `message.toolCallId` (fallback `message.source.callId`); error flag from `message.isError` or `data.error`; result size from `content` blocks; duration = result time − call time |

Notable derivations:

- **Result size** counts text-block characters and approximates non-text blocks with `JSON.stringify(block).length`.
- **Unfinished calls** are `tool/call` records with no matching result by end of log (aborted turn or crash).
- **Orphan results** are results whose call is not in the log window; they are counted and their errors tallied, but they cannot contribute latency.
- **Cache share** uses the host's convention that input, cache-read and cache-write are non-overlapping buckets: `cacheRead / (input + cacheRead + cacheWrite)`.
- **Percentiles** use linear interpolation over the sorted sample (`(p/100)·(n−1)`), with single-sample and empty guards.

## Outlier rules (`telemetry_outliers`)

| Kind | Condition | Default | Severity |
| --- | --- | --- | --- |
| `repeat` | identical `name` + `arguments` repeated within one session ≥ threshold | 3 | `high` at 2× threshold, else `medium` |
| `errors` | one tool errored ≥ threshold in one session | 2 | `high` at 3× threshold, else `medium` |
| `big-result` | single result ≥ N characters | 20,000 | `high` at 5×, else `low` |
| `long-turn` | turn duration ≥ N minutes | 30 | `high` at 3×, else `low` |
| `unfinished` | ≥1 call without result | — | `medium` |

Items are sorted high → medium → low, then by size. All thresholds are tool parameters.

## Files

- `index.js` — service lookup, session selection, tool definitions (`tool_telemetry`, `telemetry_session`, `telemetry_outliers`), soft error handling.
- `lib/stats.js` — `collectSession()` (one pass over events) and token helpers.
- `lib/agg.js` — `aggregate()` (cross-session merge, latency percentiles, payload rankings) and `detectOutliers()`.
- `lib/render.js` — aligned text tables and section renderers; `lib/format.js` — number/time/table helpers.
- `test/` — unit tests plus synthetic `SessionEventMap`-shaped fixtures; `scripts/verify-plugin.mjs` — end-to-end registration with a fake Cordis context.

## Privacy and cost

The tools read local session logs, which contain the conversation. Output is condensed to counts, sizes, durations and short argument previews; full message text is never echoed. Every call reads whole logs, so keep `sessions` small (10) for interactive use.

## Extension points

`collectSession()` is the single mapping from events to statistics. New metrics (e.g. approval waits from `approval/asked`/`approval/decided`, compaction volume from `compaction/*`, PTC dispatch from `tool/ptc-dispatch`) belong there; new report shapes belong in `lib/render.js`, keeping the tools as thin wiring.
