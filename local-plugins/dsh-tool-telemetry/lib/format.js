/**
 * Small deterministic formatting helpers shared by the report renderers.
 * Everything here is pure so the tools stay testable without a DSH runtime.
 */

export function fmtInt(n) {
  const value = Math.trunc(Number(n) || 0)
  const sign = value < 0 ? '-' : ''
  const digits = String(Math.abs(value))
  return sign + digits.replace(/\B(?=(\d{3})+(?!\d))/g, ',')
}

export function fmtMs(ms) {
  const n = Number(ms)
  if (!Number.isFinite(n) || n < 0) return '-'
  if (n < 1000) return Math.round(n) + 'ms'
  if (n < 60000) return (n / 1000).toFixed(1) + 's'
  const minutes = Math.floor(n / 60000)
  const seconds = Math.round((n % 60000) / 1000)
  if (minutes < 60) return minutes + 'm ' + String(seconds).padStart(2, '0') + 's'
  const hours = Math.floor(minutes / 60)
  return hours + 'h ' + String(minutes % 60).padStart(2, '0') + 'm'
}

export function fmtChars(n) {
  const value = Math.trunc(Number(n) || 0)
  if (value < 1000) return String(value)
  if (value < 1000000) return (value / 1000).toFixed(1) + 'k'
  return (value / 1000000).toFixed(2) + 'M'
}

export function fmtPercent(part, total, digits = 1) {
  if (!total) return '0%'
  return ((part / total) * 100).toFixed(digits) + '%'
}

const pad2 = (n) => String(n).padStart(2, '0')

export function fmtTime(ms) {
  const n = Number(ms)
  if (!Number.isFinite(n) || n <= 0) return '-'
  const d = new Date(n)
  return (
    d.getFullYear() +
    '-' +
    pad2(d.getMonth() + 1) +
    '-' +
    pad2(d.getDate()) +
    ' ' +
    pad2(d.getHours()) +
    ':' +
    pad2(d.getMinutes())
  )
}

/** Pad a cell to `width` display cells, optionally right-aligning it. */
export function padCell(text, width, align = 'left') {
  const value = String(text ?? '')
  const fill = Math.max(0, width - displayWidth(value))
  if (align === 'right') return ' '.repeat(fill) + value
  return value + ' '.repeat(fill)
}

/**
 * Render an aligned text table. `headers` and every row are arrays of cells;
 * `aligns` lists 'left' | 'right' per column (default left).
 */
export function renderTable(headers, rows, aligns = []) {
  if (!rows.length) return ''
  const widths = headers.map((h, i) => {
    let width = displayWidth(h)
    for (const row of rows) width = Math.max(width, displayWidth(row[i] == null ? '' : row[i]))
    return width
  })
  const line = (cells) => cells.map((cell, i) => padCell(cell, widths[i], aligns[i])).join('  ').trimEnd()
  const out = [line(headers), line(widths.map((w) => '-'.repeat(w)))]
  for (const row of rows) out.push(line(row))
  return out.join('\n')
}

/** Sort a numeric array ascending without mutating the input. */
export function sorted(values) {
  return [...values].sort((a, b) => a - b)
}

/** Linear-interpolated percentile, p in [0, 100]. Returns null for empty input. */
export function percentile(values, p) {
  if (!values || values.length === 0) return null
  const xs = sorted(values)
  if (xs.length === 1) return xs[0]
  const rank = (Math.min(100, Math.max(0, p)) / 100) * (xs.length - 1)
  const lo = Math.floor(rank)
  const hi = Math.ceil(rank)
  if (lo === hi) return xs[lo]
  return xs[lo] + (xs[hi] - xs[lo]) * (rank - lo)
}

/** Terminal cell width of one code point (CJK/emoji are two cells). */
export function charWidth(codePoint) {
  if (codePoint === 0x200d || (codePoint >= 0x0300 && codePoint <= 0x036f)) return 0
  if (
    (codePoint >= 0x1100 && codePoint <= 0x115f) ||
    (codePoint >= 0x2e80 && codePoint <= 0xa4cf) ||
    (codePoint >= 0xac00 && codePoint <= 0xd7a3) ||
    (codePoint >= 0xf900 && codePoint <= 0xfaff) ||
    (codePoint >= 0xfe30 && codePoint <= 0xfe4f) ||
    (codePoint >= 0xff00 && codePoint <= 0xff60) ||
    (codePoint >= 0xffe0 && codePoint <= 0xffe6) ||
    (codePoint >= 0x1f300 && codePoint <= 0x1faff) ||
    (codePoint >= 0x20000 && codePoint <= 0x3fffd)
  ) {
    return 2
  }
  return 1
}

export function displayWidth(text) {
  let width = 0
  for (const ch of String(text ?? '')) width += charWidth(ch.codePointAt(0))
  return width
}

/** Clip to at most `max` display cells, appending an ellipsis when cut. */
export function clipWidth(text, max) {
  const value = String(text ?? '')
  if (displayWidth(value) <= max) return value
  let out = ''
  let width = 0
  for (const ch of value) {
    const w = charWidth(ch.codePointAt(0))
    if (width + w > Math.max(0, max - 1)) break
    out += ch
    width += w
  }
  return out + '…'
}
