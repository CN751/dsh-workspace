import test from 'node:test'
import assert from 'node:assert/strict'
import { clipWidth, displayWidth, fmtChars, fmtInt, fmtMs, fmtPercent, padCell, percentile, renderTable } from '../lib/format.js'

test('fmtInt groups thousands', () => {
  assert.equal(fmtInt(1234567), '1,234,567')
  assert.equal(fmtInt(-5000), '-5,000')
  assert.equal(fmtInt(0), '0')
  assert.equal(fmtInt(undefined), '0')
})

test('fmtMs switches units', () => {
  assert.equal(fmtMs(850), '850ms')
  assert.equal(fmtMs(1500), '1.5s')
  assert.equal(fmtMs(65000), '1m 05s')
  assert.equal(fmtMs(3600000), '1h 00m')
  assert.equal(fmtMs(-1), '-')
})

test('fmtChars abbreviates large counts', () => {
  assert.equal(fmtChars(999), '999')
  assert.equal(fmtChars(2500), '2.5k')
  assert.equal(fmtChars(2500000), '2.50M')
})

test('fmtPercent handles zero totals', () => {
  assert.equal(fmtPercent(1, 4), '25.0%')
  assert.equal(fmtPercent(1, 0), '0%')
})

test('percentile interpolates and handles small input', () => {
  assert.equal(percentile([], 50), null)
  assert.equal(percentile([42], 95), 42)
  assert.equal(percentile([1, 2, 3], 50), 2)
  assert.equal(percentile([1, 2, 3, 4], 50), 2.5)
  assert.equal(percentile([10, 20], 0), 10)
  assert.equal(percentile([10, 20], 100), 20)
})

test('renderTable aligns columns and pads right-aligned numbers', () => {
  const table = renderTable(['a', 'bb'], [['x', '1'], ['yy', '22']], ['left', 'right'])
  const lines = table.split('\n')
  assert.equal(lines[0], 'a   bb')
  assert.equal(lines[2], 'x    1')
  assert.equal(lines[3], 'yy  22')
  assert.equal(renderTable(['a'], []), '')
})

test('display width and CJK-safe padding', () => {
  assert.equal(displayWidth('abc'), 3)
  assert.equal(displayWidth('中文'), 4)
  assert.equal(displayWidth('a中'), 3)
  assert.equal(padCell('中文', 6), '中文  ')
  assert.equal(padCell('中', 3, 'right'), ' 中')
  assert.equal(clipWidth('中文abc', 5), '中文…')
  assert.equal(clipWidth('中文abc', 4), '中…')
  assert.equal(clipWidth('abc', 4), 'abc')
})

test('renderTable aligns mixed CJK and ASCII rows', () => {
  const table = renderTable(['名称', 'n'], [['会话', '1'], ['abc', '22']], ['left', 'right'])
  const lines = table.split('\n')
  // 名称/会话 occupy four display cells, abc three; every line must end at the same display width.
  assert.equal(lines.length, 4)
  for (const line of lines) assert.equal(displayWidth(line), 8)
  assert.equal(displayWidth(lines[2].slice(0, 2)), 4)
  assert.equal(displayWidth(lines[3].slice(0, 3)), 3)
});
