// usage: node tools/asar/asar-grep.mjs <needle> [pathFilter] — grep ASAR text entries (read-only)
import fs from 'node:fs'

const asar = 'C:\\Users\\LENOVO\\AppData\\Local\\Programs\\DeepSeek Harness\\resources\\app.asar'
const needle = process.argv[2]
const scope = process.argv[3] // optional path substring filter
if (!needle) { console.error('usage: node asar-grep.mjs <needle> [pathFilter]'); process.exit(2) }

const fd = fs.openSync(asar, 'r')
const head = Buffer.alloc(16)
fs.readSync(fd, head, 0, 16, 0)
const headerSize = head.readUInt32LE(12)
const headerBuf = Buffer.alloc(headerSize)
fs.readSync(fd, headerBuf, 0, headerSize, 16)
const header = JSON.parse(headerBuf.toString('utf8').replace(/\0+$/, ''))
const base = 16 + headerSize

const files = []
;(function walk(node, path) {
  for (const [name, v] of Object.entries(node.files || {})) {
    const p = path + '/' + name
    if (v.files) walk(v, p)
    else files.push({ path: p, size: v.size, offset: Number(v.offset) })
  }
})(header, '')

let shown = 0
for (const f of files) {
  if (!/\.(js|cjs|mjs|ts)$/.test(f.path)) continue
  if (scope && !f.path.includes(scope)) continue
  if (!Number.isFinite(f.size) || f.size > 3_000_000) continue
  const b = Buffer.alloc(f.size)
  fs.readSync(fd, b, 0, f.size, base + f.offset)
  const s = b.toString('latin1')
  let i = s.indexOf(needle)
  while (i >= 0 && shown < 15) {
    const line = s.slice(0, i).split('\n').length
    console.log(`${f.path}:${line}\n  ${s.slice(Math.max(0, i - 200), i + 200).replace(/\s+/g, ' ')}\n`)
    shown++
    i = s.indexOf(needle, i + 1)
  }
  if (shown >= 15) break
}
console.log('shown', shown)
