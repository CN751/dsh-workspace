/**
 * dsh-tool-telemetry — tool-call telemetry for DSH.
 *
 * Reads the host's own session logs through `sessionQuery` and reports how the
 * agent actually uses its tools: call counts, error rates, latency percentiles,
 * payload sizes, token/cache usage, repeated identical calls and oversized
 * results. Pure analysis lives in ./lib so it stays testable without DSH.
 */

import { collectSession } from './lib/stats.js'
import { aggregate, detectOutliers } from './lib/agg.js'
import { attributeRows, buildAttribution, findProfileDir, resolveOwners } from './lib/attribution.js'
import { renderAttribution, renderOutliers, renderReport, renderSession } from './lib/render.js'

export const inject = ['tools']

const MAX_SESSIONS = 50

function clamp(value, min, max, fallback) {
  const n = Number(value)
  if (!Number.isFinite(n)) return fallback
  return Math.max(min, Math.min(max, Math.trunc(n)))
}

/** Look up an optional cordis service without hard-depending on it. */
function service(ctx, name) {
  try {
    if (typeof ctx.get === 'function') {
      const found = ctx.get(name)
      if (found) return found
    }
  } catch {
    /* fall through to the proxy property */
  }
  return ctx[name]
}

function requireQuery(ctx) {
  const query = service(ctx, 'sessionQuery')
  if (!query || typeof query.listSessions !== 'function' || typeof query.readSession !== 'function') {
    throw new Error(
      'the dsh-session-search bundle is not loaded in this profile, so session logs are unavailable; ' +
      'enable @deepseek-ai/dsh-session-search and try again',
    )
  }
  return query
}

function matches(header, options) {
  if (!header) return false
  if (options.cwd) {
    const cwd = String(header.cwd ?? '').toLowerCase()
    if (!cwd.includes(String(options.cwd).toLowerCase())) return false
  }
  if (options.days) {
    const since = Date.now() - options.days * 86400000
    if (!(Number(header.createdAt) >= since)) return false
  }
  return true
}

/** Pick the newest sessions matching the filters, then collect their stats. */
async function loadStats(ctx, exec, options) {
  const query = requireQuery(ctx)
  const list = await query.listSessions(exec && exec.signal)
  const sessions = Array.isArray(list) ? list : []
  let matched = sessions.filter((record) => matches(record.header, options))
  if (options.session) matched = matched.filter((record) => String(record.header.id) === String(options.session))
  const picked = options.session ? matched : matched.slice(0, options.limit ?? 10)

  const stats = []
  for (const record of picked) {
    const header = record.header || {}
    let title = null
    try {
      const info = await query.readTitle(header.id)
      title = info && info.title ? String(info.title) : null
    } catch {
      /* titles are cosmetic */
    }
    try {
      const snapshot = await query.readSession(header.id)
      stats.push(collectSession({ header: snapshot.header ?? header, events: snapshot.events, title }))
    } catch (error) {
      stats.push({ id: header.id, title, cwd: header.cwd, createdAt: header.createdAt, error: error instanceof Error ? error.message : String(error) })
    }
  }
  return { stats, matched: matched.length, picked: picked.length, total: sessions.length }
}

/** Explain what part of the session store a report covered. */
function scopeNote(result, options) {
  if (options.session) return ''
  const filtered = Boolean(options.cwd || options.days)
  if (result.picked >= result.total) return ''
  if (filtered) return 'scope: ' + result.picked + ' of ' + result.total + ' sessions matched the filters'
  return 'scope: showing the newest ' + result.picked + ' of ' + result.total + ' sessions'
}

function windowMeta(args) {
  return {
    cwd: args && typeof args.cwd === 'string' && args.cwd.trim() ? args.cwd.trim() : undefined,
    days: args && Number(args.days) > 0 ? Math.trunc(Number(args.days)) : undefined,
  }
}

export function apply(ctx, deps = {}) {
  const register = async () => {
    const defineTool = deps.defineTool ?? (await import('@deepseek-ai/dsh-tools')).defineTool
    const output = { schema: { type: 'string' }, render: (_args, value) => [{ type: 'text', text: value }] }

    const tools = [
      defineTool({
        name: 'tool_telemetry',
        description:
          'Aggregate tool-call telemetry across the most recent DSH sessions: call counts, error rates, latency p50/p95, argument and result sizes, token and cache-read usage, and turn durations. Use it to see which tools eat context or fail often before changing a workflow, prompt or plugin.',
        parameters: {
          sessions: { type: 'number', description: 'Most recent N sessions to include, 1-50. Defaults to 10.' },
          cwd: { type: 'string', description: 'Only sessions whose working directory contains this substring (case-insensitive).' },
          days: { type: 'number', description: 'Only sessions created within the last N days, 1-365.' },
          limit: { type: 'number', description: 'Maximum tool rows in the table, 1-100. Defaults to 25.' },
        },
        output,
        async execute(args, exec) {
          try {
            const options = {
              limit: clamp(args && args.sessions, 1, MAX_SESSIONS, 10),
              cwd: args && args.cwd,
              days: clamp(args && args.days, 1, 365, 0) || undefined,
            }
            const result = await loadStats(ctx, exec, options)
            if (!result.stats.length) {
              return 'tool_telemetry: no session matched' + (options.cwd ? ' cwd "' + options.cwd + '"' : '') + ' (' + result.total + ' sessions on disk)'
            }
            const agg = aggregate(result.stats)
            const text = renderReport(agg, windowMeta(args), { limit: clamp(args && args.limit, 1, 100, 25) })
            const note = scopeNote(result, options)
            return note ? text + '\n\n' + note : text
          } catch (error) {
            return 'tool_telemetry: ' + (error instanceof Error ? error.message : String(error))
          }
        },
      }),

      defineTool({
        name: 'telemetry_session',
        description:
          'Drill into one session log: token and cache usage, per-tool latency and payload table, slowest calls, largest results, errors, repeated identical calls and unfinished calls. Use it after tool_telemetry flags a session, or to audit the current conversation. Omit session to inspect the current session.',
        parameters: {
          session: { type: 'string', description: 'Session id to inspect. Defaults to the current session.' },
          top: { type: 'number', description: 'Rows per detail list, 1-30. Defaults to 8.' },
          repeat_threshold: { type: 'number', description: 'Report identical calls repeated at least this many times. Defaults to 3.' },
        },
        output,
        async execute(args, exec) {
          try {
            const query = requireQuery(ctx)
            const sessionId = (args && args.session) || (exec && exec.agent && exec.agent.id) || null
            if (!sessionId) return 'telemetry_session: pass session:<id> (the current session id is unavailable here)'
            let title = null
            try {
              const info = await query.readTitle(sessionId)
              title = info && info.title ? String(info.title) : null
            } catch {
              /* optional */
            }
            let snapshot
            try {
              snapshot = await query.readSession(sessionId)
            } catch (error) {
              return 'telemetry_session: cannot read ' + sessionId + ': ' + (error instanceof Error ? error.message : String(error))
            }
            let header = snapshot.header && snapshot.header.id ? snapshot.header : null
            if (!header) {
              try {
                const list = await query.listSessions()
                const record = (Array.isArray(list) ? list : []).find((item) => String(item.header && item.header.id) === String(sessionId))
                header = record ? record.header : { id: sessionId }
              } catch {
                header = { id: sessionId }
              }
            }
            const stats = collectSession({ header: { ...header, id: header.id ?? sessionId }, events: snapshot.events, title })
            return renderSession(stats, {
              top: clamp(args && args.top, 1, 30, 8),
              repeatThreshold: clamp(args && args.repeat_threshold, 2, 100, 3),
            })
          } catch (error) {
            return 'telemetry_session: ' + (error instanceof Error ? error.message : String(error))
          }
        },
      }),

      defineTool({
        name: 'telemetry_outliers',
        description:
          'Scan recent sessions for tool-use anomalies: identical calls repeated in one session, tools erroring repeatedly, oversized tool results that bloat context, very long turns, and calls that never returned. Use it to find wasted work and context bloat across a conversation history instead of reading logs.',
        parameters: {
          sessions: { type: 'number', description: 'Most recent N sessions to scan, 1-50. Defaults to 10.' },
          cwd: { type: 'string', description: 'Only scan sessions whose working directory contains this substring.' },
          days: { type: 'number', description: 'Only scan sessions created within the last N days, 1-365.' },
          repeat_threshold: { type: 'number', description: 'Flag identical calls repeated at least this many times. Defaults to 3.' },
          error_threshold: { type: 'number', description: 'Flag a tool with at least this many errors in one session. Defaults to 2.' },
          big_result: { type: 'number', description: 'Flag a tool result at or above this many characters. Defaults to 20000.' },
          long_turn_min: { type: 'number', description: 'Flag turns longer than this many minutes. Defaults to 30.' },
        },
        output,
        async execute(args, exec) {
          try {
            const options = {
              limit: clamp(args && args.sessions, 1, MAX_SESSIONS, 10),
              cwd: args && args.cwd,
              days: clamp(args && args.days, 1, 365, 0) || undefined,
            }
            const result = await loadStats(ctx, exec, options)
            const thresholds = {
              repeatThreshold: clamp(args && args.repeat_threshold, 2, 100, 3),
              errorThreshold: clamp(args && args.error_threshold, 1, 100, 2),
              bigResult: clamp(args && args.big_result, 500, 5000000, 20000),
              longTurnMinutes: clamp(args && args.long_turn_min, 1, 1440, 30),
            }
            const agg = aggregate(result.stats)
            const items = detectOutliers(result.stats, thresholds)
            const text = renderOutliers(items, agg, windowMeta(args), thresholds)
            const note = scopeNote(result, options)
            return note ? text + '\n\n' + note : text
          } catch (error) {
            return 'telemetry_outliers: ' + (error instanceof Error ? error.message : String(error))
          }
        },
      }),

      defineTool({
        name: 'telemetry_plugins',
        description:
          'Attribute tool usage and result size to the plugin that provides each tool across recent sessions, answering "which plugin eats my context". Owner is mcp:<server> for MCP tools, else the installed bundle that declares the tool (source literal or matching live description), else host when the definition ships inside DSH, else unknown. Set map:true to print the whole tool → owner mapping, fresh:true to rescan.',
        parameters: {
          sessions: { type: 'number', description: 'Most recent N sessions to include, 1-50. Defaults to 10.' },
          cwd: { type: 'string', description: 'Only sessions whose working directory contains this substring (case-insensitive).' },
          days: { type: 'number', description: 'Only sessions created within the last N days, 1-365.' },
          limit: { type: 'number', description: 'Maximum owner rows, 1-50. Defaults to 10.' },
          map: { type: 'boolean', description: 'Also print the full tool → owner mapping with evidence file. Defaults to false.' },
          fresh: { type: 'boolean', description: 'Ignore the cached attribution map and rescan installed bundles. Defaults to false.' },
        },
        output,
        async execute(args, exec) {
          try {
            const options = {
              limit: clamp(args && args.sessions, 1, MAX_SESSIONS, 10),
              cwd: args && args.cwd,
              days: clamp(args && args.days, 1, 365, 0) || undefined,
            }
            const result = await loadStats(ctx, exec, options)
            if (!result.stats.length) {
              return 'telemetry_plugins: no session matched' + (options.cwd ? ' cwd "' + options.cwd + '"' : '') + ' (' + result.total + ' sessions on disk)'
            }
            const profileDir = findProfileDir()
            const attribution = profileDir
              ? buildAttribution(profileDir, { fresh: Boolean(args && args.fresh) })
              : { tools: new Map(), bundles: 0, scanned: 0, ambiguous: 0 }
            const agg = aggregate(result.stats)
            const names = agg.tools.map((row) => row.name)
            const owners = await resolveOwners(ctx, exec, names, attribution, { fresh: Boolean(args && args.fresh) })
            const { rows, totalOut } = attributeRows(agg.tools, owners)
            const map = []
            if (args && args.map) {
              for (const tool of [...names].sort()) {
                const entry = attribution.tools.get(tool)
                map.push({ tool, owner: owners.get(tool) ?? 'unknown', file: entry && entry.file ? entry.file : '', ambiguous: Boolean(entry && entry.ambiguous) })
              }
            }
            const value = {
              sessions: agg.sessions,
              since: agg.since,
              until: agg.until,
              scope: scopeNote(result, options),
              bundles: attribution.bundles,
              mapped: names.filter((name) => owners.get(name) !== 'unknown').length,
              totalTools: agg.tools.length,
              ambiguous: attribution.ambiguous,
              owners: rows.map((row) => ({
                owner: row.owner,
                calls: row.calls,
                errors: row.errors,
                out: row.out,
                share: row.share,
                avgOut: row.avgOut,
                tools: row.tools.sort(),
              })),
              map,
            }
            const text = renderAttribution(value, windowMeta(args), {
              limit: clamp(args && args.limit, 1, 50, 10),
              map: Boolean(args && args.map),
            })
            return totalOut > 0 || rows.length ? text : text + '\n\n(no result text recorded)'
          } catch (error) {
            return 'telemetry_plugins: ' + (error instanceof Error ? error.message : String(error))
          }
        },
      }),
    ]

    for (const tool of tools) ctx.tools.register(tool)
  }

  return register().catch((error) => {
    ctx.logger?.debug?.('[tool-telemetry] tool registration skipped: ' + (error instanceof Error ? error.message : String(error)))
  })
}

export default { name: 'dsh-tool-telemetry', inject, apply }
