// usage: node tools/asar/asar-scan.mjs — ASAR header/size scan and candidate listing (read-only)
import fs from 'node:fs'

const asar = 'C:\\Users\\LENOVO\\AppData\\Local\\Programs\\DeepSeek Harness\\resources\\app.asar'
const fd = fs.openSync(asar, 'r')
const buf = Buffer.alloc(16)
fs.readSync(fd, buf, 0, 16, 0)
const headerSize = buf.readUInt32LE(12)
const headerBuf = Buffer.alloc(headerSize)
fs.readSync(fd, headerBuf, 0, headerSize, 16)
const header = JSON.parse(headerBuf.toString('utf8').replace(/\0+$/, ''))
const baseOffset = 16 + headerSize
console.log('headerSize', headerSize, 'base', baseOffset)

const files = []
function walk(node, path) {
  for (const [name, v] of Object.entries(node.files || {})) {
    const p = path + '/' + name
    if (v.files) walk(v, p)
    else files.push({ path: p, size: v.size, offset: Number(v.offset) })
  }
}
walk(header, '')

const pick = files.filter((f) => /plugin[-_]manager|plugin-market|plugin_market/i.test(f.path))
console.log('candidate files', pick.length)
for (const f of pick.slice(0, 80)) console.log(f.path, f.size)
const fs2 = fs.openSync(asar, 'r')
const hits = []
for (const f of files) {
  if (!/\.(js|cjs|mjs)$/.test(f.path) || !Number.isFinite(f.size) || !Number.isFinite(f.offset) || f.size > 3_000_000) continue
  const b = Buffer.alloc(f.size)
  fs.readSync(fs2, b, 0, f.size, baseOffset + f.offset)
  const s = b.toString('latin1')
  if (s.includes('already-installed')) hits.push(f.path)
}
console.log('HITS:')
for (const h of hits) console.log(h)
