/**
 * Text renderers for the three telemetry tools. Plain aligned tables (no ANSI,
 * no markdown) so the output stays readable inside any tool-result view.
 */

import { clipWidth, displayWidth, fmtChars, fmtInt, fmtMs, fmtPercent, fmtTime, padCell, percentile, renderTable } from './format.js'
import { promptTokens } from './stats.js'

function shortId(id) {
  return id ? String(id).replace(/^session-/, '').slice(0, 8) : '-'
}

function sessionLabel(stats) {
  const title = stats && stats.title ? String(stats.title) : ''
  const clipped = title.length > 32 ? title.slice(0, 31) + '…' : title
  return shortId(stats && stats.id) + (clipped ? '  ' + clipped : '')
}

export function describeWindows(meta = {}) {
  const parts = []
  if (meta.cwd) parts.push('cwd contains "' + meta.cwd + '"')
  if (meta.days) parts.push('created within ' + meta.days + ' day(s)')
  if (meta.session) parts.push('session ' + shortId(meta.session))
  return parts.length ? parts.join(' · ') : 'all recent sessions'
}

/** Body shared by tool_telemetry and the session drill-down. */
export function renderTotals(agg) {
  const lines = []
  lines.push(
    'sessions ' + fmtInt(agg.sessions) +
    ' (' + fmtInt(agg.sessionsWithData) + ' with events)' +
    ' · turns ' + fmtInt(agg.turns) +
    ' · steps ' + fmtInt(agg.steps) +
    ' · calls ' + fmtInt(agg.calls) +
    ' · errors ' + fmtInt(agg.errors) + ' (' + fmtPercent(agg.errors, agg.calls) + ')' +
    (agg.unfinished ? ' · unfinished ' + fmtInt(agg.unfinished) : ''),
  )
  lines.push(
    'prompt ' + fmtInt(promptTokens(agg.tokens)) + ' tok' +
    ' (cache read ' + fmtInt(agg.tokens.cacheRead) + ' = ' + fmtPercent(agg.tokens.cacheRead, promptTokens(agg.tokens)) + ')' +
    ' · output ' + fmtInt(agg.tokens.output) + ' tok' +
    (agg.tokens.reasoning ? ' · reasoning ' + fmtInt(agg.tokens.reasoning) : ''),
  )
  const turnLine = []
  if (agg.turnP50 !== null) turnLine.push('p50 ' + fmtMs(agg.turnP50))
  if (agg.turnP95 !== null) turnLine.push('p95 ' + fmtMs(agg.turnP95))
  if (agg.turnTotal) turnLine.push('total ' + fmtMs(agg.turnTotal))
  if (agg.abortedTurns) turnLine.push('aborted ' + fmtInt(agg.abortedTurns))
  if (turnLine.length) lines.push('turn time ' + turnLine.join(' · '))
  return lines.join('\n')
}

export function renderToolTable(rows, limit = 25) {
  const shown = rows.slice(0, limit)
  const table = renderTable(
    ['tool', 'calls', 'err', 'err%', 'p50', 'p95', 'args', 'out'],
    shown.map((row) => [
      row.name,
      fmtInt(row.calls),
      row.errors ? fmtInt(row.errors) : '-',
      row.errors ? fmtPercent(row.errors, row.calls) : '-',
      row.p50 === null ? '-' : fmtMs(row.p50),
      row.p95 === null ? '-' : fmtMs(row.p95),
      fmtInt(Math.round(row.avgArgs)),
      fmtInt(Math.round(row.avgOut)),
    ]),
    ['left', 'right', 'right', 'right', 'right', 'right', 'right', 'right'],
  )
  const rest = rows.length - shown.length
  return table + (rest > 0 ? '\n… ' + rest + ' more tool(s) with fewer calls' : '')
}

export function renderWarnings(agg) {
  const warnings = []
  for (const row of agg.topByErrors) {
    if (row.errRate >= 0.25) {
      warnings.push(row.name + ': ' + row.errors + ' of ' + row.calls + ' calls errored (' + fmtPercent(row.errors, row.calls) + ')')
    }
  }
  for (const row of agg.topByChars) {
    if (row.avgOut >= 8000) {
      warnings.push(row.name + ': average result ' + fmtChars(row.avgOut) + ' chars — large payloads dominate context')
    }
  }
  if (agg.unfinished) warnings.push(agg.unfinished + ' tool call(s) never returned a result (aborted turn or crash)')
  if (agg.failedSessions.length) warnings.push(agg.failedSessions.length + ' session(s) could not be read: ' + agg.failedSessions.map((item) => shortId(item.id) + ' (' + item.error + ')').join(', '))
  if (!warnings.length) return ''
  return 'warnings\n' + warnings.map((line) => '  ' + line).join('\n')
}

export function renderPayloadHogs(agg) {
  const hogs = agg.topByChars.filter((row) => row.totalChars > 0)
  if (!hogs.length) return ''
  const lines = hogs.map((row) => '  ' + row.name.padEnd(10) + ' total ' + fmtChars(row.totalChars) + ' chars · avg ' + fmtChars(row.avgOut))
  return 'largest payloads\n' + lines.join('\n')
}

/**
 * @param {object} agg aggregate() result
 * @param {object} meta filters used for the query
 * @param {{limit?: number}} [options]
 */
export function renderReport(agg, meta = {}, options = {}) {
  const header = ['tool telemetry · ' + fmtInt(agg.sessions) + ' session(s) · ' + fmtTime(agg.since) + ' → ' + fmtTime(agg.until)]
  header.push('window   ' + describeWindows(meta))
  const blocks = [header.join('\n'), renderTotals(agg)]
  if (agg.calls === 0) {
    blocks.push('no tool calls found in this window')
    return blocks.join('\n\n')
  }
  blocks.push(renderToolTable(agg.tools, options.limit ?? 25))
  const hogs = renderPayloadHogs(agg)
  if (hogs) blocks.push(hogs)
  const warnings = renderWarnings(agg)
  if (warnings) blocks.push(warnings)
  blocks.push('advice: sort by "out" to find context hogs; pass telemetry_session with a session id to see slow calls, errors and repeats.')
  return blocks.filter(Boolean).join('\n\n')
}

/** Detail report for one session. */
export function renderSession(stats, options = {}) {
  const top = options.top ?? 8
  if (!stats) return 'session: not found'
  if (stats.error) return 'session ' + shortId(stats.id) + ': ' + stats.error
  const agg = {
    sessions: 1,
    sessionsWithData: stats.events > 0 ? 1 : 0,
    turns: stats.turns,
    steps: stats.steps,
    calls: stats.calls,
    errors: stats.errors,
    unfinished: stats.unfinished.length,
    tokens: stats.tokens,
    turnP50: percentile(stats.turnDurations, 50),
    turnP95: percentile(stats.turnDurations, 95),
    turnTotal: stats.turnDurations.reduce((sum, value) => sum + value, 0),
    abortedTurns: stats.abortedTurns,
    topByErrors: [],
    topByChars: [],
    failedSessions: [],
    tools: [...stats.tools.values()]
      .map((entry) => ({
        name: entry.name,
        calls: entry.calls,
        errors: entry.errors,
        p50: percentile(entry.durations, 50),
        p95: percentile(entry.durations, 95),
        avgArgs: entry.calls ? entry.argsChars / entry.calls : 0,
        avgOut: entry.calls ? entry.resultChars / entry.calls : 0,
        totalChars: entry.resultChars,
      }))
      .sort((a, b) => b.calls - a.calls),
  }
  const blocks = []
  blocks.push(
    'session ' + shortId(stats.id) +
    (stats.title ? '  "' + stats.title + '"' : '') +
    '\ncreated ' + fmtTime(stats.createdAt) + ' · cwd ' + (stats.cwd || '-') +
    '\nevents ' + fmtInt(stats.events) + ' · ' + fmtTime(stats.firstTime) + ' → ' + fmtTime(stats.lastTime),
  )
  blocks.push(renderTotals(agg))
  if (stats.calls === 0) {
    blocks.push('no tool calls recorded in this session')
    return blocks.join('\n\n')
  }
  blocks.push(renderToolTable(agg.tools, 20))

  const nameWidth = Math.min(22, Math.max(6, ...agg.tools.map((row) => displayWidth(row.name))))
  if (stats.slowest.length) {
    blocks.push(
      'slowest calls\n' +
      stats.slowest.slice(0, top).map((call) =>
        '  ' + padCell(call.name, nameWidth) + fmtMs(call.durationMs).padStart(8) + '  turn ' + (call.turn ?? '-') + ' step ' + (call.step ?? '-')
      ).join('\n'),
    )
  }
  if (stats.largest.length) {
    blocks.push(
      'largest results\n' +
      stats.largest.slice(0, top).map((call) =>
        '  ' + padCell(call.name, nameWidth) + fmtChars(call.chars).padStart(8) + ' chars  turn ' + (call.turn ?? '-')
      ).join('\n'),
    )
  }
  if (stats.errorList.length) {
    blocks.push(
      'errors\n' +
      stats.errorList.slice(0, top).map((error) =>
        '  ' + padCell(error.name, nameWidth) + error.code + (error.turn !== null ? '  turn ' + error.turn : '')
      ).join('\n'),
    )
  }
  const repeats = stats.callGroups.filter((group) => group.count >= (options.repeatThreshold ?? 3))
  if (repeats.length) {
    blocks.push(
      'repeated calls\n' +
      repeats.slice(0, top).map((group) =>
        '  ' + padCell(group.name, nameWidth) + group.count + 'x  ' + clipWidth(String(group.key).split('\u0000')[1].replace(/\s+/g, ' '), 100)
      ).join('\n'),
    )
  }
  if (stats.unfinished.length) {
    blocks.push('unfinished calls\n' + stats.unfinished.map((call) => '  ' + padCell(call.name, nameWidth) + String(call.callId).slice(0, 12)).join('\n'))
  }
  return blocks.join('\n\n')
}

const GROUP_TITLES = {
  repeat: 'repeated identical calls',
  errors: 'error clusters',
  'big-result': 'oversized tool results',
  'long-turn': 'long turns',
  unfinished: 'unfinished calls',
}

/** Anomaly report across sessions. */
export function renderOutliers(items, agg, meta = {}, options = {}) {
  const blocks = []
  blocks.push(
    'telemetry outliers · ' + fmtInt(agg.sessions) + ' session(s) · ' + fmtTime(agg.since) + ' → ' + fmtTime(agg.until) +
    '\nwindow   ' + describeWindows(meta),
  )
  blocks.push(
    'scanned ' + fmtInt(agg.calls) + ' calls · ' + fmtInt(agg.errors) + ' errors · ' +
    'thresholds: repeats ≥' + (options.repeatThreshold ?? 3) + ', errors ≥' + (options.errorThreshold ?? 2) +
    ', results ≥' + fmtInt(options.bigResult ?? 20000) + ' chars, turns ≥' + (options.longTurnMinutes ?? 30) + ' min',
  )
  if (!items.length) {
    blocks.push('clean: no anomaly matched the thresholds')
    return blocks.join('\n\n')
  }
  for (const severity of ['high', 'medium', 'low']) {
    const group = items.filter((item) => item.severity === severity)
    if (!group.length) continue
    const lines = group.map((item) => {
      const raw = item.sessionTitle ? shortId(item.sessionId) + ' "' + item.sessionTitle + '"' : shortId(item.sessionId)
      const where = padCell(clipWidth(raw, 42), 42)
      const label = padCell(GROUP_TITLES[item.kind] || item.kind, 26)
      const detail = item.detail ? '  ' + clipWidth(item.detail.replace(/\s+/g, ' '), 80) : ''
      return '  ' + where + label + item.message + detail
    })
    blocks.push(severity.toUpperCase() + '\n' + lines.join('\n'))
  }
  return blocks.join('\n\n')
}

function clip(text, max) {
  const value = String(text ?? '')
  if (value.length <= max) return value
  return value.slice(0, Math.max(0, max - 1)) + '…'
}

/**
 * Per-owner attribution report: which plugin (or MCP server) produced the tool
 * calls and the result text behind them.
 * @param {object} value aggregated attribution rows
 * @param {object} meta filters used for the query
 * @param {{limit?: number, map?: boolean}} [options]
 */
export function renderAttribution(value, meta = {}, options = {}) {
  const limit = options.limit ?? 10
  const header = ['tool attribution · ' + fmtInt(value.sessions) + ' session(s) · ' + fmtTime(value.since) + ' → ' + fmtTime(value.until)]
  header.push('window   ' + describeWindows(meta))
  if (value.scope) header.push(value.scope)
  header.push(
    'mapping  ' + fmtInt(value.bundles) + ' bundle(s) scanned · ' +
    fmtInt(value.mapped) + ' of ' + fmtInt(value.totalTools) + ' tool(s) attributed' +
    (value.ambiguous ? ' · ' + fmtInt(value.ambiguous) + ' ambiguous' : ''),
  )
  const blocks = [header.join('\n')]
  if (!value.owners.length) {
    blocks.push('no tool calls found in this window')
    return blocks.join('\n\n')
  }
  const shown = value.owners.slice(0, limit)
  const rows = shown.map((row) => [
    clipWidth(row.owner, 38),
    fmtInt(row.calls),
    row.errors ? fmtInt(row.errors) : '-',
    fmtChars(row.out),
    (row.share * 100).toFixed(1) + '%',
    fmtChars(row.avgOut),
  ])
  blocks.push(renderTable(['owner', 'calls', 'err', 'out', 'share', 'avg out'], rows, ['left', 'right', 'right', 'right', 'right', 'right']))
  if (value.owners.length > shown.length) {
    blocks.push('… ' + fmtInt(value.owners.length - shown.length) + ' more owner(s); raise limit to list them')
  }
  const detail = shown.slice(0, 4).map((row) => '  ' + padCell(clipWidth(row.owner, 38), 38) + '  ' + clipWidth(row.tools.slice(0, 6).join(', '), 90))
  blocks.push('owner detail (top tools)\n' + detail.join('\n'))
  if (options.map && value.map && value.map.length) {
    const lines = value.map.map((entry) =>
      '  ' + padCell(clipWidth(entry.tool, 34), 34) + '  ' + clipWidth(entry.owner + (entry.ambiguous ? ' (ambiguous)' : '') + '  ' + (entry.file || ''), 80),
    )
    blocks.push('mapping (tool → declared by)\n' + lines.join('\n'))
  }
  blocks.push(
    'note: owner is inferred, not recorded. mcp__<server>__* tools belong to that server; other tools go to the installed bundle that declares them (statically or by matching the live description), then to host when the definition ships inside DSH, and unknown otherwise. pass map:true to inspect the mapping.',
  )
  return blocks.filter(Boolean).join('\n\n')
}
