// usage: node tools/asar/asar-extract2.mjs <path-in-asar> <output-file> — extract one ASAR entry (offset variant; writes output)
import fs from 'node:fs'

const asar = 'C:\\Users\\LENOVO\\AppData\\Local\\Programs\\DeepSeek Harness\\resources\\app.asar'
const fd = fs.openSync(asar, 'r')
const buf = Buffer.alloc(16)
fs.readSync(fd, buf, 0, 16, 0)
const headerSize = buf.readUInt32LE(4)
const headerBuf = Buffer.alloc(headerSize)
fs.readSync(fd, headerBuf, 0, headerSize, 8)
const header = JSON.parse(headerBuf.toString('utf8').replace(/\0+$/, ''))
const baseOffset = 8 + headerSize

function find(node, path) {
  const parts = path.split('/').filter(Boolean)
  let cur = node
  for (const p of parts) {
    if (!cur.files || !cur.files[p]) return null
    cur = cur.files[p]
  }
  return cur
}

const target = process.argv[2]
const out = process.argv[3]
const e = find(header, target)
if (!e || e.files) throw new Error('not a file: ' + target)
const b = Buffer.alloc(e.size)
fs.readSync(fd, b, 0, e.size, baseOffset + Number(e.offset))
fs.writeFileSync(out, b)
console.log('wrote', out, e.size)
