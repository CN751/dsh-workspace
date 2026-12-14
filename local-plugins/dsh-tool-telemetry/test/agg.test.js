import test from 'node:test'
import assert from 'node:assert/strict'
import { aggregate, detectOutliers } from '../lib/agg.js'
import { collectSession } from '../lib/stats.js'
import { sessionA, sessionB, sessionEmpty } from './fixtures.mjs'

const statsA = collectSession(sessionA())
const statsB = collectSession(sessionB())
const statsEmpty = collectSession(sessionEmpty())

test('aggregate merges sessions and totals calls, errors and tokens', () => {
  const agg = aggregate([statsA, statsB, statsEmpty])
  assert.equal(agg.sessions, 3)
  assert.equal(agg.sessionsWithData, 2)
  assert.equal(agg.calls, 6)
  assert.equal(agg.errors, 1)
  assert.equal(agg.unfinished, 1)
  assert.equal(agg.tokens.input, 1110)
  assert.equal(agg.tokens.output, 175)
  assert.equal(agg.steps, 3)
  assert.equal(agg.turns, 3)
  assert.equal(agg.abortedTurns, 1)
})

test('aggregate ranks tools by calls and computes latency percentiles', () => {
  const agg = aggregate([statsA, statsB])
  assert.equal(agg.tools[0].name, 'read')
  const read = agg.tools.find((row) => row.name === 'read')
  assert.equal(read.calls, 4)
  assert.equal(read.measured, 4)
  assert.equal(read.p50, 200)
  assert.equal(Math.round(read.p95), 2580)
  const bash = agg.tools.find((row) => row.name === 'bash')
  assert.equal(bash.p50, 7000)
  assert.equal(bash.totalChars, 3000)
  assert.equal(agg.turnP50, 10000)
})

test('aggregate keeps sessions that failed to read out of the numbers', () => {
  const agg = aggregate([statsA, { id: 'broken', title: 'Broken', error: 'corrupt log' }])
  assert.equal(agg.sessions, 2)
  assert.equal(agg.failedSessions.length, 1)
  assert.equal(agg.calls, 5)
})

test('detectOutliers flags repeats, errors, big results, long turns and unfinished calls', () => {
  const items = detectOutliers([statsA, statsB], {})
  const kinds = new Set(items.map((item) => item.kind))
  assert.ok(kinds.has('repeat'), 'repeat')
  assert.ok(kinds.has('big-result'), 'big-result')
  assert.ok(kinds.has('long-turn'), 'long-turn')
  assert.ok(kinds.has('unfinished'), 'unfinished')

  const repeat = items.find((item) => item.kind === 'repeat')
  assert.equal(repeat.sessionId, 'session-a')
  assert.equal(repeat.count, 3)
  assert.match(repeat.message, /read/)

  const big = items.find((item) => item.kind === 'big-result')
  assert.equal(big.sessionId, 'session-b')
  assert.equal(big.count, 25000)
})

test('detectOutliers honours thresholds and returns high severity first', () => {
  const loose = detectOutliers([statsA], { repeatThreshold: 4, bigResult: 100000 })
  assert.equal(loose.filter((item) => item.kind === 'repeat').length, 0)
  assert.equal(loose.filter((item) => item.kind === 'big-result').length, 0)

  const items = detectOutliers([statsA, statsB], {})
  const ranks = items.map((item) => ({ high: 0, medium: 1, low: 2 })[item.severity])
  for (let i = 1; i < ranks.length; i++) assert.ok(ranks[i - 1] <= ranks[i])
})

test('detectOutliers returns nothing for a clean session', () => {
  assert.deepEqual(detectOutliers([statsEmpty], {}), [])
})
