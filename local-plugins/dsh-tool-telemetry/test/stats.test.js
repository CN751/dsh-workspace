import test from 'node:test'
import assert from 'node:assert/strict'
import { cacheShare, collectSession, contentChars, promptTokens } from '../lib/stats.js'
import { sessionA, sessionB, textMessage } from './fixtures.mjs'

test('contentChars sums text blocks and counts other blocks by JSON size', () => {
  assert.equal(contentChars([{ type: 'text', text: 'abc' }, { type: 'text', text: 'de' }]), 5)
  assert.ok(contentChars([{ type: 'image', source: 'x'.repeat(50) }]) > 50)
  assert.equal(contentChars(undefined), 0)
  assert.equal(contentChars('plain'), 5)
})

test('collectSession counts calls, errors, tokens, turns and unfinished calls', () => {
  const stats = collectSession(sessionA())
  assert.equal(stats.id, 'session-a')
  assert.equal(stats.title, 'Session A')
  assert.equal(stats.calls, 5)
  assert.equal(stats.finished, 4)
  assert.equal(stats.errors, 1)
  assert.equal(stats.unfinished.length, 1)
  assert.equal(stats.unfinished[0].name, 'grep')
  assert.equal(stats.steps, 2)
  assert.equal(stats.turns, 2)
  assert.equal(stats.abortedTurns, 1)
  assert.deepEqual(stats.turnDurations, [10000, 2000])
  assert.equal(stats.tokens.input, 1100)
  assert.equal(stats.tokens.output, 170)
  assert.equal(stats.tokens.cacheRead, 1700)
  assert.equal(stats.tokens.reasoning, 30)
  assert.equal(stats.errorList.length, 1)
  assert.equal(stats.errorList[0].code, 'ENOENT')
  assert.equal(stats.firstTime, Date.UTC(2026, 11, 13, 2, 0, 0))
})

test('collectSession tracks per-tool latency and payload sizes', () => {
  const stats = collectSession(sessionA())
  const read = stats.tools.get('read')
  assert.equal(read.calls, 3)
  assert.equal(read.errors, 1)
  assert.deepEqual(read.durations, [200, 200, 100])
  const bash = stats.tools.get('bash')
  assert.deepEqual(bash.durations, [7000])
  assert.equal(bash.resultChars, 3000)
  assert.equal(stats.slowest[0].name, 'bash')
  assert.equal(stats.slowest[0].durationMs, 7000)
  assert.equal(stats.largest[0].chars, 3000)
})

test('collectSession finds identical repeated calls', () => {
  const stats = collectSession(sessionA())
  const repeated = stats.callGroups.find((group) => group.name === 'read')
  assert.ok(repeated)
  assert.equal(repeated.count, 3)
})

test('collectSession flags results without a matching call as orphans', () => {
  const snapshot = {
    header: { id: 'x' },
    events: [
      { type: 'tool/result', seq: 1, time: 1000, data: { turn: 1, step: 1, message: { role: 'tool', toolCallId: 'missing', content: [{ type: 'text', text: 'hi' }], isError: true } } },
    ],
  }
  const stats = collectSession(snapshot)
  assert.equal(stats.orphanResults, 1)
  assert.equal(stats.errors, 1)
  assert.equal(stats.calls, 0)
})

test('promptTokens and cacheShare use non-overlapping buckets', () => {
  const tokens = { input: 100, output: 10, cacheRead: 300, cacheWrite: 100, reasoning: 0 }
  assert.equal(promptTokens(tokens), 500)
  assert.equal(cacheShare(tokens), 0.6)
  assert.equal(cacheShare(null), 0)
})

test('textMessage helper builds a tool message', () => {
  const message = textMessage('x')
  assert.equal(message.role, 'tool')
  assert.equal(message.content[0].text, 'x')
})

test('sessionB produces one big result', () => {
  const stats = collectSession(sessionB())
  assert.equal(stats.largest[0].chars, 25000)
  assert.equal(stats.calls, 1)
})
