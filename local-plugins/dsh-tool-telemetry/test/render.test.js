import test from 'node:test'
import assert from 'node:assert/strict'
import { aggregate, detectOutliers } from '../lib/agg.js'
import { collectSession } from '../lib/stats.js'
import { renderOutliers, renderReport, renderSession } from '../lib/render.js'
import { sessionA, sessionB, sessionEmpty } from './fixtures.mjs'

const statsA = collectSession(sessionA())
const statsB = collectSession(sessionB())
const statsEmpty = collectSession(sessionEmpty())
const agg = aggregate([statsA, statsB])
const meta = { cwd: 'C:/work' }

test('renderReport prints header, totals, tool table and warnings', () => {
  const text = renderReport(agg, meta, { limit: 10 })
  assert.match(text, /^tool telemetry · 2 session\(s\)/)
  assert.match(text, /window {3}cwd contains "C:\/work"/)
  assert.match(text, /calls 6 · errors 1 \(16\.7%\) · unfinished 1/)
  assert.match(text, /prompt 2,810 tok \(cache read 1,700 = 60\.5%\)/)
  assert.match(text, /turn time p50 10\.0s · p95 40m 31s · total 45m 12s/)
  assert.match(text, /tool +calls/)
  assert.match(text, /read +4/)
  assert.match(text, /warnings\n  read: 1 of 4 calls errored/)
  assert.match(text, /largest payloads/)
  assert.match(text, /advice:/)
})

test('renderReport handles a window with no tool calls', () => {
  const empty = aggregate([statsEmpty])
  const text = renderReport(empty, {})
  assert.match(text, /no tool calls found/)
  assert.doesNotMatch(text, /warnings/)
})

test('renderSession prints detail sections', () => {
  const text = renderSession(statsA, { top: 5 })
  assert.match(text, /^session a {2}"Session A"/)
  assert.match(text, /cwd C:\/work\/project/)
  assert.match(text, /slowest calls/)
  assert.match(text, /bash +7\.0s {2}turn 1 step 1/)
  assert.match(text, /largest results/)
  assert.match(text, /errors\n  read +ENOENT/)
  assert.match(text, /repeated calls/)
  assert.match(text, /unfinished calls/)
})

test('renderSession reports an empty session without crashing', () => {
  const text = renderSession(statsEmpty)
  assert.match(text, /no tool calls recorded/)
})

test('renderSession reports read failures', () => {
  const text = renderSession({ id: 'broken', title: 'x', error: 'corrupt log' })
  assert.match(text, /corrupt log/)
})

test('renderOutliers groups by severity', () => {
  const items = detectOutliers([statsA, statsB], {})
  const text = renderOutliers(items, agg, meta, { repeatThreshold: 3, errorThreshold: 2, bigResult: 20000, longTurnMinutes: 30 })
  assert.match(text, /^telemetry outliers · 2 session\(s\)/)
  assert.match(text, /scanned 6 calls · 1 errors/)
  assert.match(text, /thresholds: repeats ≥3, errors ≥2, results ≥20,000 chars, turns ≥30 min/)
  assert.match(text, /MEDIUM/)
  assert.match(text, /LOW/)
  assert.match(text, /a "Session A"/)
})

test('renderOutliers reports a clean scan', () => {
  const cleanAgg = aggregate([statsEmpty])
  const text = renderOutliers([], cleanAgg, {})
  assert.match(text, /clean: no anomaly matched the thresholds/)
})
