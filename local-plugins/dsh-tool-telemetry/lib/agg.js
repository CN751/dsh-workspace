/**
 * Cross-session aggregation and outlier detection over collected session stats.
 * Pure functions: the tools pass in already-collected `collectSession()` output.
 */

import { percentile } from './format.js'
import { cacheShare, emptyTokens, promptTokens } from './stats.js'

export const DEFAULT_REPEAT_THRESHOLD = 3
export const DEFAULT_ERROR_THRESHOLD = 2
export const DEFAULT_BIG_RESULT = 20000
export const DEFAULT_LONG_TURN_MINUTES = 30

function addInto(target, usage) {
  target.input += usage.input
  target.output += usage.output
  target.cacheRead += usage.cacheRead
  target.cacheWrite += usage.cacheWrite
  target.reasoning += usage.reasoning
}

/**
 * @param {object[]} statsList sessions collected by collectSession()
 */
export function aggregate(statsList) {
  const list = Array.isArray(statsList) ? statsList : []
  const totals = {
    sessions: list.length,
    sessionsWithData: 0,
    calls: 0,
    finished: 0,
    errors: 0,
    unfinished: 0,
    orphans: 0,
    steps: 0,
    turns: 0,
    abortedTurns: 0,
    tokens: emptyTokens(),
    turnDurations: [],
    since: null,
    until: null,
    cwds: new Set(),
    failedSessions: [],
  }
  const tools = new Map()

  for (const stats of list) {
    if (!stats) continue
    if (stats.error) {
      totals.failedSessions.push({ id: stats.id, title: stats.title, error: stats.error })
      continue
    }
    if (stats.events > 0) totals.sessionsWithData += 1
    totals.calls += stats.calls
    totals.finished += stats.finished
    totals.errors += stats.errors
    totals.unfinished += stats.unfinished.length
    totals.orphans += stats.orphanResults
    totals.steps += stats.steps
    totals.turns += stats.turns
    totals.abortedTurns += stats.abortedTurns
    addInto(totals.tokens, stats.tokens)
    for (const duration of stats.turnDurations) totals.turnDurations.push(duration)
    if (Number.isFinite(stats.createdAt)) {
      if (totals.since === null || stats.createdAt < totals.since) totals.since = stats.createdAt
      if (totals.until === null || stats.createdAt > totals.until) totals.until = stats.createdAt
    }
    if (stats.cwd) totals.cwds.add(stats.cwd)

    for (const entry of stats.tools.values()) {
      let merged = tools.get(entry.name)
      if (!merged) {
        merged = { name: entry.name, calls: 0, errors: 0, durations: [], resultChars: 0, argsChars: 0, sessions: new Set() }
        tools.set(entry.name, merged)
      }
      merged.calls += entry.calls
      merged.errors += entry.errors
      merged.resultChars += entry.resultChars
      merged.argsChars += entry.argsChars
      merged.sessions.add(stats.id)
      for (const duration of entry.durations) merged.durations.push(duration)
    }
  }

  const rows = [...tools.values()]
    .map((entry) => ({
      name: entry.name,
      calls: entry.calls,
      errors: entry.errors,
      errRate: entry.calls ? entry.errors / entry.calls : 0,
      p50: percentile(entry.durations, 50),
      p95: percentile(entry.durations, 95),
      avgMs: entry.durations.length
        ? entry.durations.reduce((sum, value) => sum + value, 0) / entry.durations.length
        : null,
      totalChars: entry.resultChars,
      avgArgs: entry.calls ? entry.argsChars / entry.calls : 0,
      avgOut: entry.calls ? entry.resultChars / entry.calls : 0,
      sessions: entry.sessions.size,
      measured: entry.durations.length,
    }))
    .sort((a, b) => b.calls - a.calls || b.totalChars - a.totalChars)

  totals.tools = rows
  totals.prompt = promptTokens(totals.tokens)
  totals.cacheShare = cacheShare(totals.tokens)
  totals.turnP50 = percentile(totals.turnDurations, 50)
  totals.turnP95 = percentile(totals.turnDurations, 95)
  totals.turnTotal = totals.turnDurations.reduce((sum, value) => sum + value, 0)
  totals.topByChars = [...rows].sort((a, b) => b.totalChars - a.totalChars).slice(0, 5)
  totals.topByErrors = [...rows].filter((row) => row.errors > 0).sort((a, b) => b.errors - a.errors).slice(0, 5)
  totals.cwds = [...totals.cwds]
  return totals
}

const SEVERITY_ORDER = { high: 0, medium: 1, low: 2 }

/**
 * Scan sessions for actionable anomalies: identical calls repeated inside one
 * session, error clusters, oversized tool results, very long turns and calls
 * that never produced a result.
 */
export function detectOutliers(statsList, options = {}) {
  const repeatThreshold = Number(options.repeatThreshold ?? DEFAULT_REPEAT_THRESHOLD) || DEFAULT_REPEAT_THRESHOLD
  const errorThreshold = Number(options.errorThreshold ?? DEFAULT_ERROR_THRESHOLD) || DEFAULT_ERROR_THRESHOLD
  const bigResult = Number(options.bigResult ?? DEFAULT_BIG_RESULT) || DEFAULT_BIG_RESULT
  const longTurnMs = (Number(options.longTurnMinutes ?? DEFAULT_LONG_TURN_MINUTES) || DEFAULT_LONG_TURN_MINUTES) * 60000

  const items = []
  for (const stats of Array.isArray(statsList) ? statsList : []) {
    if (!stats || stats.error) continue
    const where = { sessionId: stats.id, sessionTitle: stats.title || '' }

    for (const group of stats.callGroups) {
      if (group.count < repeatThreshold) continue
      items.push({
        ...where,
        kind: 'repeat',
        severity: group.count >= repeatThreshold * 2 ? 'high' : 'medium',
        count: group.count,
        message: 'identical ' + group.name + ' call repeated ' + group.count + 'x',
        detail: previewArgs(group.key, group.name),
        turn: group.firstTurn,
      })
    }

    const errorCounts = new Map()
    for (const error of stats.errorList) {
      let entry = errorCounts.get(error.name)
      if (!entry) {
        entry = { name: error.name, count: 0, codes: new Set() }
        errorCounts.set(error.name, entry)
      }
      entry.count += 1
      entry.codes.add(error.code)
    }
    for (const entry of errorCounts.values()) {
      if (entry.count < errorThreshold) continue
      items.push({
        ...where,
        kind: 'errors',
        severity: entry.count >= errorThreshold * 3 ? 'high' : 'medium',
        count: entry.count,
        message: entry.name + ' failed ' + entry.count + 'x',
        detail: 'codes: ' + [...entry.codes].join(', '),
      })
    }

    for (const big of stats.largest) {
      if (big.chars < bigResult) continue
      items.push({
        ...where,
        kind: 'big-result',
        severity: big.chars >= bigResult * 5 ? 'high' : 'low',
        count: big.chars,
        message: big.name + ' returned ' + big.chars + ' chars',
        detail: '',
        turn: big.turn,
      })
    }

    for (const duration of stats.turnDurations) {
      if (duration < longTurnMs) continue
      items.push({
        ...where,
        kind: 'long-turn',
        severity: duration >= longTurnMs * 3 ? 'high' : 'low',
        count: duration,
        message: 'turn took ' + Math.round(duration / 60000) + ' min',
        detail: '',
      })
    }

    if (stats.unfinished.length) {
      const names = [...new Set(stats.unfinished.map((call) => call.name))].join(', ')
      items.push({
        ...where,
        kind: 'unfinished',
        severity: 'medium',
        count: stats.unfinished.length,
        message: stats.unfinished.length + ' tool call(s) never returned a result',
        detail: names,
      })
    }
  }

  items.sort((a, b) => (SEVERITY_ORDER[a.severity] ?? 9) - (SEVERITY_ORDER[b.severity] ?? 9) || (b.count || 0) - (a.count || 0))
  return items
}

function previewArgs(key, name) {
  const raw = String(key).split('\u0000').slice(1).join('\u0000')
  const compact = raw.replace(/\s+/g, ' ')
  if (compact.length <= 120) return compact
  return compact.slice(0, 117) + '...'
}
