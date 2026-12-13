// usage: node tools/asar/asar-read.mjs <path-in-asar> — print one ASAR entry (read-only)
import fs from 'node:fs'

const asar = 'C:\\Users\\LENOVO\\AppData\\Local\\Programs\\DeepSeek Harness\\resources\\app.asar'
const fd = fs.openSync(asar, 'r')
const head = Buffer.alloc(16)
fs.readSync(fd, head, 0, 16, 0)
const headerSize = head.readUInt32LE(4)
const headerBuf = Buffer.alloc(headerSize)
fs.readSync(fd, headerBuf, 0, headerSize, 8)
const header = JSON.parse(headerBuf.toString('utf8').replace(/\0+$/, ''))
const base = 8 + headerSize

function find(node, p) {
  const parts = p.split('/').filter(Boolean)
  let cur = node
  for (const part of parts) {
    if (!cur.files || !cur.files[part]) return null
    cur = cur.files[part]
  }
  return cur
}

const target = process.argv[2]
const e = find(header, target)
if (!e || e.files) {
  console.error('not a file:', target)
  process.exit(1)
}
const b = Buffer.alloc(e.size)
fs.readSync(fd, b, 0, e.size, base + Number(e.offset))
fs.closeSync(fd)
process.stdout.write(b.toString('utf8'))
