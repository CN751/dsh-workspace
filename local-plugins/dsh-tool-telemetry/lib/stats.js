/**
 * Session-log analysis: turn a raw `sessionQuery.readSession()` snapshot into
 * per-session statistics about tool calls (calls, errors, latencies, payload
 * sizes), token usage and repeated identical calls.
 *
 * Pure by design: takes a snapshot object, touches no runtime service.
 */

export const DEFAULT_BIG_RESULT = 20000
export const DEFAULT_REPEAT_THRESHOLD = 3

export function emptyTokens() {
  return { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, reasoning: 0 }
}

/** Character count of a message content payload (text blocks keep their length). */
export function contentChars(content) {
  if (typeof content === 'string') return content.length
  if (!Array.isArray(content)) return 0
  let total = 0
  for (const block of content) {
    if (!block || typeof block !== 'object') continue
    if (block.type === 'text' && typeof block.text === 'string') total += block.text.length
    else {
      try {
        total += JSON.stringify(block).length
      } catch {
        total += 0
      }
    }
  }
  return total
}

function readUsage(usage, acc) {
  if (!usage || typeof usage !== 'object') return
  acc.input += Number(usage.inputTokens) || 0
  acc.output += Number(usage.outputTokens) || 0
  acc.cacheRead += Number(usage.cacheReadTokens) || 0
  acc.cacheWrite += Number(usage.cacheWriteTokens) || 0
  acc.reasoning += Number(usage.reasoningTokens) || 0
}

function callKey(name, args) {
  return String(name ?? '') + '\u0000' + String(args ?? '')
}

function reasonKind(reason) {
  if (!reason || typeof reason !== 'object') return 'unknown'
  return String(reason.kind ?? 'unknown')
}

/**
 * @param {{ header?: object, events?: object[], title?: string }} snapshot
 * @returns {object} per-session statistics
 */
export function collectSession(snapshot) {
  const header = snapshot && snapshot.header ? snapshot.header : {}
  const events = snapshot && Array.isArray(snapshot.events) ? snapshot.events : []

  const stats = {
    id: header.id ?? null,
    title: snapshot && snapshot.title ? String(snapshot.title) : null,
    cwd: header.cwd ?? null,
    createdAt: Number.isFinite(header.createdAt) ? header.createdAt : null,
    events: events.length,
    calls: 0,
    finished: 0,
    errors: 0,
    orphanResults: 0,
    unfinished: [],
    tokens: emptyTokens(),
    steps: 0,
    turns: 0,
    abortedTurns: 0,
    turnDurations: [],
    tools: new Map(),
    slowest: [],
    largest: [],
    errorList: [],
    callGroups: [],
    firstTime: null,
    lastTime: null,
  }

  const pending = new Map() // callId -> { name, turn, step, start, argsChars }
  const groups = new Map() // call key -> { name, count, firstTurn }
  const turnStart = new Map() // turn -> time

  const toolEntry = (name) => {
    let entry = stats.tools.get(name)
    if (!entry) {
      entry = { name, calls: 0, errors: 0, durations: [], resultChars: 0, argsChars: 0 }
      stats.tools.set(name, entry)
    }
    return entry
  }

  for (const event of events) {
    if (!event || typeof event !== 'object') continue
    const time = Number(event.time)
    if (Number.isFinite(time) && time > 0) {
      if (stats.firstTime === null || time < stats.firstTime) stats.firstTime = time
      if (stats.lastTime === null || time > stats.lastTime) stats.lastTime = time
    }
    const data = event.data ?? {}

    switch (event.type) {
      case 'turn/start':
        stats.turns += 1
        if (Number.isFinite(time)) turnStart.set(data.turn, time)
        break
      case 'turn/end': {
        const start = turnStart.get(data.turn)
        if (Number.isFinite(start) && Number.isFinite(time) && time >= start) stats.turnDurations.push(time - start)
        if (reasonKind(data.reason) !== 'completed') stats.abortedTurns += 1
        break
      }
      case 'step/start':
        stats.steps += 1
        break
      case 'assistant/message':
        readUsage(data.usage, stats.tokens)
        break
      case 'tool/call': {
        stats.calls += 1
        const name = String(data.name ?? 'unknown')
        const args = typeof data.arguments === 'string' ? data.arguments : JSON.stringify(data.arguments ?? null)
        const entry = toolEntry(name)
        entry.calls += 1
        entry.argsChars += args.length
        pending.set(data.callId, { name, turn: data.turn, step: data.step, start: time, argsChars: args.length })
        const key = callKey(name, args)
        const group = groups.get(key)
        if (group) group.count += 1
        else groups.set(key, { name, count: 1, firstTurn: data.turn ?? null })
        break
      }
      case 'tool/result': {
        const message = data.message ?? {}
        const callId = message.toolCallId ?? (message.source && message.source.callId)
        const call = pending.get(callId)
        const isError = Boolean(message.isError || data.error)
        const chars = contentChars(message.content)
        if (!call) {
          stats.orphanResults += 1
          if (isError) {
            stats.errors += 1
            stats.errorList.push({ name: message.source && message.source.name ? message.source.name : 'unknown', code: data.error ? data.error.code ?? data.error.name ?? 'error' : 'error', turn: data.turn ?? null })
          }
          break
        }
        pending.delete(callId)
        stats.finished += 1
        const duration = Number.isFinite(call.start) && Number.isFinite(time) ? Math.max(0, time - call.start) : null
        const entry = toolEntry(call.name)
        if (isError) {
          stats.errors += 1
          entry.errors += 1
          stats.errorList.push({
            name: call.name,
            code: data.error ? String(data.error.code ?? data.error.name ?? 'error') : 'tool-error',
            turn: data.turn ?? call.turn ?? null,
          })
        }
        if (duration !== null) entry.durations.push(duration)
        entry.resultChars += chars
        if (duration !== null && duration >= 2000) stats.slowest.push({ name: call.name, durationMs: duration, turn: call.turn ?? null, step: call.step ?? null })
        if (chars >= 2000) stats.largest.push({ name: call.name, chars, turn: call.turn ?? null })
        break
      }
      default:
        break
    }
  }

  for (const [callId, call] of pending) {
    stats.unfinished.push({ name: call.name, callId, turn: call.turn ?? null })
  }

  for (const [key, group] of groups) {
    if (group.count >= 2) stats.callGroups.push({ key, name: group.name, count: group.count, firstTurn: group.firstTurn })
  }

  stats.slowest.sort((a, b) => b.durationMs - a.durationMs)
  stats.slowest = stats.slowest.slice(0, 20)
  stats.largest.sort((a, b) => b.chars - a.chars)
  stats.largest = stats.largest.slice(0, 20)
  stats.callGroups.sort((a, b) => b.count - a.count)

  return stats
}

/**
 * Cache-read share of the prompt: DSH reports input, cache-read and cache-write
 * as non-overlapping buckets (`contextTokens` in the host does the same sum).
 */
export function promptTokens(tokens) {
  if (!tokens) return 0
  return (Number(tokens.input) || 0) + (Number(tokens.cacheRead) || 0) + (Number(tokens.cacheWrite) || 0)
}

export function cacheShare(tokens) {
  const total = promptTokens(tokens)
  if (total <= 0) return 0
  return (Number(tokens?.cacheRead) || 0) / total
}
