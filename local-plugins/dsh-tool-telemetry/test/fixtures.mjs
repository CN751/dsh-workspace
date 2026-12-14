/**
 * Synthetic session-log snapshots matching `SessionEventMap` shapes, so the
 * analysis and renderers can be tested without a DSH runtime.
 */

const T0 = Date.UTC(2026, 11, 13, 2, 0, 0)

export function textMessage(text, extra = {}) {
  return { id: 'msg-' + Math.random().toString(36).slice(2, 8), role: 'tool', content: [{ type: 'text', text }], ...extra }
}

export function toolCallEvent(seq, time, turn, step, callId, name, args) {
  return {
    type: 'tool/call',
    seq,
    time,
    data: { turn, step, callId, name, arguments: JSON.stringify(args ?? {}) },
  }
}

export function toolResultEvent(seq, time, turn, step, callId, text, options = {}) {
  const message = {
    id: 'msg-' + seq,
    role: 'tool',
    source: { kind: 'tool', callId },
    toolCallId: callId,
    content: [{ type: 'text', text }],
    isError: Boolean(options.isError),
  }
  return {
    type: 'tool/result',
    seq,
    time,
    data: { turn, step, message, ...(options.error ? { error: options.error } : {}) },
  }
}

/** Session A: two turns, one errored read, three identical reads, one orphan call. */
export function sessionA() {
  const events = [
    { type: 'turn/start', seq: 1, time: T0, data: { turn: 1 } },
    { type: 'step/start', seq: 2, time: T0 + 100, data: { turn: 1, step: 1 } },
    {
      type: 'assistant/message',
      seq: 3,
      time: T0 + 500,
      data: { turn: 1, step: 1, usage: { inputTokens: 900, outputTokens: 120, cacheReadTokens: 100, cacheWriteTokens: 0, reasoningTokens: 30 } },
    },
    toolCallEvent(4, T0 + 1000, 1, 1, 'call-read-1', 'read', { path: 'a.js' }),
    toolResultEvent(5, T0 + 1200, 1, 1, 'call-read-1', 'const a = 1'.repeat(4)),
    toolCallEvent(6, T0 + 2000, 1, 1, 'call-bash-1', 'bash', { command: 'ls -R' }),
    toolResultEvent(7, T0 + 9000, 1, 1, 'call-bash-1', 'x'.repeat(3000)),
    toolCallEvent(8, T0 + 9500, 1, 1, 'call-read-2', 'read', { path: 'a.js' }),
    toolResultEvent(9, T0 + 9700, 1, 1, 'call-read-2', 'missing file', { isError: true, error: { name: 'Error', code: 'ENOENT' } }),
    toolCallEvent(10, T0 + 9800, 1, 1, 'call-read-3', 'read', { path: 'a.js' }),
    toolResultEvent(11, T0 + 9900, 1, 1, 'call-read-3', 'const a = 1'),
    { type: 'turn/end', seq: 12, time: T0 + 10000, data: { turn: 1, reason: { kind: 'completed' } } },
    { type: 'turn/start', seq: 13, time: T0 + 60000, data: { turn: 2 } },
    { type: 'step/start', seq: 14, time: T0 + 60100, data: { turn: 2, step: 1 } },
    {
      type: 'assistant/message',
      seq: 15,
      time: T0 + 60500,
      data: { turn: 2, step: 1, usage: { inputTokens: 200, outputTokens: 50, cacheReadTokens: 1600, cacheWriteTokens: 0, reasoningTokens: 0 } },
    },
    toolCallEvent(16, T0 + 61000, 2, 1, 'call-grep-1', 'grep', { pattern: 'needle' }),
    { type: 'turn/end', seq: 17, time: T0 + 62000, data: { turn: 2, reason: { kind: 'aborted' } } },
  ]
  return {
    header: { id: 'session-a', createdAt: T0, cwd: 'C:/work/project' },
    title: 'Session A',
    events,
  }
}

/** Session B: one oversized result plus a 45 minute turn. */
export function sessionB() {
  const start = T0 + 3600000
  const events = [
    { type: 'turn/start', seq: 1, time: start, data: { turn: 1 } },
    { type: 'step/start', seq: 2, time: start + 100, data: { turn: 1, step: 1 } },
    {
      type: 'assistant/message',
      seq: 3,
      time: start + 200,
      data: { turn: 1, step: 1, usage: { inputTokens: 10, outputTokens: 5 } },
    },
    toolCallEvent(4, start + 1000, 1, 1, 'call-big-1', 'read', { path: 'huge.txt' }),
    toolResultEvent(5, start + 4000, 1, 1, 'call-big-1', 'y'.repeat(25000)),
    { type: 'turn/end', seq: 6, time: start + 45 * 60000, data: { turn: 1, reason: { kind: 'completed' } } },
  ]
  return { header: { id: 'session-b', createdAt: start, cwd: 'C:/work/other' }, title: 'Session B', events }
}

/** Empty session (created but never used). */
export function sessionEmpty() {
  return { header: { id: 'session-empty', createdAt: T0 + 7200000, cwd: 'C:/work/project' }, title: 'Empty', events: [] }
}
